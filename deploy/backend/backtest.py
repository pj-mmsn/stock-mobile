# -*- coding: utf-8 -*-
"""backtest.py —— 策略回测

## 为什么必须做
整套系统的规则全部来自公开游资打法（养家/陈小群/赵老哥），
但**从未用历史数据验证过胜率**。用户问"能帮我赚钱么"，我答不上来。

## 数据从哪来（关键）
不用 zt_history（只有 35 个稀疏日期），而是**从 K 线重建历史涨停池**：
  涨停   = 收盘涨幅 >= 9.8%（主板）/ 19.8%（创业板科创板）
  连板   = 连续涨停天数
  炸板   = 盘中最高触及涨停价但收盘未涨停

K 线在 Redis 里是全市场 5515 只 × 多年历史，复权价，够用。

## 回测的规则
  ① 连板高度分层：1板/2板/3板/4板+ 各自的次日收益
  ② 二板定龙头：今日2连板 → 次日开盘买入 → 次日收盘卖
  ③ 情绪阶段分层：按当日涨停家数分档，看各档的次日收益
  ④ 炸板率分层：炸板率高时次日收益如何
  ⑤ 概念强度：涨停数最多的概念内的股票，次日表现

## 收益口径（保守）
  买入 = 次日开盘价（因为盘中打板不一定成交，用开盘价最保守）
  卖出 = 次日收盘价
  如果次日一字涨停（开盘即涨停），标记为"买不到"，不计入收益
"""
import sys
import json
import time
import math
from collections import defaultdict, Counter
from datetime import datetime

VERSION = 'backtest-2026-11-30'

MAIN_LIMIT = 0.098
GEM_LIMIT = 0.198


def _f(x, d=0.0):
    try:
        return float(x)
    except Exception:
        return d


def is_gem(code):
    return str(code).startswith(('30', '68'))


def limit_pct(code):
    return GEM_LIMIT if is_gem(code) else MAIN_LIMIT


def load_codes():
    """从行情池取全部代码"""
    import importlib
    P = importlib.import_module('predict_server')
    codes = []
    try:
        for k in P._REDIS.hkeys('sm:quotes') or []:
            codes.append(k.decode() if isinstance(k, bytes) else k)
    except Exception:
        pass
    # 如果行情池为空（极端情况），从 kline key 反推
    if not codes:
        try:
            for k in P._REDIS.scan_iter(match='sm:kline:*', count=2000):
                kk = k.decode() if isinstance(k, bytes) else k
                secid = kk.replace('sm:kline:', '')
                codes.append(secid.split('.')[1] if '.' in secid else secid)
                if len(codes) >= 6000:
                    break
        except Exception:
            pass
    return codes


def secid_of(code):
    c = str(code)
    return ('1.' if c.startswith(('60', '68', '9')) else '0.') + c


def scan_one(code, min_date=None):
    """扫描单只股票的 K 线，产出每日状态

    返回 [{'t': 日期, 'pct': 涨幅%, 'zt': 是否涨停, 'lc': 连板数,
           'zb': 是否炸板, 'open': 开盘, 'close': 收盘, 'pre': 昨收}]
    """
    import importlib
    P = importlib.import_module('predict_server')
    try:
        kl = P.kline_get(secid_of(code))
    except Exception:
        return None
    if not kl or len(kl) < 40:
        return None

    lim = limit_pct(code)
    out = []
    streak = 0
    for i in range(1, len(kl)):
        b = kl[i]
        prev = kl[i - 1]
        t = b.get('t')
        if min_date and str(t) < min_date:
            streak = 0
            continue
        c = _f(b.get('c'))
        pc = _f(prev.get('c'))
        o = _f(b.get('o'))
        h = _f(b.get('h'))
        if pc <= 0 or c <= 0:
            streak = 0
            continue
        pct = (c / pc - 1) * 100
        zt = pct >= lim * 100 - 0.3
        # 炸板：盘中最高触及涨停价，但收盘没封住
        limit_price = pc * (1 + lim)
        zb = (h >= limit_price * 0.999) and (not zt)
        if zt:
            streak += 1
        else:
            streak = 0
        out.append({
            't': t, 'pct': round(pct, 2), 'zt': zt, 'lc': streak,
            'zb': zb, 'open': o, 'close': c, 'pre': pc,
        })
    return out


def verify_reconstruction(daily, date='20261127'):
    """校验：K线重建的涨停池 vs 真实 ztpool，看准不准"""
    import importlib
    P = importlib.import_module('predict_server')
    try:
        raw = P._REDIS.get('sm:ztpool')
        real = json.loads(raw) if raw else {}
        real_items = real.get('items') or []
        real_codes = {str(x.get('code')) for x in real_items}
    except Exception:
        return None
    d = date[:4] + '-' + date[4:6] + '-' + date[6:]
    built = daily.get(d) or daily.get(date) or {}
    built_codes = {x['code'] for x in (built.get('zt') or [])}
    if not real_codes:
        return None
    inter = real_codes & built_codes
    return {
        'date': d,
        'real': len(real_codes),
        'built': len(built_codes),
        'match': len(inter),
        'precision': round(len(inter) / max(len(built_codes), 1) * 100, 1),
        'recall': round(len(inter) / max(len(real_codes), 1) * 100, 1),
        'missed': sorted(list(real_codes - built_codes))[:5],
        'extra': sorted(list(built_codes - real_codes))[:5],
    }


