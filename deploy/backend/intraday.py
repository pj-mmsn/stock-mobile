# -*- coding: utf-8 -*-
"""intraday.py —— 分时分析（主力行为推断）

## 为什么必须有分时

日 K 只能看到「结果」，分时才能看到「过程」。
同样是一根 -4.5% 的阴线，含义完全不同：

  冰山冷热 000530 (2026-11-27) 分时：
    09:30  16.88  ← 高开 +4.4%
    09:31  16.46
    09:32  15.50  ← 2 分钟内砸掉 1.38 元 (-8.2%)
    ...
    15:30  15.45
  → 高开暴跌 = 主力借高开出货，全天单边下杀

  如果只是看日K的 -4.5%，会误以为是"回调"，实际是出货。

## 数据源（实测可用）
  腾讯  https://web.ifzq.gtimg.cn/appstock/app/minute/query?code=sz002242
        返回 267 条，格式 "0930 42.82 26527 113588614.00" = 时间 价 累计量 累计额
  东财  push2his .../trends2/get  返回 241 条（含均价）

## 主力行为判定规则（公开打法总结）
  高开低走 + 早盘放量     → 出货
  低开高走 + 放量         → 抢筹
  尾盘 30 分钟拉升        → 护盘 / 做次日预期
  尾盘 30 分钟跳水        → 出货 / 不计成本
  全天站上分时均价线       → 强势控盘
  跌破均价线后不回         → 弱势
  早盘集中放量后缩量阴跌   → 派发完成
"""
import json
import time
from datetime import datetime

VERSION = 'intraday-2026-11-30'

_TX = 'https://web.ifzq.gtimg.cn/appstock/app/minute/query?code=%s'


def _f(x, d=0.0):
    try:
        return float(x)
    except Exception:
        return d


def secid_to_tx(code, secid=None):
    """6 位代码 → 腾讯代码（sz002242 / sh603960）"""
    c = str(code)
    if c.startswith(('60', '68', '9')):
        return 'sh' + c
    return 'sz' + c


def fetch_minute(code):
    """拉当日分时 → [{t, price, cum_vol, cum_amt}]

    返回 None 表示不可用（非交易时段/接口异常/该股无分时）
    """
    import importlib
    P = importlib.import_module('predict_server')
    tx = secid_to_tx(code)
    try:
        d = P.fetch(_TX % tx, retries=2, timeout=12)
    except Exception:
        return None
    if isinstance(d, bytes):
        d = d.decode('utf-8', 'ignore')
    if isinstance(d, str):
        try:
            d = json.loads(d)
        except Exception:
            return None
    node = ((d or {}).get('data') or {}).get(tx) or {}
    data = node.get('data') or {}
    rows = data.get('data') if isinstance(data, dict) else None
    if not rows:
        return None

    out = []
    prev_cum_v = 0.0
    prev_cum_a = 0.0
    for line in rows:
        parts = str(line).split()
        if len(parts) < 3:
            continue
        try:
            hhmm = parts[0]
            price = float(parts[1])
            cum_v = float(parts[2]) if len(parts) > 2 else 0.0
            cum_a = float(parts[3]) if len(parts) > 3 else 0.0
        except Exception:
            continue
        # 累计量转成每分钟增量
        vol = cum_v - prev_cum_v
        amt = cum_a - prev_cum_a
        if vol < 0:
            vol = 0
        if amt < 0:
            amt = 0
        prev_cum_v, prev_cum_a = cum_v, cum_a
        out.append({
            't': hhmm,
            'p': round(price, 3),
            'v': round(vol, 0),
            'a': round(amt, 0),
        })
    dt = (data.get('date') if isinstance(data, dict) else None) or node.get('date')
    return {'date': dt, 'bars': out} if out else None


def _hhmm_to_min(t):
    try:
        s = str(t)
        return int(s[:2]) * 60 + int(s[2:4])
    except Exception:
        return 0


