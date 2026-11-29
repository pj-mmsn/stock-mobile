# -*- coding: utf-8 -*-
"""momentum.py —— 趋势/强势股引擎

## 为什么必须要这个

之前整套系统只认「涨停」，但 A 股大牛股不一定是涨停股：
  九阳股份 002242：近 20 日 +89.8%、成交 62.8 亿、北向+机构净买 5 亿
                    —— 这 20 天一次涨停都没有，全是连续大阳线
  我的旧系统对它输出「未涨停（非梯队）/ 不在涨停梯队内」→ 等于瞎了

两种赚钱模式必须都覆盖：
  ① 打板接力（游资主导）→ 涨停 → 连板 → 龙头     ← 原来只有这个
  ② 趋势加速（机构/北向主导）→ 不涨停但持续大涨   ← 新增

实测 11-27：涨停股 417 只成交 4527 亿；
            强势未涨停 1982 只成交 9861 亿（是涨停股的 218%）
            只看涨停 = 只看三分之一的资金。

## 算法
  趋势分 = 20日涨幅×1.0 + 5日涨幅×1.2 + min(成交额亿,150)×0.35 + min(换手,25)×0.6
  再叠加量比、市值修正

## 成本
  kline_get 单只 ~14ms（需 gzip 解压），全市场 4359 只约 60 秒
  → 必须放每日定时任务，不能在请求里算
"""
import json
import time
from datetime import datetime

from abnormal import compute_abnormal

VERSION = 'momentum-2026-11-30'


def _f(x, d=0.0):
    try:
        return float(x)
    except Exception:
        return d


def load_quotes():
    import importlib
    P = importlib.import_module('predict_server')
    out = {}
    try:
        for k, v in P._REDIS.hgetall('sm:quotes').items():
            kk = k.decode() if isinstance(k, bytes) else k
            vv = v.decode() if isinstance(v, bytes) else v
            try:
                out[kk] = json.loads(vv)
            except Exception:
                pass
    except Exception:
        pass
    return out


def compute_one(code, q):
    """单只股票的趋势指标"""
    import importlib
    P = importlib.import_module('predict_server')
    secid = q.get('secid')
    if not secid:
        secid = ('1.' if str(code).startswith(('60', '68', '9')) else '0.') + str(code)
    try:
        kl = P.kline_get(secid)
    except Exception:
        return None
    if not kl or len(kl) < 25:
        return None
    closes = []
    for b in kl[-35:]:
        closes.append(_f(b.get('c')))
    if len(closes) < 25 or closes[-1] <= 0:
        return None

    # 异动风险（卡异动）
    ab = None
    try:
        ab = compute_abnormal(code, closes)
    except Exception:
        ab = None

    cur = closes[-1]
    base = lambda n: closes[-n - 1] if len(closes) > n and closes[-n - 1] > 0 else None
    c5 = (cur / base(5) - 1) * 100 if base(5) else None
    c10 = (cur / base(10) - 1) * 100 if base(10) else None
    c20 = (cur / base(20) - 1) * 100 if base(20) else None

    amt = _f(q.get('amount')) / 1e8                  # 亿
    to = _f(q.get('turnover'))
    vr = _f(q.get('vol_ratio'))
    mcap = _f(q.get('mcap')) / 1e8                   # 亿

    score = 0.0
    if c20 is not None:
        score += c20 * 1.0
    if c5 is not None:
        score += c5 * 1.2
    score += min(amt, 150) * 0.35
    score += min(to, 25) * 0.6
    # 量比适度加分（过高可能是出货）
    if 1.2 <= vr <= 3.5:
        score += 5
    elif vr > 6:
        score -= 5
    # 异动修正：接近异动阈值 → 主力在压制，短期别追；已触发 → 停牌风险
    if ab is not None:
        if ab.get('level') == 'triggered':
            score -= 12
        elif ab.get('level') == 'near':
            score -= 4

    # 市值修正：超大盘趋势分打折（涨不动），微盘加分（弹性大）
    if mcap > 3000:
        score *= 0.85
    elif mcap < 60:
        score *= 0.9

    return {
        'code': str(code),
        'name': q.get('name') or '',
        'price': q.get('price'),
        'chg': q.get('chg'),
        'chg5': round(c5, 2) if c5 is not None else None,
        'chg10': round(c10, 2) if c10 is not None else None,
        'chg20': round(c20, 2) if c20 is not None else None,
        'amt': round(amt, 2),
        'turnover': round(to, 2),
        'vol_ratio': round(vr, 2),
        'mcap': round(mcap, 0),
        'score': round(score, 2) if score > 0 else 0.0,
        'abn': ab,
    }


