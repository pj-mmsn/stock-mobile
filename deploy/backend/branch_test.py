# -*- coding: utf-8 -*-
"""branch_test.py —— 分支覆盖测试（签名已核对）

## 为什么写这个
2026-11-30 事故：playbook.py「分歧低吸」分支里一个 `%` 未转义，
只在 `lc>=3 且 换手<10%` 时执行。这个分支从未被测试过，
潜伏几天后遇到符合条件的票就崩了整个接口。

结论：**没被执行过的代码 = 没被验证过的代码**。

## 正确签名（已核对）
  tradeable_score(zt_item, quote)         zt_item: sealRatio/firstTime/breakCount
  gate0_sentiment(d)
  gate2_leaders(d, mainlines, min_board=2)
  gate3_entries(sent, leaders, max_out=5)
  build_sell_plan(zt_item, zb_item, quote, abn, intra, mom, sector_zt)
  compute_abnormal(code, closes, dates=None)
"""
import sys
import traceback

sys.path.insert(0, '/opt/stock-mobile/backend')

FAILS = []
PASS = [0]


def run(name, fn):
    try:
        fn()
        PASS[0] += 1
        print('  ✓ %s' % name)
        return True
    except Exception as e:
        FAILS.append((name, e, traceback.format_exc()))
        print('  ✗ %s  →  %s: %s' % (name, type(e).__name__, str(e)[:110]))
        return False


def mk_zt(**kw):
    """涨停池条目（ztpool 的 items 元素）"""
    base = {
        'code': '600000', 'name': '测试股', 'limitCount': 1,
        'seal': 1e8, 'sealRatio': 1.5,
        'firstTime': 93000, 'breakCount': 0,
        'turnover': 15.0, 'amount': 5e8, 'change_pct': 10.0,
        'industry': '测试行业',
    }
    base.update(kw)
    return base


def mk_quote(**kw):
    base = {'price': 10.0, 'turnover': 15.0, 'pre_close': 9.1,
            'open': 9.2, 'high': 10.0, 'low': 9.1, 'chg': 9.9, 'volume': 1e7}
    base.update(kw)
    return base


def mk_leader(**kw):
    base = {
        'code': '600000', 'name': '测试股', 'price': 10.0,
        'limit_count': 1, 'first_min': 60, 'seal_ratio': 1.5,
        'break_count': 0, 'turnover': 15.0, 'seal': 1e8,
        'industry': '测试行业', 'is_main': True, 'sector_zt': 20,
        'role': '打板龙头', 'strength': 10.0, 'score': 50.0,
        'change_pct': 10.0, 'amount': 5e8,
        'abn_level': 'safe', 'abn_event': 0, 'abn_limit': 4,
        'abn_stop_risk': False, 'abn_facts': [], 'abn_forward': [],
        'notes': [], 'concepts': [],
        'tradeable': 1.0, 'trade_note': '',
    }
    base.update(kw)
    return base


def mk_sent(**over):
    s = {'stage': '发酵期(主升)', 'score': 8, 'position_max': 0.5,
         'n_zt': 226, 'n_lian': 30, 'max_board': 5, 'break_rate': 13.1,
         'promotion': 30.0, 'premium': 1.5, 'ladder': {}, 'mode': '锁仓龙头',
         'prev_gap_note': '', 'prev_date': '20261127'}
    s.update(over)
    return s


