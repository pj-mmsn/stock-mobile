# -*- coding: utf-8 -*-
"""factor_test2.py —— 验证 Gate 0 情绪分档 + 涨停形态因子

## 上一轮已校准
concept_strength 评分公式（ratio*2 + n_zt*0.5）

## 本轮要验证
### A. Gate 0 情绪周期 —— 五阶段档位有区分度吗？
系统按涨停家数/炸板率/最高板分五档（冰点/启动/发酵/高潮/退潮），
给出仓位上限建议（0% / 30% / 50% / 70% / ...）。
这个分档是拍脑袋的。检验：各档位的次日收益是否真的有差异？

### B. 涨停形态因子 —— 从 K 线能重建的
  1. 一字板（open == 收盘 == 涨停价）—— 系统认为一字板买不到，只能排队
  2. 量比（当日成交量 / 前5日均量）—— 系统认为放量好
  3. 炸板次数 —— 无法从K线得到，跳过
  4. 封单/封板时间 —— 无历史数据，跳过（会加每日快照，将来可回测）
  5. 涨停前的涨幅位置（20日涨幅）

### C. 异动阈值 —— 触发异动的票次日真的更差吗？
从K线算 3日累计涨幅，分档：
  <10% / 10-20%(临近) / >=20%(已触发)
看次日收益。

## 口径
打板口径：今日收盘买入（≈封板价）→ 次日收盘卖出
"""
import sys
import time
from collections import defaultdict

sys.path.insert(0, '/opt/stock-mobile/backend')


