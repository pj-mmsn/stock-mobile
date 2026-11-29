# -*- coding: utf-8 -*-
"""kline_fix.py —— 用日终行情快照修正 K 线最后一根

## 问题
refresh_kline 在盘中（*/30 9-14）也会跑，会把盘中价写进 K 线。
收盘后 15:50 的全量刷新因腾讯 501 限流只成功 808/5515 只，
剩下 4700 多只的最后一根 K 线停留在盘中数据。

实测 2026-11-27：
  生益科技 600183  K线收 61.50（盘中）vs 实际收盘 68.04（涨停）
  深桑达A  000032  K线收 10.17 vs 实际 10.64
  九阳股份 002242  K线收 42.03 vs 实际 42.15
     → 3日累计 用K线算 19.91%（未触发），用实际算 20.26%（已触发）—— 结论反了

## 解决
不依赖腾讯 K 线接口，改用**已经准确的行情快照**（sm:quotes）修正最后一根：
  sm:quotes 由 `*/1 9-15` 每分钟刷新 + 15:10 收盘后专门刷新一次，收盘价是准的
  字段: price / pre_close / open / high / low / volume

## 触发方式
  每天 15:55（全量K线 15:50 之后）跑一次
  或 post_close 的 kline 步骤之后
"""
import json
import time
from datetime import datetime

VERSION = 'klinefix-2026-11-30'


def _f(x, d=0.0):
    try:
        return float(x)
    except Exception:
        return d


def secid_of(code):
    c = str(code)
    return ('1.' if c.startswith(('60', '68', '9')) else '0.') + c


def fix_kline_close(verbose=True, dry_run=False):
    """用 sm:quotes 修正 K 线最后一根

    返回 {'checked', 'fixed', 'skipped', 'no_kline', 'elapsed_s', 'samples'}
    """
    import importlib
    P = importlib.import_module('predict_server')
    r = P._REDIS

    # 读行情快照
    quotes = {}
    try:
        for k, v in r.hgetall('sm:quotes').items():
            kk = k.decode() if isinstance(k, bytes) else k
            vv = v.decode() if isinstance(v, bytes) else v
            try:
                quotes[kk] = json.loads(vv)
            except Exception:
                pass
    except Exception as e:
        return {'ok': False, 'error': '读行情失败: %s' % e}

    if not quotes:
        return {'ok': False, 'error': '行情池为空'}

    # ── 判断当前是否交易时段（盘中行情不代表收盘价，不能用来修正）──
    now = datetime.now()
    hm = now.hour * 60 + now.minute
    in_session = False
    try:
        if P.is_trade_day(now) and (9 * 60 + 30 <= hm <= 15 * 60 + 2):
            in_session = True
    except Exception:
        pass
    if in_session:
        return {'ok': False, 'error': '当前处于交易时段（9:30-15:00），行情是盘中价，不能用它修正 K 线。请在收盘后运行',
                'in_session': True, 'now': now.strftime('%Y-%m-%d %H:%M')}

    expected_last = None    # 不再用日期判断

    stats = {'checked': 0, 'fixed': 0, 'equal': 0, 'no_kline': 0,
             'bad_quote': 0, 'samples': []}
    t0 = time.time()
    n = 0

    for code, q in quotes.items():
        stats['checked'] += 1
        n += 1
        price = _f(q.get('price'))
        pre = _f(q.get('pre_close'))
        if price <= 0 or pre <= 0:
            stats['bad_quote'] += 1
            continue
        secid = q.get('secid') or secid_of(code)
        try:
            # 直接读 Redis 原始（不解压全量）—— 这里用 kline_get 兼容压缩
            kl = P.kline_get(secid)
        except Exception:
            kl = None
        if not kl or not kl:
            stats['no_kline'] += 1
            continue
        last = kl[-1]
        last_c = _f(last.get('c'))
        last_t = last.get('t')
        if last_c <= 0:
            stats['no_kline'] += 1
            continue

        # 已经很接近 → 不用改
        if abs(last_c - price) / max(price, 1e-9) < 0.0005:
            stats['equal'] += 1
            continue

        # 安全阀：差异过大（>30%）视为异常数据，不覆盖
        diff_ratio = abs(last_c - price) / max(price, 1e-9)
        if diff_ratio > 0.30:
            stats['outlier'] = stats.get('outlier', 0) + 1
            continue

        # 修正 OHLCV
        fixed = dict(last)
        fixed['c'] = round(price, 3)
        fixed['o'] = round(_f(q.get('open'), last.get('o') or price), 3)
        fixed['h'] = round(_f(q.get('high'), last.get('h') or price), 3)
        fixed['l'] = round(_f(q.get('low'), last.get('l') or price), 3)
        v = _f(q.get('volume'))
        if v > 0:
            fixed['v'] = round(v, 0)

        if not dry_run:
            try:
                kl2 = kl[:-1] + [fixed]
                # ⚠️ 必须用 kline_set（gzip 编码 + 双写 SQLite）
                # 用 cache_set 会写裸 JSON，体积膨胀 4 倍（曾把 Redis 从 140MB 撑到 611MB）
                P.kline_set(secid, kl2)
            except Exception:
                continue
        stats['fixed'] += 1
        if len(stats['samples']) < 5:
            stats['samples'].append({
                'code': code, 'name': q.get('name'),
                'kline_close': last_c, 'real_close': price,
                'diff_pct': round((price / last_c - 1) * 100, 2),
            })

        if verbose and n % 1000 == 0:
            print('[KFIX] %d/%d 已修 %d  %.0fs'
                  % (n, len(quotes), stats['fixed'], time.time() - t0), flush=True)

    stats['elapsed_s'] = round(time.time() - t0, 1)
    stats['expected_last'] = expected_last
    stats['ok'] = True
    if verbose:
        print('[KFIX] 完成: 检查 %d, 修正 %d, 本来就对 %d, 无K线 %d, 用时 %.0fs'
              % (stats['checked'], stats['fixed'], stats['equal'],
                 stats['no_kline'], stats['elapsed_s']), flush=True)
        for s in stats['samples']:
            print('        %s %s  K线%.2f → 实际%.2f (%+.2f%%)'
                  % (s['code'], s['name'], s['kline_close'],
                     s['real_close'], s['diff_pct']), flush=True)
    return stats