def main():
    print('=' * 82)
    print('  分支覆盖测试 —— 强制走遍每个分支')
    print('=' * 82)

    import playbook as PB
    import abnormal as AB

    # ══════════ 1) tradeable_score ══════════
    print('\n【1】tradeable_score（Gate4 可买性）')
    cases = [
        ('一字板（换手0.4/开盘即封）', dict(turnover=0.4, firstTime=93000, sealRatio=3.0), dict(turnover=0.4)),
        ('标准强封', dict(turnover=15, firstTime=94000, sealRatio=3.5), dict(turnover=15)),
        ('弱封（封单0.2%）', dict(turnover=20, firstTime=100000, sealRatio=0.2), dict(turnover=20)),
        ('死亡换手65%', dict(turnover=65, firstTime=95000, sealRatio=1.0), dict(turnover=65)),
        ('尾盘偷袭（14:50）', dict(turnover=25, firstTime=145000, sealRatio=0.8), dict(turnover=25)),
        ('换手3%偏小', dict(turnover=3.2, firstTime=93500, sealRatio=2.0), dict(turnover=3.2)),
        ('换手35%偏大', dict(turnover=35, firstTime=100000, sealRatio=1.5), dict(turnover=35)),
        ('多次开板', dict(turnover=20, firstTime=100000, sealRatio=1.0, breakCount=3), dict(turnover=20)),
        ('无换手数据', dict(turnover=None, firstTime=94000, sealRatio=1.5), dict(turnover=None)),
        ('无封板时间', dict(turnover=10, firstTime=None, sealRatio=1.5), dict(turnover=10)),
        ('全 None', dict(turnover=None, firstTime=None, sealRatio=None), dict(turnover=None)),
    ]
    for nm, zt_kw, q_kw in cases:
        run('tradeable %s' % nm,
            lambda z=zt_kw, q=q_kw: PB.tradeable_score(mk_zt(**z), mk_quote(**q)))

    # ══════════ 2) gate3_entries ══════════
    print('\n【2】gate3_entries（买点规则）')
    sent = mk_sent()
    sent_start = mk_sent(stage='启动期(混沌)', score=2, position_max=0.3)
    cases = [
        ('二板定龙头（2板+早封+强封+换手15）',
         dict(limit_count=2, first_min=20, seal_ratio=1.5, turnover=15, break_count=0), sent),
        ('二板弱封（0.5%）',
         dict(limit_count=2, first_min=20, seal_ratio=0.5, turnover=15, break_count=0), sent),
        ('二板炸过1次',
         dict(limit_count=2, first_min=20, seal_ratio=1.5, turnover=15, break_count=1), sent),
        ('弱转强（昨日炸板2次）',
         dict(limit_count=2, first_min=40, seal_ratio=1.2, turnover=20, break_count=2), sent),
        ('分歧低吸（3板+缩量7%）',
         dict(limit_count=3, first_min=30, seal_ratio=1.2, turnover=7, break_count=0), sent),
        ('分歧低吸（5板+缩量3%）',
         dict(limit_count=5, first_min=15, seal_ratio=1.0, turnover=3, break_count=0), sent),
        ('分歧低吸（8板+缩量2%）',
         dict(limit_count=8, first_min=10, seal_ratio=1.0, turnover=2, break_count=0), sent),
        ('首板试错（启动期+强封）',
         dict(limit_count=1, first_min=25, seal_ratio=1.3, turnover=12, break_count=0), sent_start),
        ('首板但发酵期',
         dict(limit_count=1, first_min=25, seal_ratio=1.3, turnover=12, break_count=0), sent),
        ('死亡换手70%',
         dict(limit_count=2, first_min=20, seal_ratio=1.5, turnover=70, break_count=0), sent),
        ('严重异动 super 4/4',
         dict(limit_count=4, first_min=20, seal_ratio=1.5, turnover=10, break_count=0,
              abn_level='super', abn_event=4, abn_limit=4, abn_stop_risk=True), sent),
        ('临近异动+停牌风险',
         dict(limit_count=3, first_min=20, seal_ratio=1.5, turnover=10, break_count=0,
              abn_level='near', abn_event=3, abn_limit=4, abn_stop_risk=True), sent),
        ('已触发异动',
         dict(limit_count=3, first_min=20, seal_ratio=1.5, turnover=10, break_count=0,
              abn_level='triggered', abn_event=2, abn_limit=4), sent),
        ('杂毛（板块涨停2家）',
         dict(limit_count=1, first_min=60, seal_ratio=1.0, turnover=20, sector_zt=2), sent),
        ('换手None', dict(limit_count=2, first_min=20, seal_ratio=1.5, turnover=None), sent),
        ('封板时间None', dict(limit_count=2, first_min=None, seal_ratio=1.5, turnover=15), sent),
        ('封单None', dict(limit_count=2, first_min=20, seal_ratio=None, turnover=15), sent),
        ('板块涨停0家', dict(limit_count=2, first_min=20, seal_ratio=1.5, turnover=15, sector_zt=0), sent),
        ('涨停10板', dict(limit_count=10, first_min=5, seal_ratio=2.0, turnover=2, break_count=0), sent),
    ]
    for nm, kw, s in cases:
        run('gate3 %s' % nm, lambda L=mk_leader(**kw), s=s: PB.gate3_entries(s, [L]))

    # 多个 leader 混合（测试排序 + 截断）
    mixed = [
        mk_leader(code='600001', limit_count=2, first_min=20, seal_ratio=1.5, turnover=15),
        mk_leader(code='600002', limit_count=3, first_min=30, seal_ratio=1.2, turnover=7),
        mk_leader(code='600003', limit_count=1, first_min=25, seal_ratio=1.3, turnover=12),
        mk_leader(code='600004', limit_count=4, first_min=20, seal_ratio=1.5, turnover=70),
        mk_leader(code='600005', limit_count=2, first_min=20, seal_ratio=0.2, turnover=15),
    ]
    run('gate3 混合5只（含各种否决）', lambda: PB.gate3_entries(sent, mixed))
    run('gate3 空列表', lambda: PB.gate3_entries(sent, []))

    # ══════════ 3) 各情绪阶段 ══════════
    print('\n【3】gate3 在各情绪阶段下')
    for stage, kw in [
        ('冰点期', dict(n_zt=15, break_rate=45, max_board=2, score=-8, position_max=0.0)),
        ('启动期(混沌)', dict(n_zt=50, break_rate=30, max_board=3, score=2, position_max=0.3)),
        ('发酵期(主升)', dict(n_zt=226, break_rate=13, max_board=5, score=8, position_max=0.5)),
        ('高潮期(一致)', dict(n_zt=350, break_rate=8, max_board=7, score=12, position_max=0.4)),
        ('退潮期', dict(n_zt=180, break_rate=35, max_board=3, score=-3, position_max=0.2)),
    ]:
        s = mk_sent(stage=stage, **kw)
        L = mk_leader(limit_count=2, first_min=20, seal_ratio=1.5, turnover=15)
        L2 = mk_leader(code='600009', limit_count=3, first_min=30, seal_ratio=1.2, turnover=7)
        run('阶段[%s]' % stage, lambda s=s, L=L, L2=L2: PB.gate3_entries(s, [L, L2]))

    # ══════════ 4) build_sell_plan ══════════
    print('\n【4】build_sell_plan（8 条卖点规则）')
    abn_safe = {'level': 'safe', 'event_count': 0, 'event_limit': 4, 'stop_risk': False,
                'next': {'d3': {'need_chg': 5.0, 'state': 'far'}}, 'today': {'cum3': 10.0}}
    for nm, kw in [
        ('极度缩量2板', dict(lc=2, to=5)),
        ('高位爆量46%', dict(lc=1, to=46)),
        ('已炸板', dict(lc=2, to=20, zb=1)),
        ('5板缩量', dict(lc=5, to=8)),
        ('无涨停无换手', dict(lc=0, to=None)),
        ('20日+90%换手20', dict(lc=0, to=20, c20=90)),
        ('20日+55%换手18', dict(lc=0, to=18, c20=55)),
        ('全 None', dict(lc=None, to=None, c20=None)),
    ]:
        zt = {'limitCount': kw['lc']} if kw.get('lc') else None
        zb = {'breakCount': 1} if kw.get('zb') else None
        q = {'turnover': kw['to'], 'price': 10.0}
        mom = {'chg20': kw.get('c20')}
        run('卖点 %s' % nm,
            lambda z=zt, zb=zb, q=q, m=mom: PB.build_sell_plan(
                z, zb, q, abn_safe, {'behavior': '多方控盘', 'level': 'good'}, m, 20))

    for nm, intra, abn in [
        ('分时出货', {'behavior': '主力借高开出货', 'level': 'bad', 'date': '20261130'}, abn_safe),
        ('严重异动', {'behavior': '封板锁筹', 'level': 'good'},
         {'level': 'super', 'event_count': 4, 'event_limit': 4, 'stop_risk': True,
          'next': {'d3': {'need_chg': -2.0, 'state': 'likely'}}, 'today': {'cum3': 33}}),
        ('临近异动', {'behavior': '多方控盘', 'level': 'good'},
         {'level': 'near', 'event_count': 2, 'event_limit': 4, 'stop_risk': False,
          'next': {'d3': {'need_chg': 1.5, 'state': 'close'}}, 'today': {'cum3': 19}}),
        ('已触发异动', {'behavior': '多方控盘', 'level': 'good'},
         {'level': 'triggered', 'event_count': 3, 'event_limit': 4, 'stop_risk': False,
          'next': {'d3': {'need_chg': 0.5, 'state': 'close'}}, 'today': {'cum3': 20}}),
        ('异动数据残缺', {'behavior': None, 'level': None},
         {'level': 'near', 'event_count': None, 'event_limit': None,
          'stop_risk': None, 'next': {}, 'today': {}}),
    ]:
        run('卖点 %s' % nm,
            lambda it=intra, ab=abn: PB.build_sell_plan(
                {'limitCount': 2}, None, {'turnover': 20, 'price': 10}, ab, it,
                {'chg20': 40}, 20))

    # ══════════ 5) compute_abnormal ══════════
    print('\n【5】compute_abnormal（各等级）')
    for nm, closes in [
        ('横盘', [10.0] * 35),
        ('3日+19.9%（临界）', [10.0] * 31 + [10.5, 11.0, 11.99]),
        ('3日+25%（已触发）', [10.0] * 31 + [10.8, 11.6, 12.5]),
        ('10日+110%（严重）', [10.0] * 25 + [10.5, 11, 11.5, 12, 13, 14, 15, 16, 18, 21.0]),
        ('30日+250%（严重）',
         [10.0] * 5 + [10.2, 10.5, 10.8, 11, 11.5, 12, 12.5, 13, 13.5, 14,
                       14.5, 15, 15.5, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27,
                       28, 30, 32, 34, 36]),
        ('序列太短', [10.0, 10.5]),
        ('全0', [0.0] * 35),
        ('含负价', [10.0] * 34 + [-1.0]),
        ('空列表', []),
        ('None', None),
    ]:
        run('abnormal %s' % nm, lambda c=closes: AB.compute_abnormal('600519', c))

    # 创业板（20cm 阈值）
    for nm, closes in [
        ('创业板 3日+29.5%', [10.0] * 31 + [11.0, 12.0, 12.95]),
        ('创业板 3日+32%', [10.0] * 31 + [11.2, 12.4, 13.2]),
    ]:
        run('abnormal %s' % nm, lambda c=closes: AB.compute_abnormal('300750', c))

    # ══════════ 6) 报告 ══════════
    print()
    print('=' * 82)
    if FAILS:
        print('  ❌ 发现 %d 个潜伏 bug:' % len(FAILS))
        for nm, e, tb in FAILS:
            print()
            print('  ── %s ──' % nm)
            print('     %s: %s' % (type(e).__name__, e))
            lines = [l.strip() for l in tb.splitlines()
                     if ('playbook.py' in l or 'abnormal.py' in l) or l.strip().startswith('Type')]
            for l in lines[-3:]:
                print('     ' + l)
        print()
        print('  通过 %d / 失败 %d' % (PASS[0], len(FAILS)))
        return 1
    print('  ✅ 所有分支通过（%d 项）' % PASS[0])
    return 0


if __name__ == '__main__':
    sys.exit(main())