def _stat(vals):
    if not vals:
        return None
    n = len(vals)
    wins = [v for v in vals if v > 0]
    s = sorted(vals)
    return {'n': n, 'avg': round(sum(vals) / n, 3), 'median': round(s[n // 2], 3),
            'win': round(len(wins) / n * 100, 1),
            'avg_win': round(sum(wins) / len(wins), 2) if wins else 0,
            'avg_loss': round(sum(v for v in vals if v <= 0) / max(n - len(wins), 1), 2)}


def main(start='2024-11-01'):
    t0 = time.time()
    import backtest as BT
    import importlib
    P = importlib.import_module('predict_server')

    print('① 重建市场（含每日涨幅、量比、涨停池）')
    daily, nxt = BT.build_market(start)
    dates = sorted(daily.keys())
    print('  %d 个交易日' % len(dates))

    # 需要更多每只股票的形态数据 → 重新扫一遍
    print('\n② 扫每只股票的形态特征（量比 / 一字板 / 20日位置 / 3日累计）')
    codes = BT.load_codes()
    feat = {}       # (code, date) -> {vr, yizi, pos20, cum3, vol, close}
    t1 = time.time()
    done = 0
    for code in codes:
        bars = BT.scan_one(code, start)
        done += 1
        if not bars:
            continue
        lim = BT.limit_pct(code) * 100
        for i, b in enumerate(bars):
            if not b['zt']:
                continue
            # 量比：当日量 / 前5日均量
            vr = None
            if i >= 5:
                vs = [bars[j].get('_v') for j in range(i - 5, i)]
                # scan_one 没存 volume，改用 close 推算不了 → 需要单独取
            # 20日位置
            pos20 = None
            if i >= 20:
                c20 = bars[i - 20]['close']
                if c20 > 0:
                    pos20 = (b['close'] / c20 - 1) * 100
            # 3日累计
            cum3 = None
            if i >= 3:
                c3 = bars[i - 3]['close']
                if c3 > 0:
                    cum3 = (b['close'] / c3 - 1) * 100
            # 一字板：开=收=高=低（近似用 open==close 且 open>=前收*(1+lim-0.3%)）
            yizi = False
            pc = b.get('pre') or 0
            if pc > 0 and b.get('open') and b.get('close'):
                lp = pc * (1 + lim / 100)
                if abs(b['open'] - b['close']) / max(b['close'], 1e-9) < 0.002 and b['close'] >= lp * 0.999:
                    yizi = True
            feat[(code, b['t'])] = {
                'yizi': yizi, 'pos20': pos20, 'cum3': cum3,
                'lc': b['lc'],
            }
        if done % 1200 == 0:
            print('   %d/%d  %.0fs' % (done, len(codes), time.time() - t1), flush=True)
    print('   完成 %.0fs，%d 个涨停观测' % (time.time() - t1, len(feat)))

    # ═════════ A. 情绪周期 ═════════
    print()
    print('=' * 90)
    print('  A. Gate 0 情绪周期 —— 各档位的次日收益（打板口径）')
    print('=' * 90)

    # 每日情绪指标
    day_sent = {}
    for d in dates:
        zts = daily[d]['zt']
        n_zt = len(zts)
        n_zb = daily[d]['zb']
        rate = n_zb / (n_zt + n_zb) * 100 if (n_zt + n_zb) else 0
        max_b = max((s['lc'] for s in zts), default=0)
        n_lian = sum(1 for s in zts if s['lc'] >= 2)
        # 系统档位（简化版，按涨停家数 + 炸板率 + 最高板）
        if n_zt < 30:
            stage = '冰点'
        elif n_zt < 70:
            stage = '启动'
        elif n_zt < 150:
            stage = '发酵'
        elif rate < 20:
            stage = '高潮'
        else:
            stage = '退潮'
        day_sent[d] = {'n_zt': n_zt, 'rate': rate, 'max_b': max_b,
                       'n_lian': n_lian, 'stage': stage}

    stage_vals = defaultdict(list)
    for d in dates:
        zts = daily[d]['zt']
        if len(zts) < 20:
            continue
        st = day_sent[d]['stage']
        for s in zts:
            nx = nxt.get((s['code'], d))
            if nx:
                stage_vals[st].append(nx['pct'])

    print('  %-10s %6s %8s %10s %10s %8s %9s' % (
        '情绪档位', '天数', '样本', '收益均值', '中位', '胜率', '均盈/均亏'))
    for st in ('冰点', '启动', '发酵', '高潮', '退潮'):
        vals = stage_vals.get(st) or []
        n_days = sum(1 for d in dates if day_sent[d]['stage'] == st)
        s2 = _stat(vals)
        if s2 and s2['n'] >= 50:
            print('  %-10s %6d %8d %+9.3f%% %+9.3f%% %7.1f%% %+.2f/%+.2f' % (
                st, n_days, s2['n'], s2['avg'], s2['median'], s2['win'],
                s2['avg_win'], s2['avg_loss']))
    allv = [v for vs in stage_vals.values() for v in vs]
    sa = _stat(allv)
    if sa:
        print('  %-10s %6s %8d %+9.3f%% %+9.3f%% %7.1f%%' % (
            '（全样本）', '', sa['n'], sa['avg'], sa['median'], sa['win']))

    # 情绪档位 × 连板 交叉
    print()
    print('  交叉：各档位下 1板 / 2板 / 3板+ 的收益')
    print('  %-10s %14s %14s %14s' % ('情绪', '1板', '2板', '3板+'))
    cross = defaultdict(lambda: defaultdict(list))
    for d in dates:
        if len(daily[d]['zt']) < 20:
            continue
        st = day_sent[d]['stage']
        for s in daily[d]['zt']:
            nx = nxt.get((s['code'], d))
            if not nx:
                continue
            k = '1板' if s['lc'] == 1 else ('2板' if s['lc'] == 2 else '3板+')
            cross[st][k].append(nx['pct'])
    for st in ('冰点', '启动', '发酵', '高潮', '退潮'):
        row = []
        for k in ('1板', '2板', '3板+'):
            s2 = _stat(cross[st].get(k))
            row.append('%+.3f%%(n=%d)' % (s2['avg'], s2['n']) if s2 else '—')
        if any(r != '—' for r in row):
            print('  %-10s %14s %14s %14s' % (st, row[0], row[1], row[2]))

    # ═════════ B. 形态因子 ═════════
    print()
    print('=' * 90)
    print('  B. 涨停形态因子')
    print('=' * 90)

    # B1 一字板 vs 非一字板
    yz = defaultdict(list)
    for d in dates:
        for s in daily[d]['zt']:
            nx = nxt.get((s['code'], d))
            f = feat.get((s['code'], d))
            if not nx or not f:
                continue
            yz['一字板' if f['yizi'] else '非一字板'].append(nx['pct'])
    print('  ── 一字板 ──')
    for k in ('一字板', '非一字板'):
        s2 = _stat(yz.get(k))
        if s2:
            print('    %-8s 样本%6d  均值%+7.3f%%  中位%+7.3f%%  胜率%5.1f%%' % (
                k, s2['n'], s2['avg'], s2['median'], s2['win']))

    # B2 20日位置（涨停前的位置）
    print()
    print('  ── 涨停时的 20 日位置（低=刚启动，高=高位）──')
    pos_buckets = [(-999, 0), (0, 10), (10, 30), (30, 60), (60, 999)]
    for lo, hi in pos_buckets:
        vals = []
        for d in dates:
            for s in daily[d]['zt']:
                nx = nxt.get((s['code'], d))
                f = feat.get((s['code'], d))
                if not nx or not f or f['pos20'] is None:
                    continue
                if lo <= f['pos20'] < hi:
                    vals.append(nx['pct'])
        s2 = _stat(vals)
        if s2 and s2['n'] >= 50:
            print('    20日涨幅 %5s 样本%6d  均值%+7.3f%%  胜率%5.1f%%' % (
                '%d~%d%%' % (lo if lo > -999 else -99, hi if hi < 900 else 999),
                s2['n'], s2['avg'], s2['win']))

    # ═════════ C. 异动阈值 ═════════
    print()
    print('=' * 90)
    print('  C. 异动阈值 —— 已触发异动的票次日真的更差吗？')
    print('=' * 90)
    abn_buckets = [('<10%', lambda c: c < 10), ('10~20%(临近)', lambda c: 10 <= c < 20),
                   ('>=20%(已触发)', lambda c: c >= 20)]
    print('  %-18s %8s %10s %10s %8s' % ('3日累计涨幅', '样本', '收益均值', '中位', '胜率'))
    for label, fn in abn_buckets:
        vals = []
        for d in dates:
            for s in daily[d]['zt']:
                nx = nxt.get((s['code'], d))
                f = feat.get((s['code'], d))
                if not nx or not f or f['cum3'] is None:
                    continue
                if fn(f['cum3']):
                    vals.append(nx['pct'])
        s2 = _stat(vals)
        if s2 and s2['n'] >= 50:
            print('  %-18s %8d %+9.3f%% %+9.3f%% %7.1f%%' % (
                label, s2['n'], s2['avg'], s2['median'], s2['win']))

    print('\n  耗时 %.1fs' % (time.time() - t0))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '2024-11-01')