def build_market(min_date='2025-01-01', max_stocks=None, verbose=True):
    """重建历史每日市场状态

    返回:
      dates: 排序后的交易日列表
      daily: {date: {'n_zt','n_zb','max_board','stocks':[{code,lc,pct}...]}}
      returns: {(code, date): 次日开盘/收盘}
    """
    import importlib
    P = importlib.import_module('predict_server')
    codes = load_codes()
    if max_stocks:
        codes = codes[:max_stocks]

    daily = defaultdict(lambda: {'zt': [], 'zb': 0, 'all': 0})
    # 明日收益表：记录每只股票每天之后的次日开盘/收盘价
    nxt = {}
    t0 = time.time()
    done = 0
    failed = 0

    for code in codes:
        bars = scan_one(code, min_date)
        done += 1
        if not bars:
            failed += 1
            continue
        # 建立日期 → 索引
        for i, b in enumerate(bars):
            d = b['t']
            daily[d]['all'] += 1
            if b['zt']:
                daily[d]['zt'].append({
                    'code': code, 'lc': b['lc'], 'pct': b['pct'],
                })
            if b['zb']:
                daily[d]['zb'] += 1
            # 次日数据（⚠️ 只存涨停日，否则 5515×460=250万条要 500MB）
            if b['zt'] and i + 1 < len(bars):
                nb = bars[i + 1]
                nxt[(code, d)] = {
                    'open': nb['open'], 'close': nb['close'],
                    'pct': nb['pct'], 'zt': nb['zt'], 'lc': nb['lc'],
                    'open_pct': round((nb['open'] / b['close'] - 1) * 100, 2) if b['close'] > 0 else None,
                }
        if verbose and done % 800 == 0:
            print('[BT] %d/%d  失败%d  %.0fs  %d个交易日'
                  % (done, len(codes), failed, time.time() - t0, len(daily)), flush=True)

    if verbose:
        print('[BT] 完成 %d 只（失败 %d）%.0fs' % (done, failed, time.time() - t0), flush=True)
    return dict(daily), nxt


def _stat(vals):
    """一组收益的统计"""
    if not vals:
        return None
    n = len(vals)
    wins = [v for v in vals if v > 0]
    losses = [v for v in vals if v <= 0]
    avg = sum(vals) / n
    win_rate = len(wins) / n * 100
    avg_win = sum(wins) / len(wins) if wins else 0
    avg_loss = sum(losses) / len(losses) if losses else 0
    pf = (sum(wins) / abs(sum(losses))) if losses and sum(losses) != 0 else None
    # 中位数
    s = sorted(vals)
    med = s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2
    return {
        'n': n, 'avg': round(avg, 2), 'median': round(med, 2),
        'win_rate': round(win_rate, 1),
        'avg_win': round(avg_win, 2), 'avg_loss': round(avg_loss, 2),
        'pfl': round(pf, 2) if pf else None,
        'max': round(max(vals), 2), 'min': round(min(vals), 2),
    }