def analyze_intraday(code, quote=None):
    """分时 + 主力行为分析

    quote: 可选，行情快照（需要 pre_close 算开盘涨幅）
    """
    raw = fetch_minute(code)
    if not raw:
        return None
    bars = raw['bars']
    if len(bars) < 10:
        return None

    prices = [b['p'] for b in bars]
    vols = [b['v'] for b in bars]
    amts = [b['a'] for b in bars]

    open_p = prices[0]
    close_p = prices[-1]
    high_p = max(prices)
    low_p = min(prices)
    hi_i = prices.index(high_p)
    lo_i = prices.index(low_p)

    total_amt = sum(amts)
    total_vol = sum(vols)
    # 分时均价（成交额/成交量，兼容手数单位）
    vwap = (total_amt / total_vol / 100.0) if total_vol > 0 else close_p
    if not (low_p * 0.5 <= vwap <= high_p * 1.5):
        vwap = sum(prices) / len(prices)     # 单位对不上时退化用算术均值

    pre_close = None
    if quote:
        pre_close = _f(quote.get('pre_close'), 0) or None
    open_chg = ((open_p / pre_close - 1) * 100) if pre_close else None
    close_chg = ((close_p / pre_close - 1) * 100) if pre_close else None

    # 各时段成交额占比
    def amt_between(m0, m1):
        s = 0.0
        for b in bars:
            m = _hhmm_to_min(b['t'])
            if m0 <= m < m1:
                s += b['a']
        return s

    am_first = amt_between(9 * 60 + 30, 10 * 60 + 30)      # 早盘1小时
    am_mid = amt_between(10 * 60 + 30, 11 * 60 + 30)
    pm_mid = amt_between(13 * 60, 14 * 60 + 30)
    pm_last = amt_between(14 * 60 + 30, 15 * 60 + 1)       # 尾盘30分钟

    def pct(x):
        return round(x / total_amt * 100, 1) if total_amt > 0 else 0.0

    # 尾盘涨跌
    last30 = [b for b in bars if _hhmm_to_min(b['t']) >= 14 * 60 + 30]
    tail_chg = None
    if len(last30) >= 2:
        t0 = last30[0]['p']
        if t0 > 0:
            tail_chg = round((last30[-1]['p'] / t0 - 1) * 100, 2)

    # 均价线上/下时间占比
    above = sum(1 for p in prices if p >= vwap)
    above_ratio = round(above / len(prices) * 100, 1)

    # ── 形态判定 ──
    patterns = []
    adv = None      # 主力行为
    level = 'info'

    high_chg = ((high_p / pre_close - 1) * 100) if pre_close else None
    low_chg = ((low_p / pre_close - 1) * 100) if pre_close else None

    # ① 高开低走
    if open_chg is not None and high_chg is not None:
        if open_chg >= 2 and close_chg is not None and close_chg <= open_chg - 4 and hi_i <= len(prices) * 0.35:
            patterns.append('高开低走')
            adv = '主力借高开出货'
            level = 'bad'
        # ② 低开高走
        elif open_chg <= -2 and close_chg is not None and close_chg >= open_chg + 4 and lo_i <= len(prices) * 0.35:
            patterns.append('低开高走')
            adv = '低开抢筹'
            level = 'good'

    # ③ 开盘急杀（前5分钟跌超3%）
    if len(prices) > 6:
        first5 = (prices[5] / prices[0] - 1) * 100
        if first5 <= -3:
            patterns.append('开盘急杀 %.1f%%' % first5)
            if adv is None:
                adv = '开盘集中抛压'
                level = 'bad'

    # ④ 尾盘异动
    if tail_chg is not None:
        if tail_chg >= 2:
            patterns.append('尾盘拉升 %+.1f%%' % tail_chg)
            if adv is None:
                adv = '尾盘护盘/做次日预期'
                level = 'good'
        elif tail_chg <= -2:
            patterns.append('尾盘跳水 %+.1f%%' % tail_chg)
            adv = '尾盘不计成本出货'
            level = 'bad'

    # 收盘在当日区间的位置（0=最低 100=最高）—— 强弱主判据
    rng = high_p - low_p
    close_pos = round((close_p - low_p) / rng * 100, 1) if rng > 0 else 50.0

    # ⑤ 均价线关系
    if above_ratio >= 80:
        patterns.append('全天站上均价线')
        if adv is None:
            adv = '多方控盘'
            level = 'good'
    elif above_ratio <= 20:
        patterns.append('全天均价线下方')
        if adv is None:
            adv = '空方压制'
            level = 'bad'

    # ⑥ 早盘放量后缩量 —— 含义取决于收盘位置
    #    封涨停缩量 = 封板锁筹（强势）
    #    收盘在低位缩量 = 派发完成（弱势）
    if pct(am_first) >= 45 and pct(pm_last) <= 15:
        if close_pos >= 80:
            patterns.append('早盘放量后封板缩量')
            if adv is None:
                adv = '封板锁筹'
                level = 'good'
        elif close_pos <= 35:
            patterns.append('早盘放量(%.0f%%)后缩量阴跌' % pct(am_first))
            if adv is None:
                adv = '早盘派发'
                level = 'bad'
        else:
            patterns.append('早盘集中放量(%.0f%%)后观望' % pct(am_first))

    if adv is None:
        adv = '无明显主力行为'
        level = 'info'

    return {
        'ok': True,
        'date': raw.get('date'),
        'pre_close': pre_close,
        'open': round(open_p, 3),
        'close': round(close_p, 3),
        'high': round(high_p, 3),
        'low': round(low_p, 3),
        'vwap': round(vwap, 3),
        'open_chg': round(open_chg, 2) if open_chg is not None else None,
        'close_chg': round(close_chg, 2) if close_chg is not None else None,
        'high_chg': round(high_chg, 2) if high_chg is not None else None,
        'low_chg': round(low_chg, 2) if low_chg is not None else None,
        'high_time': bars[hi_i]['t'],
        'low_time': bars[lo_i]['t'],
        'tail_chg': tail_chg,
        'above_vwap_ratio': above_ratio,
        'close_position': close_pos,
        'amt_pct': {
            'early': pct(am_first), 'am_mid': pct(am_mid),
            'pm_mid': pct(pm_mid), 'tail': pct(pm_last),
        },
        'patterns': patterns,
        'behavior': adv,
        'level': level,
        'bars': bars,        # 前端画分时图
    }


