# -*- coding: utf-8 -*-
"""重建 Redis K 线：截断历史 + 修正收盘价 + 正确 gzip 编码

## 背景
我的 kline_fix 用 cache_set 写裸 JSON，把 Redis K 线从 ~140MB 撑到 611MB，
导致 Redis 打满 700M maxmemory，所有写入失败。

已删除 Redis K 线（数据在 SQLite 里安全）。
现在用正确的 kline_set()（gzip + 双写）重建。

## 同时做两件事
1. **截断历史**：只保留最近 800 根（约 3 年），够算 60/120 日均线和 2 年回测
   5515 只 × 800 根 × gzip ≈ 60MB（原来 611MB）
2. **修正最后一根收盘价**：用 sm:quotes 的真实收盘价覆盖（83% 的票之前是盘中价）
"""
import sys
import json
import gzip
import time
import sqlite3


def rebuild(keep_bars=800, verbose=True):
    import importlib
    P = importlib.import_module('predict_server')
    r = P._REDIS

    # 读行情快照（真实收盘价）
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
        return {'ok': False, 'error': '读行情失败 %s' % e}

    if verbose:
        print('[REBUILD] 行情 %d 只' % len(quotes), flush=True)

    # 读 SQLite 全部 klines
    c = sqlite3.connect(P.DB, timeout=60)
    rows = c.execute('SELECT secid, data FROM klines').fetchall()
    c.close()
    if verbose:
        print('[REBUILD] SQLite K线 %d 行' % len(rows), flush=True)

    t0 = time.time()
    ok = 0
    fixed = 0
    truncated = 0
    no_quote = 0
    fail = 0
    new_rows = []

    for i, (secid, blob) in enumerate(rows):
        try:
            kl = P._kline_decode(blob)
        except Exception:
            fail += 1
            continue
        if not kl:
            fail += 1
            continue

        # 截断
        if len(kl) > keep_bars:
            kl = kl[-keep_bars:]
            truncated += 1

        # 修正最后一根（用行情真实收盘价）
        code = str(secid).split('.')[-1]
        q = quotes.get(code)
        if q:
            price = 0.0
            try:
                price = float(q.get('price') or 0)
            except Exception:
                price = 0.0
            last_c = 0.0
            try:
                last_c = float(kl[-1].get('c') or 0)
            except Exception:
                last_c = 0.0
            if price > 0 and last_c > 0:
                diff = abs(last_c - price) / price
                if 0.0005 < diff <= 0.30:
                    last = dict(kl[-1])
                    last['c'] = round(price, 3)
                    for src, dst in (('open', 'o'), ('high', 'h'), ('low', 'l')):
                        try:
                            v = float(q.get(src) or 0)
                            if v > 0:
                                last[dst] = round(v, 3)
                        except Exception:
                            pass
                    try:
                        v = float(q.get('volume') or 0)
                        if v > 0:
                            last['v'] = round(v, 0)
                    except Exception:
                        pass
                    kl[-1] = last
                    fixed += 1
        else:
            no_quote += 1

        # 写回：gzip 编码
        try:
            enc = P._kline_encode(kl)
            r.set('sm:kline:' + secid, enc)
            new_rows.append((secid, enc, time.time()))
            ok += 1
        except Exception as e:
            fail += 1
            if fail <= 3:
                print('[REBUILD] 写失败 %s: %s' % (secid, e), flush=True)

        if verbose and (i + 1) % 1000 == 0:
            print('[REBUILD] %d/%d  ok=%d 修正=%d  %.0fs  redis=%s'
                  % (i + 1, len(rows), ok, fixed, time.time() - t0,
                     (r.info('memory') or {}).get('used_memory_human')), flush=True)

    # 同步更新 SQLite（用修正后的数据）
    if new_rows:
        try:
            cc = sqlite3.connect(P.DB, timeout=120)
            cc.executemany('REPLACE INTO klines VALUES (?,?,?)', new_rows)
            cc.commit()
            cc.close()
            if verbose:
                print('[REBUILD] SQLite 已同步 %d 行' % len(new_rows), flush=True)
        except Exception as e:
            print('[REBUILD] SQLite 同步失败: %s' % e, flush=True)

    return {
        'ok': True, 'total': len(rows), 'written': ok, 'close_fixed': fixed,
        'truncated': truncated, 'no_quote': no_quote, 'fail': fail,
        'elapsed_s': round(time.time() - t0, 1),
        'redis_used': (r.info('memory') or {}).get('used_memory_human'),
    }


def verify(sample=300):
    """校验：K线最后收盘价 vs 行情价"""
    import importlib
    P = importlib.import_module('predict_server')
    r = P._REDIS
    quotes = {}
    try:
        for k, v in r.hgetall('sm:quotes').items():
            kk = k.decode() if isinstance(k, bytes) else k
            quotes[kk] = json.loads(v.decode() if isinstance(v, bytes) else v)
    except Exception:
        pass
    codes = list(quotes.keys())[:sample]
    ok = bad = 0
    bad_samples = []
    for code in codes:
        q = quotes[code]
        price = float(q.get('price') or 0)
        if price <= 0:
            continue
        secid = q.get('secid') or (('1.' if code.startswith(('60', '68', '9')) else '0.') + code)
        try:
            kl = P.kline_get(secid)
        except Exception:
            continue
        if not kl:
            continue
        lc = float(kl[-1].get('c') or 0)
        if lc <= 0:
            continue
        diff = abs(lc - price) / price * 100
        if diff > 0.1:
            bad += 1
            if len(bad_samples) < 5:
                bad_samples.append({'code': code, 'kline': lc, 'real': price, 'diff': round(diff, 2)})
        else:
            ok += 1
    return {'checked': len(codes), 'ok': ok, 'bad': bad,
            'bad_pct': round(bad / max(ok + bad, 1) * 100, 1), 'samples': bad_samples}


if __name__ == '__main__':
    if '--verify' in sys.argv:
        print(json.dumps(verify(), ensure_ascii=False, indent=1))
    else:
        print(json.dumps(rebuild(), ensure_ascii=False, indent=1))
        print()
        print('校验:')
        print(json.dumps(verify(), ensure_ascii=False, indent=1))
