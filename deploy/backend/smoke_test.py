# -*- coding: utf-8 -*-
"""smoke_test.py —— 全接口冒烟测试 + 自动告警/恢复

## 为什么需要
2026-11-30 事故：playbook.py 里一个 `%` 未转义的格式字符串，
只在「3板+ 且换手<10%」的分支触发。潜伏了几天，今天数据一变就崩，
`/api/playbook` 全程 500，网站整天用不了，而我毫不知情。

根本问题：部署后只验证了 `systemctl is-active`，没验证接口真的返回数据。

## 这个脚本做什么
1. 逐个请求关键接口，检查 HTTP 200 + JSON 可解析 + 关键字段非空
2. 失败时写日志 + 记录到 Redis（供前端/监控查看）
3. `--heal` 模式：连续失败自动重启 gunicorn
4. 部署后必须跑一次，通过才允许收工

## 用法
  python smoke_test.py             # 跑一次，打印结果
  python smoke_test.py --heal      # 失败时自动重启
  python smoke_test.py --quiet     # 只在失败时输出（给 cron 用）
"""
import sys
import json
import time
import urllib.request

VERSION = 'smoke-2026-11-30'
BASE = 'http://127.0.0.1:8000'

# 关键接口：路径 + 必须出现的字段（None 表示只要 200 且 JSON 可解析）
CHECKS = [
    ('/api/playbook', ['ok', 'sentiment', 'actionable', 'momentum'], 180),
    ('/api/playbook/holdings', ['ok', 'count'], 60),
    ('/api/playbook/trades', ['ok', 'stats'], 60),
    ('/api/playbook/freshness', ['ok', 'items'], 60),
    ('/api/quotes?codes=600519', None, 30),
    ('/api/playbook/kline?code=600519&days=60', None, 60),
]


def _get(path, timeout):
    url = BASE + path
    req = urllib.request.Request(url, headers={'User-Agent': 'smoke/1.0'})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            el = time.time() - t0
            return {'ok': True, 'status': r.status, 'len': len(body),
                    'body': body, 'elapsed': round(el, 3)}
    except urllib.error.HTTPError as e:
        el = time.time() - t0
        try:
            body = e.read()
        except Exception:
            body = b''
        return {'ok': False, 'status': e.code, 'len': len(body),
                'body': body, 'elapsed': round(el, 3), 'error': 'HTTP %d' % e.code}
    except Exception as e:
        el = time.time() - t0
        return {'ok': False, 'status': 0, 'len': 0, 'body': b'',
                'elapsed': round(el, 3), 'error': str(e)}


def run(quiet=False):
    results = []
    all_ok = True
    for path, need, timeout in CHECKS:
        r = _get(path, timeout)
        item = {'path': path, 'status': r['status'], 'len': r['len'],
                'elapsed': r['elapsed'], 'ok': False, 'why': ''}
        if not r['ok']:
            item['why'] = r.get('error') or 'HTTP %d' % r['status']
            all_ok = False
        else:
            # JSON 可解析
            try:
                d = json.loads(r['body'])
            except Exception as e:
                item['why'] = 'JSON 解析失败: %s' % str(e)[:60]
                all_ok = False
                results.append(item)
                continue
            # 业务失败标识
            if isinstance(d, dict) and d.get('ok') is False:
                item['why'] = 'ok=false: %s' % str(d.get('error'))[:60]
                all_ok = False
            # 关键字段存在
            if need:
                for k in need:
                    if not (isinstance(d, dict) and k in d):
                        item['why'] = '缺少字段 %s' % k
                        all_ok = False
                        break
            # 数据非空（避免空壳 200）
            if path == '/api/playbook' and isinstance(d, dict):
                sent = d.get('sentiment') or {}
                if not sent.get('stage'):
                    item['why'] = 'sentiment.stage 为空'
                    all_ok = False
            if not item['why']:
                item['ok'] = True
            # 慢查询告警
            if r['elapsed'] > 30:
                item['why'] += ' [慢 %.1fs]' % r['elapsed']
        results.append(item)

    # 记录到 Redis
    try:
        import importlib
        P = importlib.import_module('predict_server')
        P._REDIS.set('sm:smoke_last', json.dumps({
            'ts': time.strftime('%Y-%m-%d %H:%M:%S'),
            'all_ok': all_ok,
            'results': results,
        }, ensure_ascii=False))
        if not all_ok:
            P._REDIS.lpush('sm:smoke_fails', json.dumps({
                'ts': time.strftime('%Y-%m-%d %H:%M:%S'),
                'fails': [x for x in results if not x['ok']],
            }, ensure_ascii=False))
            P._REDIS.ltrim('sm:smoke_fails', 0, 49)
    except Exception:
        pass

    if not quiet or not all_ok:
        print('=' * 76)
        print('  冒烟测试 %s' % time.strftime('%Y-%m-%d %H:%M:%S'))
        print('=' * 76)
        for x in results:
            mark = '✓' if x['ok'] else '✗'
            extra = ('  ' + x['why']) if x['why'] else ''
            print('  %s %-42s %3s %7dB %6.2fs%s' % (
                mark, x['path'], x['status'], x['len'], x['elapsed'], extra))
        print()
        print('  结果: %s' % ('✅ 全部通过' if all_ok else '❌ 有接口异常'))
    return all_ok, results


def main():
    quiet = '--quiet' in sys.argv
    heal = '--heal' in sys.argv
    ok, results = run(quiet=quiet)
    if not ok and heal:
        # 连续 2 次失败才重启（避免瞬时抖动）
        try:
            import importlib
            P = importlib.import_module('predict_server')
            cnt = P._REDIS.incr('sm:smoke_fail_streak')
            P._REDIS.expire('sm:smoke_fail_streak', 1800)
        except Exception:
            cnt = 1
        if cnt and cnt >= 2:
            print('\n  [HEAL] 连续 %d 次失败 → 重启 stock-mobile' % cnt)
            import subprocess
            try:
                subprocess.run(['sudo', 'systemctl', 'restart', 'stock-mobile'], timeout=60)
                time.sleep(8)
                ok2, _ = run(quiet=True)
                print('  [HEAL] 重启后: %s' % ('恢复' if ok2 else '仍失败，需人工介入'))
                if ok2:
                    try:
                        P._REDIS.set('sm:smoke_fail_streak', 0)
                    except Exception:
                        pass
            except Exception as e:
                print('  [HEAL] 重启失败:', e)
        else:
            print('\n  [HEAL] 失败 %s 次，暂不重启（需连续 2 次）' % cnt)
    elif ok:
        try:
            import importlib
            P = importlib.import_module('predict_server')
            P._REDIS.set('sm:smoke_fail_streak', 0)
        except Exception:
            pass
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