if __name__ == '__main__':
    import sys
    sys.path.insert(0, '/opt/stock-mobile/backend')
    import predict_server as P
    for code in ('000530', '002242', '603960'):
        q = {}
        try:
            raw = P._REDIS.hget('sm:quotes', code)
            if raw:
                q = json.loads(raw if isinstance(raw, str) else raw.decode())
        except Exception:
            pass
        r = analyze_intraday(code, q)
        print('=' * 78)
        if not r:
            print('  %s 无分时数据' % code)
            continue
        print('  %s %s  date=%s' % (code, q.get('name') or '', r['date']))
        print('  开%s(%s) 高%s(%s) 低%s(%s) 收%s(%s)  均价%s' % (
            r['open'], r['open_chg'], r['high'], r['high_chg'],
            r['low'], r['low_chg'], r['close'], r['close_chg'], r['vwap']))
        print('  最高点时间 %s / 最低点时间 %s / 尾盘 %s%%' % (
            r['high_time'], r['low_time'], r['tail_chg']))
        print('  站上均价线 %.0f%%  成交分布: 早盘%.0f%% 尾盘%.0f%%' % (
            r['above_vwap_ratio'], r['amt_pct']['early'], r['amt_pct']['tail']))
        print('  形态:', r['patterns'])
        print('  主力行为:', r['behavior'], '(%s)' % r['level'])