def verify_accuracy(sample=200):
    """校验：K 线最后收盘价 vs 行情快照，差多少"""
    import importlib
    P = importlib.import_module('predict_server')
    r = P._REDIS
    quotes = {}
    try:
        for k, v in r.hgetall('sm:quotes').items():
            kk = k.decode() if isinstance(k, bytes) else k
            vv = v.decode() if isinstance(v, bytes) else v
            quotes[kk] = json.loads(vv)
    except Exception:
        pass
    codes = list(quotes.keys())[:sample]
    bad = []
    ok = 0
    for code in codes:
        q = quotes[code]
        price = _f(q.get('price'))
        if price <= 0:
            continue
        secid = q.get('secid') or secid_of(code)
        try:
            kl = P.kline_get(secid)
        except Exception:
            continue
        if not kl:
            continue
        lc = _f(kl[-1].get('c'))
        if lc <= 0:
            continue
        diff = abs(lc - price) / price * 100
        if diff > 0.1:
            bad.append({'code': code, 'name': q.get('name'),
                        'kline': lc, 'real': price, 'diff_pct': round(diff, 2)})
        else:
            ok += 1
    return {'checked': len(codes), 'ok': ok, 'bad': len(bad),
            'bad_pct': round(len(bad) / max(len(codes), 1) * 100, 1),
            'samples': bad[:8]}


if __name__ == '__main__':
    import sys
    if '--verify' in sys.argv:
        print(json.dumps(verify_accuracy(300), ensure_ascii=False, indent=1))
    elif '--dry' in sys.argv:
        print(json.dumps(fix_kline_close(dry_run=True), ensure_ascii=False, indent=1))
    else:
        print(json.dumps(fix_kline_close(), ensure_ascii=False, indent=1))
        print()
        print('修正后校验:')
        print(json.dumps(verify_accuracy(300), ensure_ascii=False, indent=1))