def refresh_momentum(verbose=True, limit=0):
    """全市场算趋势指标 → Redis sm:momentum"""
    import importlib
    P = importlib.import_module('predict_server')

    quotes = load_quotes()
    t0 = time.time()
    store = {}
    n = 0
    for code, q in quotes.items():
        r = compute_one(code, q)
        if r:
            store[code] = r
        n += 1
        if limit and n >= limit:
            break
        if verbose and n % 1000 == 0:
            print('[MOM] %d/%d  已成功 %d  用时 %.0fs'
                  % (n, len(quotes), len(store), time.time() - t0), flush=True)

    if P._REDIS is not None and store:
        pipe = P._REDIS.pipeline()
        pipe.delete('sm:momentum')
        # 分批写入，避免单次命令过大
        items = list(store.items())
        for i in range(0, len(items), 800):
            chunk = dict(items[i:i + 800])
            pipe.hset('sm:momentum', mapping={
                k: json.dumps(v, ensure_ascii=False) for k, v in chunk.items()})
        pipe.set('sm:momentum_ts',
                 datetime.now().strftime('%Y-%m-%d %H:%M:%S'), ex=86400 * 5)
        pipe.execute()

    if verbose:
        print('[MOM] 完成: %d 只 / %.0fs' % (len(store), time.time() - t0), flush=True)
    return {'ok': True, 'stocks': len(store), 'elapsed_s': round(time.time() - t0, 1)}


def load_momentum():
    """读 sm:momentum → {code: {...}}"""
    import importlib
    P = importlib.import_module('predict_server')
    out = {}
    try:
        raw = P._REDIS.hgetall('sm:momentum') or {}
        for k, v in raw.items():
            kk = k.decode() if isinstance(k, bytes) else k
            vv = v.decode() if isinstance(v, bytes) else v
            out[kk] = json.loads(vv)
    except Exception:
        pass
    return out


def momentum_batch():
    """读 sm:momentum 的缓存（供 API 用）"""
    import importlib
    P = importlib.import_module('predict_server')
    try:
        ts = P._REDIS.get('sm:momentum_ts')
        return (ts.decode() if isinstance(ts, bytes) else ts) if ts else None
    except Exception:
        return None


def top_momentum(limit=30, min_amt=3.0, exclude_zt=None):
    """趋势榜 Top N

    min_amt: 最小成交额（亿），过滤掉流动性差的
    exclude_zt: 要排除的代码集合（通常是涨停股，已经在别处展示）
    """
    store = load_momentum()
    rows = []
    for code, r in store.items():
        if exclude_zt and code in exclude_zt:
            continue
        if _f(r.get('amt')) < min_amt:
            continue
        if _f(r.get('chg20'), -999) < 10:     # 20日涨幅至少 10% 才算趋势
            continue
        rows.append(r)
    rows.sort(key=lambda r: -_f(r.get('score')))
    return rows[:limit]


def get_one(code):
    """单只股票的趋势指标（从缓存）"""
    store = load_momentum()
    return store.get(str(code))


if __name__ == '__main__':
    import sys
    if '--refresh' in sys.argv:
        print(json.dumps(refresh_momentum(), ensure_ascii=False, indent=1))
    else:
        store = load_momentum()
        print('趋势缓存 %d 只, 更新时间 %s' % (len(store), momentum_batch()))
        print()
        print('  趋势榜 Top 20:')
        print('  %-8s %-10s %8s %8s %8s %9s %7s %8s' % (
            '代码', '名称', '今涨', '5日', '20日', '成交额', '换手', '趋势分'))
        for r in top_momentum(20):
            print('  %-8s %-10s %7.1f%% %7.1f%% %7.1f%% %7.1f亿 %6.1f%% %8.1f' % (
                r['code'], r['name'][:8], r.get('chg') or 0,
                r.get('chg5') or 0, r.get('chg20') or 0,
                r.get('amt') or 0, r.get('turnover') or 0, r.get('score') or 0))
