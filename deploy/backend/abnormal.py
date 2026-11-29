# -*- coding: utf-8 -*-
"""重写 abnormal.py 的核心：修正「异动窗口滚动」错误

## 用户指出的错误（完全正确）

原输出：「明日再涨超 1.30% 即触发普通异常波动公告」
实际：明日需涨 10.73% 才触发。误差 9.4 个百分点。

## 根本原因
3 日异动窗口是**滚动**的：
  今日窗口 = close_T     / close_{T-3}
  明日窗口 = close_{T+1} / close_{T-2}      ← 基准变了！

以冰山冷热 000530 为例：
  11-24 13.42  11-25 14.70  11-26 16.17  11-27 15.93
  今日窗口 = 15.93/13.42 - 1 = +18.70%          距阈值 1.30 点  ← 这是"今天已成事实的差距"
  明日窗口 = close_11-30 / 14.70 - 1
           触发 20% 需 close_11-30 >= 14.70×1.20 = 17.64
           即明日需涨 17.64/15.93 - 1 = +10.73%  ← 这才是"明天要涨多少"

## 正确设计：把「今日事实」和「明日条件」彻底分开

  today   = 今日窗口已发生的（事实）
  next3d  = 明日窗口触发所需涨幅（预测）
  next10d = 明日 10 日窗口触发所需涨幅（预测）
  next30d = 明日 30 日窗口触发所需涨幅（预测）

  need_chg 的含义：
    > 0   明日需涨这么多才触发
    <= 0  明日需跌超过 |need_chg|% 才"不"触发（即大概率继续触发）
    跌停也触发时：need_chg <= -10（主板 -10% / 双创 -20%）
"""
import json
import time

VERSION = 'abnormal-2026-11-30d'

BOARD_MAIN = '主板'
BOARD_GEM = '双创'

TH_3D = {BOARD_MAIN: 20.0, BOARD_GEM: 30.0}
TH_10D = 100.0
TH_30D = 200.0

CNT_LIMIT = {BOARD_MAIN: 4, BOARD_GEM: 3}
CNT_WINDOW = 10

# 跌停幅度（算"必然触发"用）
LIMIT_DOWN = {BOARD_MAIN: -10.0, BOARD_GEM: -20.0}


def board_of(code):
    c = str(code)
    return BOARD_GEM if c.startswith(('30', '68')) else BOARD_MAIN


def count_abnormal_events(closes, th3, window=CNT_WINDOW):
    """统计最近 window 个交易日内，触发「3日累计涨幅 >= th3」的天数（向上同向）"""
    if len(closes) < 4:
        return 0
    n = 0
    start = max(3, len(closes) - window)
    for i in range(start, len(closes)):
        b = closes[i - 3]
        if not b or b <= 0:
            continue
        if (closes[i] / b - 1) * 100 >= th3:
            n += 1
    return n


def _next_need(cur_close, base_close, th_pct, board):
    """明日窗口：算出触发所需涨幅

    cur_close  : 今日收盘
    base_close : 明日窗口的基准（close_{T-2} / close_{T-9} / close_{T-29}）
    th_pct     : 阈值百分比（如 20 表示 +20%）
    """
    if not cur_close or cur_close <= 0 or not base_close or base_close <= 0:
        return None
    need_close = base_close * (1 + th_pct / 100.0)
    need_chg = (need_close / cur_close - 1) * 100
    limit_dn = LIMIT_DOWN[board]
    if need_chg <= limit_dn:
        state = 'inevitable'      # 跌停也超阈值 → 明日必然触发
    elif need_chg <= 0:
        state = 'likely'          # 需下跌一定幅度才避免 → 大概率触发
    elif need_chg <= 3:
        state = 'close'           # 差一点就触发
    else:
        state = 'far'             # 还有距离
    return {
        'base_close': round(base_close, 2),
        'need_close': round(need_close, 2),
        'need_chg': round(need_chg, 2),
        'state': state,
    }


def _desc_next(label, nd, cur_close):
    """把 next 结构翻译成人话"""
    if not nd:
        return ''
    st = nd['state']
    nc = nd['need_chg']
    th = nd['need_close']
    if st == 'inevitable':
        return '明日%s无论涨跌都会触发（跌停也不够）' % label
    if st == 'likely':
        return '明日%s需跌超 %.2f%% 才能避免触发（大概率会触发）' % (label, abs(nc))
    if st == 'close':
        return '明日%s涨 %.2f%% 即触发（收盘需达 %.2f）' % (label, nc, th)
    return '明日%s需涨 %.2f%% 才触发（收盘需达 %.2f）' % (label, nc, th)