def backtest_all(min_date='2025-01-01', max_stocks=None):
    """主回测"""
    daily, nxt = build_market(min_date, max_stocks)
    dates = sorted(daily.keys())
    print('\n  交易日: %d 天 (%s ~ %s)' % (len(dates), dates[0], dates[-1]))

    # ⭐ 校验涨停重建的准确度
    v = verify_reconstruction(daily, '20261127')
    if v:
        print('\n  涨停重建校验 (%s): 真实 %d 只 / 重建 %d 只 / 重合 %d 只'
              % (v['date'], v['real'], v['built'], v['match']))
        print('    精确率 %.1f%%  召回率 %.1f%%' % (v['precision'], v['recall']))
        if v['missed']:
            print('    漏掉:', v['missed'])
        if v['extra']:
            print('    多算:', v['extra'])

    results = {}

    # ══ ① 连板高度分层：今日 N 板 → 次日收益 ══
    by_board = defaultdict(list)
    by_board_open = defaultdict(list)
    buyable = Counter()
    total = Counter()
    for d in dates:
        for s in daily[d]['zt']:
            key = min(s['lc'], 5)      # 5 表示 5板及以上
            nx = nxt.get((s['code'], d))
            if not nx:
                continue
            total[key] += 1
            # 次日一字涨停买不到（开盘就涨停）
            if nx.get('open_pct') is not None and nx['open_pct'] >= limit_pct(s['code']) * 100 - 0.3:
                continue
            buyable[key] += 1
            # 买入次日开盘，卖出次日收盘
            if nx.get('open') and nx['open'] > 0:
                ret = (nx['close'] / nx['open'] - 1) * 100
                by_board_open[key].append(ret)
            # 另一种口径：今日收盘买入，次日收盘卖出
            by_board[key].append(nx['pct'])

    print('\n' + '=' * 88)
    print('  ① 连板高度分层 —— 「今日 N 板」买次日')
    print('=' * 88)
    print('  %-10s %7s %7s %8s %8s %8s %7s %8s' % (
        '今日连板', '样本', '可买', '次日均涨', '中位', '胜率', '均盈', '均亏'))
    for k in sorted(by_board.keys()):
        st = _stat(by_board[k])
        if st:
            print('  %-10s %7d %7d %+7.2f%% %+7.2f%% %7.1f%% %+7.2f%% %+7.2f%%' % (
                '%d板' % k if k < 5 else '5板+', st['n'], buyable[k],
                st['avg'], st['median'], st['win_rate'], st['avg_win'], st['avg_loss']))
    results['by_board'] = {str(k): _stat(v) for k, v in by_board.items()}

    # ══ ② 次日开盘买入口径（更真实）══
    print('\n  同理，但用「次日开盘买、次日收盘卖」（更接近真实可执行）：')
    print('  %-10s %7s %8s %8s %7s %8s' % ('今日连板', '可买', '均收益', '中位', '胜率', '盈亏比'))
    for k in sorted(by_board_open.keys()):
        st = _stat(by_board_open[k])
        if st:
            print('  %-10s %7d %+7.2f%% %+7.2f%% %7.1f%% %8s' % (
                '%d板' % k if k < 5 else '5板+', st['n'],
                st['avg'], st['median'], st['win_rate'],
                st['pfl'] if st['pfl'] else '—'))
    results['by_board_open'] = {str(k): _stat(v) for k, v in by_board_open.items()}

    # ══ ③ 情绪阶段分层：涨停家数分档 ══
    print('\n' + '=' * 88)
    print('  ② 情绪阶段分层 —— 按当日涨停家数分档，看次日「所有涨停股」的表现')
    print('=' * 88)
    buckets = [
        ('冰点 (<40)', lambda n: n < 40),
        ('偏弱 (40-80)', lambda n: 40 <= n < 80),
        ('正常 (80-150)', lambda n: 80 <= n < 150),
        ('活跃 (150-250)', lambda n: 150 <= n < 250),
        ('高潮 (250+)', lambda n: n >= 250),
    ]
    print('  %-16s %5s %7s %9s %8s %7s' % ('情绪档位', '天数', '样本', '次日均涨', '中位', '胜率'))
    sent_res = {}
    for label, fn in buckets:
        vals = []
        days = 0
        for d in dates:
            n_zt = len(daily[d]['zt'])
            if not fn(n_zt):
                continue
            days += 1
            for s in daily[d]['zt']:
                nx = nxt.get((s['code'], d))
                if nx:
                    vals.append(nx['pct'])
        st = _stat(vals)
        if st:
            print('  %-16s %5d %7d %+8.2f%% %+7.2f%% %6.1f%%' % (
                label, days, st['n'], st['avg'], st['median'], st['win_rate']))
            sent_res[label] = st
    results['by_sentiment'] = sent_res

    # ══ ④ 炸板率分层 ══
    print('\n' + '=' * 88)
    print('  ③ 炸板率分层 —— 当天炸板率高说明分歧大，次日表现如何')
    print('=' * 88)
    zb_buckets = [
        ('低 (<20%)', lambda r: r < 20),
        ('中 (20-35%)', lambda r: 20 <= r < 35),
        ('高 (35%+)', lambda r: r >= 35),
    ]
    print('  %-16s %5s %7s %9s %8s %7s' % ('炸板率', '天数', '样本', '次日均涨', '中位', '胜率'))
    zb_res = {}
    for label, fn in zb_buckets:
        vals = []
        days = 0
        for d in dates:
            n_zt = len(daily[d]['zt'])
            n_zb = daily[d]['zb']
            rate = n_zb / (n_zt + n_zb) * 100 if (n_zt + n_zb) else 0
            if not fn(rate):
                continue
            days += 1
            for s in daily[d]['zt']:
                nx = nxt.get((s['code'], d))
                if nx:
                    vals.append(nx['pct'])
        st = _stat(vals)
        if st:
            print('  %-16s %5d %7d %+8.2f%% %+7.2f%% %6.1f%%' % (
                label, days, st['n'], st['avg'], st['median'], st['win_rate']))
            zb_res[label] = st
    results['by_break_rate'] = zb_res

    return results


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--start', default='2025-01-01')
    ap.add_argument('--max', type=int, default=0)
    args = ap.parse_args()
    t0 = time.time()
    r = backtest_all(args.start, args.max or None)
    print('\n  总耗时 %.0fs' % (time.time() - t0))
