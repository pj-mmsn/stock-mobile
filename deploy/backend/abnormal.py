# -*- coding: utf-8 -*-
"""给 momentum.py 增加异动风险计算（卡异动）

## A股异动规则（2025 现行）
普通异常波动（发公告，不停牌）：
  主板(60/00):  连续 3 个交易日收盘价涨跌幅偏离值累计 ±20%
  双创(30/68):  连续 3 个交易日 ±30%
严重异常波动（停牌核查）：
  主板: 连续 10 个交易日内 4 次同向普通异动
  双创: 连续 10 个交易日内 3 次同向普通异动
  全部: 连续 10 个交易日累计涨跌幅偏离值 ±100%（-50%）
  全部: 连续 30 个交易日累计偏离值 ±200%
偏离值 ≈ 个股涨跌幅 - 对应指数涨跌幅（指数波动小，近似用个股涨幅）

## 卡异动是什么意思
主力故意把股价压在阈值下方，避免触发异动（触发后停牌核查、被监管关注，
实证"触发异动的标的，大概率面临短期回调，部分甚至 A 杀"）。
盘口特征：股价冲到安全价附近就挂大额卖单压住，但不砸穿下方买盘。

## 实测案例 九阳股份 002242
  11-24 收 35.05 → 11-27 收 42.03 = 3日累计 +19.9%
  主板阈值 20% → 差 0.1% 就触发
  所以 11-27 当天只涨 +0.6%，但换手 19.5%、成交 62.8 亿 —— 典型卡异动
"""
import json
import time

VERSION = 'abnormal-2026-11-30'

BOARD_MAIN = '主板'
BOARD_GEM = '双创'

# 阈值（百分比）
TH_3D = {BOARD_MAIN: 20.0, BOARD_GEM: 30.0}
TH_10D = 100.0
TH_30D = 200.0


def board_of(code):
    c = str(code)
    if c.startswith(('30', '68')):
        return BOARD_GEM
    return BOARD_MAIN


def compute_abnormal(code, closes):
    """closes: 最近 >= 32 根收盘价（升序，最后一根是当日）

    返回异动风险结构
    """
    if not closes or len(closes) < 4:
        return None
    cur = closes[-1]
    if cur <= 0:
        return None
    board = board_of(code)
    th3 = TH_3D[board]

    def cum(n):
        """近 n 日累计涨幅%"""
        if len(closes) <= n:
            return None
        b = closes[-n - 1]
        if not b or b <= 0:
            return None
        return (cur / b - 1) * 100

    c3 = cum(3)
    c10 = cum(10) if len(closes) > 10 else None
    c30 = cum(30) if len(closes) > 30 else None

    risks = []
    level = 'safe'          # safe | near | triggered
    headroom = None         # 距普通异动阈值还差多少个百分点

    # ① 3 日普通异动
    if c3 is not None:
        headroom = round(th3 - c3, 2)
        if c3 >= th3:
            risks.append('%d日累计 %+.1f%%，已触发普通异动（阈值 %.0f%%）' % (3, c3, th3))
            level = 'triggered'
        elif c3 >= th3 - 3:
            risks.append('%d日累计 %+.1f%%，距普通异动阈值 %.0f%% 仅差 %.1f 个点，主力大概率卡异动'
                         % (3, c3, th3, headroom))
            level = 'near'

    # ② 10 日严重异动
    if c10 is not None:
        if c10 >= TH_10D:
            risks.append('10日累计 %+.1f%%，已触发严重异常波动（±100%%），有停牌核查风险' % c10)
            level = 'triggered'
        elif c10 >= TH_10D - 15:
            risks.append('10日累计 %+.1f%%，接近严重异动阈值 100%%' % c10)
            if level == 'safe':
                level = 'near'

    # ③ 30 日严重异动
    if c30 is not None:
        if c30 >= TH_30D:
            risks.append('30日累计 %+.1f%%，已触发严重异常波动（±200%%），有停牌核查风险' % c30)
            level = 'triggered'
        elif c30 >= TH_30D - 30:
            risks.append('30日累计 %+.1f%%，接近严重异动阈值 200%%' % c30)
            if level == 'safe':
                level = 'near'

    return {
        'board': board,
        'threshold_3d': th3,
        'chg3': round(c3, 2) if c3 is not None else None,
        'chg10': round(c10, 2) if c10 is not None else None,
        'chg30': round(c30, 2) if c30 is not None else None,
        'headroom_3d': headroom,          # 距3日异动线还差几个点（正=还有空间）
        'level': level,                   # safe | near | triggered
        'risks': risks,
        'note': ('⚠ 卡异动：股价被压制在异动阈值下方，主力控盘特征。'
                 '此类票次日高开走强概率大，但一旦触发异动会回调/停牌'
                 if level == 'near' else ''),
    }


def patch_momentum_file(path):
    """把异动计算接入 momentum.compute_one"""
    s = open(path, encoding='utf-8').read()
    if 'compute_abnormal' in s:
        print('  已接入，跳过')
        return

    # 1) import
    s = s.replace(
        "import json\nimport time\nfrom datetime import datetime",
        "import json\nimport time\nfrom datetime import datetime\n\nfrom abnormal import compute_abnormal"
    )

    # 2) compute_one 里：把 closes 从 25 扩到 35，并算异动
    s = s.replace(
        """    closes = []
    for b in kl[-25:]:
        closes.append(_f(b.get('c')))
    if len(closes) < 25 or closes[-1] <= 0:
        return None""",
        """    closes = []
    for b in kl[-35:]:
        closes.append(_f(b.get('c')))
    if len(closes) < 25 or closes[-1] <= 0:
        return None

    # 异动风险（卡异动）
    ab = None
    try:
        ab = compute_abnormal(code, closes)
    except Exception:
        ab = None"""
    )

    # 3) 返回值加 abn 字段
    s = s.replace(
        "        'score': round(score, 2) if score > 0 else 0.0,\n    }",
        "        'score': round(score, 2) if score > 0 else 0.0,\n"
        "        'abn': ab,\n    }"
    )

    # 4) 趋势分：卡异动的票不加分（次日可能被压制），已触发的扣分
    s = s.replace(
        "    # 市值修正：超大盘趋势分打折（涨不动），微盘加分（弹性大）",
        "    # 异动修正：接近异动阈值 → 主力在压制，短期别追；已触发 → 停牌风险\n"
        "    if ab is not None:\n"
        "        if ab.get('level') == 'triggered':\n"
        "            score -= 12\n"
        "        elif ab.get('level') == 'near':\n"
        "            score -= 4\n\n"
        "    # 市值修正：超大盘趋势分打折（涨不动），微盘加分（弹性大）"
    )

    open(path, 'w', encoding='utf-8').write(s)
    print('  ✓ momentum.py 已接入异动计算')


if __name__ == '__main__':
    import sys
    if '--patch' in sys.argv:
        patch_momentum_file('/opt/stock-mobile/backend/momentum.py')
    else:
        # 自测：九阳
        sys.path.insert(0, '/opt/stock-mobile/backend')
        import predict_server as P
        kl = P.kline_get('0.002242')
        closes = [float(x.get('c') or 0) for x in kl][-35:]
        r = compute_abnormal('002242', closes)
        print(json.dumps(r, ensure_ascii=False, indent=2))
        print()
        print('  最近 8 日收盘:', [round(c, 2) for c in closes[-8:]])