def compute_abnormal(code, closes, dates=None):
    """closes: 最近 >= 32 根收盘价（升序，最后一根是当日）

    dates: 对应的日期（可选，用于说明窗口基准日）
    """
    if not closes or len(closes) < 4:
        return None
    cur = closes[-1]
    if cur <= 0:
        return None
    board = board_of(code)
    th3 = TH_3D[board]

    def cum(n):
        if len(closes) <= n:
            return None
        b = closes[-n - 1]
        if not b or b <= 0:
            return None
        return (cur / b - 1) * 100

    # ── 今日窗口（历史事实） ──
    c3 = cum(3)
    c10 = cum(10) if len(closes) > 10 else None
    c30 = cum(30) if len(closes) > 30 else None
    today_triggered = bool(c3 is not None and c3 >= th3)
    today_gap = round(th3 - c3, 2) if c3 is not None else None

    # ── 明日窗口（滚动后预测） ──
    # 明日 3日窗口基准 = close_{T-2} = closes[-3]
    nd3 = _next_need(cur, closes[-3] if len(closes) >= 3 else None, th3, board)
    # 明日 10日窗口基准 = close_{T-9} = closes[-10]
    nd10 = _next_need(cur, closes[-10] if len(closes) >= 10 else None, TH_10D, board)
    # 明日 30日窗口基准 = close_{T-29} = closes[-30]
    nd30 = _next_need(cur, closes[-30] if len(closes) >= 30 else None, TH_30D, board)

    ev_cnt = count_abnormal_events(closes, th3, CNT_WINDOW)
    limit_cnt = CNT_LIMIT[board]

    # ── 事实（已发生） ──
    facts = []
    if c3 is not None:
        facts.append('今日3日累计 %+.2f%%（%s阈值 %.0f%%）%s' % (
            c3, board, th3, '，已触发' if today_triggered else '，未触发'))
    if c10 is not None:
        facts.append('今日10日累计 %+.2f%%（严重异动阈值 100%%）' % c10)
    if ev_cnt:
        facts.append('近%d个交易日已 %d 次同向异动（%s门槛 %d 次）' % (
            CNT_WINDOW, ev_cnt, board, limit_cnt))

    # ── 前瞻（明日会怎样） ──
    forward = []
    if nd3:
        forward.append(_desc_next('3日异动', nd3, cur))
    if ev_cnt >= limit_cnt:
        forward.append('明日若继续触发，异动次数将达 %d 次，维持严重异常波动状态' % (ev_cnt + 1))
    elif ev_cnt == limit_cnt - 1:
        forward.append('明日若再触发 1 次即达严重异常波动（停牌核查）')
    if nd10 and nd10['state'] in ('close', 'likely', 'inevitable'):
        forward.append(_desc_next('10日严重异动', nd10, cur))

    # ── 等级 ──
    level = 'safe'
    stop_risk = False
    if ev_cnt >= limit_cnt or (c10 is not None and c10 >= TH_10D) or (c30 is not None and c30 >= TH_30D):
        level = 'super'
        stop_risk = True
    elif today_triggered:
        level = 'triggered'
    elif nd3 and nd3['state'] in ('close', 'likely', 'inevitable'):
        level = 'near'
    elif ev_cnt == limit_cnt - 1:
        level = 'near'
        stop_risk = True

    return {
        'board': board,
        'threshold_3d': th3,
        'event_count': ev_cnt,
        'event_limit': limit_cnt,
        'event_window': CNT_WINDOW,
        'stop_risk': stop_risk,
        'level': level,
        # 今日（事实）
        'today': {
            'cum3': round(c3, 2) if c3 is not None else None,
            'cum10': round(c10, 2) if c10 is not None else None,
            'cum30': round(c30, 2) if c30 is not None else None,
            'triggered': today_triggered,
            'gap': today_gap,
        },
        # 明日（预测）
        'next': {'d3': nd3, 'd10': nd10, 'd30': nd30},
        'facts': facts,
        'forward': forward,
    }


if __name__ == '__main__':
    import sys
    sys.path.insert(0, '/opt/stock-mobile/backend')
    import predict_server as P
    for code, secid, nm in (
        ('002242', '0.002242', '九阳股份'),
        ('000530', '0.000530', '冰山冷热'),
        ('603960', '1.603960', '克来机电'),
        ('600520', '1.600520', '三佳科技'),
    ):
        kl = P.kline_get(secid)
        if not kl:
            continue
        closes = [float(x.get('c') or 0) for x in kl][-35:]
        dates = [x.get('t') for x in kl][-35:]
        r = compute_abnormal(code, closes, dates)
        print('=' * 78)
        print('  %s %s  等级=%s 异动%d/%d次' % (nm, code, r['level'], r['event_count'], r['event_limit']))
        print('  【今日事实】')
        for x in r['facts']:
            print('     · ' + x)
        print('  【明日预测】')
        for x in r['forward']:
            print('     → ' + x)
        print()
