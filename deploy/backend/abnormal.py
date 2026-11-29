# -*- coding: utf-8 -*-
"""abnormal.py 升级：补「窗口内异动次数」统计

## 用户指出的缺失
我原来只算了「累计涨幅 vs 阈值」，漏掉了真正的监管规则：
  严重异常波动（触发停牌核查）的判定，除了累计涨幅，还有**次数**：
    沪深主板：连续 10 个交易日内 **4 次** 出现同向普通异动
    创业板/科创板：连续 10 个交易日内 **3 次** 出现同向普通异动

"同向" = 都是向上（或都是向下），不能一涨一跌混算。

## 判定一次「普通异动」的条件（按日）
  对交易日 T，若 (close_T / close_{T-3} - 1) × 100 >= 阈值 → T 日是一个向上异动日
  主板阈值 20%，双创 30%

## 实测意义
一只票 10 天内被认定 3~4 次异动，就会被交易所重点监控，
大概率被要求停牌核查 —— 这类票绝对不能追，而且要赶紧跑。
"""
import json
import time

VERSION = 'abnormal-2026-11-30b'

BOARD_MAIN = '主板'
BOARD_GEM = '双创'

TH_3D = {BOARD_MAIN: 20.0, BOARD_GEM: 30.0}
TH_10D = 100.0
TH_30D = 200.0

# 严重异动 次数门槛
CNT_LIMIT = {BOARD_MAIN: 4, BOARD_GEM: 3}
CNT_WINDOW = 10


def board_of(code):
    c = str(code)
    return BOARD_GEM if c.startswith(('30', '68')) else BOARD_MAIN


def count_abnormal_events(closes, th3, window=CNT_WINDOW):
    """统计最近 window 个交易日内，触发「3日累计涨幅 >= th3」的天数（向上同向）"""
    if len(closes) < 4:
        return 0, []
    n = 0
    dates = []
    start = max(3, len(closes) - window)
    for i in range(start, len(closes)):
        b = closes[i - 3]
        if not b or b <= 0:
            continue
        cum = (closes[i] / b - 1) * 100
        if cum >= th3:
            n += 1
            dates.append(i)
    return n, dates


def compute_abnormal(code, closes):
    """closes: 最近 >= 32 根收盘价（升序，最后一根是当日）"""
    if not closes or len(closes) < 4:
        return None
    cur = closes[-1]
    if cur <= 0:
        return None
    board = board_of(code)
    th3 = TH_3D[board]
    limit_cnt = CNT_LIMIT[board]

    def cum(n):
        if len(closes) <= n:
            return None
        b = closes[-n - 1]
        if not b or b <= 0:
            return None
        return (cur / b - 1) * 100

    c3 = cum(3)
    c10 = cum(10) if len(closes) > 10 else None
    c30 = cum(30) if len(closes) > 30 else None

    # ⭐ 窗口内异动次数（真正的监管触发条件）
    ev_cnt, ev_idx = count_abnormal_events(closes, th3, CNT_WINDOW)

    risks = []
    level = 'safe'          # safe | near | triggered | super
    headroom = None
    stop_risk = False       # 是否接近停牌核查

    # ── ① 次数维度：10日内异动次数（最严厉）──
    if ev_cnt >= limit_cnt:
        level = 'super'
        stop_risk = True
        risks.append('10个交易日内已 %d 次同向异动（%s门槛 %d 次）→ 已达严重异常波动，'
                     '随时可能停牌核查' % (ev_cnt, board, limit_cnt))
    elif ev_cnt == limit_cnt - 1:
        stop_risk = True
        risks.append('10个交易日内已 %d 次同向异动，再异动 %d 次就触发严重异常波动（停牌核查）'
                     % (ev_cnt, limit_cnt - ev_cnt))
        level = 'near'

    # ── ② 3日普通异动 ──
    if c3 is not None:
        headroom = round(th3 - c3, 2)
        if c3 >= th3:
            risks.append('3日累计 %+.1f%%，今日触发普通异动（阈值 %.0f%%），累计 %d 次'
                         % (c3, th3, ev_cnt))
            if level in ('safe', 'near'):
                level = 'triggered'
        elif c3 >= th3 - 3:
            risks.append('3日累计 %+.1f%%，距普通异动阈值 %.0f%% 仅差 %.1f 个点，主力大概率卡异动'
                         % (c3, th3, headroom))
            if level == 'safe':
                level = 'near'

    # ── ③ 10日 / 30日 累计（另一条严重异动路径）──
    if c10 is not None:
        if c10 >= TH_10D:
            risks.append('10日累计 %+.1f%%，已触发严重异常波动（±100%%），有停牌核查风险' % c10)
            level = 'super'
            stop_risk = True
        elif c10 >= TH_10D - 15:
            risks.append('10日累计 %+.1f%%，接近严重异动阈值 100%%' % c10)
            if level == 'safe':
                level = 'near'
    if c30 is not None:
        if c30 >= TH_30D:
            risks.append('30日累计 %+.1f%%，已触发严重异常波动（±200%%）' % c30)
            level = 'super'
            stop_risk = True
        elif c30 >= TH_30D - 30:
            risks.append('30日累计 %+.1f%%，接近严重异动阈值 200%%' % c30)
            if level == 'safe':
                level = 'near'

    note = ''
    if level == 'near':
        note = ('卡异动：股价被压制在异动阈值下方，主力控盘特征。'
                '此类票次日高开走强概率大，但一旦触发异动会回调/停牌')
    elif level == 'super':
        note = '已进入严重异常波动区间，监管随时可能要求停牌核查，禁止追高'
    elif stop_risk:
        note = '异动次数接近严重异常波动门槛，随时可能触发停牌核查'

    return {
        'board': board,
        'threshold_3d': th3,
        'chg3': round(c3, 2) if c3 is not None else None,
        'chg10': round(c10, 2) if c10 is not None else None,
        'chg30': round(c30, 2) if c30 is not None else None,
        'headroom_3d': headroom,
        'event_count': ev_cnt,               # 10日内异动次数
        'event_limit': limit_cnt,            # 触发严重异动的次数门槛
        'event_window': CNT_WINDOW,
        'stop_risk': stop_risk,              # 是否接近停牌核查
        'level': level,                      # safe|near|triggered|super
        'risks': risks,
        'note': note,
    }


if __name__ == '__main__':
    import sys
    sys.path.insert(0, '/opt/stock-mobile/backend')
    import predict_server as P
    for code, secid, nm in (
        ('002242', '0.002242', '九阳股份'),
        ('603960', '1.603960', '克来机电'),
        ('301391', '0.301391', '卡莱特'),
        ('600520', '1.600520', '三佳科技'),
    ):
        kl = P.kline_get(secid)
        if not kl:
            print('  %s 无K线' % code)
            continue
        closes = [float(x.get('c') or 0) for x in kl][-35:]
        r = compute_abnormal(code, closes)
        print('  %-8s %-9s board=%-4s level=%-9s 3日%+7.2f%% 10日%+7.1f%% 异动次数=%d/%d 停牌风险=%s' % (
            code, nm, r['board'], r['level'], r['chg3'] or 0, r['chg10'] or 0,
            r['event_count'], r['event_limit'], r['stop_risk']))
        for x in r['risks']:
            print('      ' + x)
