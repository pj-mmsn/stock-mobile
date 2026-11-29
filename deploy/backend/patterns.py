# -*- coding: utf-8 -*-
"""patterns.py —— 盘口/价格形态识别

## 对子顶（对子数 / 豹子号）

A 股情绪股炒作的民间忌讳：股价高点出现**重复、对称数字**，如
  44.44 / 33.00 / 88.88 / 123.55 / 55.55
市场说法：多数牛股创新高出现对子数后，当天或次日见顶。

## 但必须说清楚：这没有统计依据

第一财经 2026-07 采访的专业交易人士明确指出：
  「'对子顶'仅指阶段高点价格出现重复、对称数字，该形态本身不具备
    改变资金供需、公司基本面的能力」
  「对子数只是同步出现的表象，不是下跌的诱因」
  「对子数遍地都是」「没有依据，别被骗」
  「高价科技股单价基数高，小数点后两位微小波动对持仓盈亏影响有限，
    资金更愿意选择整齐价位委托，长期累积就会让阶段高点频繁出现对子数字」

真正的原因是：短期涨幅巨大 → 获利盘太多 → 回调。

## 所以本模块的定位
**不是选股信号，是情绪面参考。**
只做两件事：
  1. 客观标记「今天最高价是对子数」这个事实
  2. 明确标注"无统计依据，仅情绪参考"

不参与任何评分，不影响买卖建议。
"""
import json

VERSION = 'patterns-2026-11-30'


def duizi_level(price):
    """检测对子数等级

    返回 (level, desc)
      level 2 = 强对子（整数两位相同 + 小数两位相同，如 44.44 / 33.00 / 88.88）
      level 1 = 尾数对子（小数两位相同，如 123.55 / 45.00）
      level 0 = 无
    """
    try:
        p = float(price)
    except Exception:
        return 0, ''
    if p <= 0:
        return 0, ''
    s = '%.2f' % p
    try:
        ip, dp = s.split('.')
    except Exception:
        return 0, ''

    # 豹子号：末三位数字相同（44.44 的 444、5.55 的 555）
    digits = s.replace('.', '')
    if len(digits) >= 3 and len(set(digits[-3:])) == 1:
        return 2, '豹子号 %s' % s

    # 强对子：整数末两位相同 且 小数两位相同
    if len(ip) >= 2 and ip[-2] == ip[-1] and len(dp) == 2 and dp[0] == dp[1]:
        return 2, '对子顶 %s' % s

    # 尾数对子
    if len(dp) == 2 and dp[0] == dp[1]:
        return 1, '尾数对子 %s' % s

    return 0, ''


def scan_duizi(kline, days=10):
    """扫描最近 N 日的最高价，找出对子数

    kline: [{t,o,h,l,c,v}, ...] 升序
    返回 {hits: [...], recent: 最近一次, note}
    """
    if not kline:
        return {'hits': [], 'recent': None, 'has': False}
    bars = kline[-days:] if len(kline) > days else kline
    hits = []
    for b in bars:
        h = b.get('h')
        lv, desc = duizi_level(h)
        if lv >= 1:
            hits.append({
                't': b.get('t'),
                'price': round(float(h), 2),
                'level': lv,
                'desc': desc,
            })
    # 最近的强对子优先
    recent = None
    for x in reversed(hits):
        if x['level'] >= 2:
            recent = x
            break
    if recent is None and hits:
        recent = hits[-1]
    return {
        'hits': hits,
        'recent': recent,
        'has': bool(hits),
        'note': ('市场有「对子顶」说法（高点出现对子数是见顶信号），'
                 '但专业交易人士指出该形态本身不具备改变供需的能力，'
                 '对子数只是「短期涨幅过大」的同步表象，无统计依据。'
                 '此处仅作情绪面参考，不构成买卖依据。') if hits else '',
    }


def check_today_high(kline):
    """检查当日最高价是否对子数（最常用的场景）"""
    if not kline:
        return None
    h = kline[-1].get('h')
    lv, desc = duizi_level(h)
    if lv <= 0:
        return None
    return {
        'price': round(float(h), 2),
        'level': lv,
        'desc': desc,
        'note': '无统计依据，仅情绪参考',
    }


if __name__ == '__main__':
    import sys
    sys.path.insert(0, '/opt/stock-mobile/backend')
    import predict_server as P
    print('对子数检测自测:')
    for p in (44.44, 33.00, 88.88, 123.55, 45.00, 21.11, 42.15, 22.51, 5.55, 188.88):
        lv, desc = duizi_level(p)
        print('  %8.2f → level=%d  %s' % (p, lv, desc or '（无）'))
    print()
    for code, secid, nm in (('002242', '0.002242', '九阳'), ('000530', '0.000530', '冰山冷热'),
                            ('603960', '1.603960', '克来机电')):
        kl = P.kline_get(secid)
        if not kl:
            continue
        r = scan_duizi(kl, 10)
        print('  %-9s 近10日对子数命中 %d 次' % (nm, len(r['hits'])))
        for x in r['hits']:
            print('      %s  %8.2f  %s' % (x['t'], x['price'], x['desc']))
