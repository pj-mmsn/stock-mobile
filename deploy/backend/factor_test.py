# -*- coding: utf-8 -*-
"""factor_test.py —— 概念强度各因子到底哪个有用？

## 问题
concept_strength 的评分公式是拍脑袋的：
    score = n_zt*1.0 + n_lian*2.0 + max_board*3.0 + ratio*0.5 + seal*0.2
没有任何证据支撑这些权重。

## 方法
对每个交易日、每个概念，计算 5 个因子：
    n_zt       当日涨停家数（绝对热度）
    ratio      涨停家数 / 成分股数（归一化热度）
    n_lian     连板家数
    max_board  最高连板
    seal_sum   涨停股封单合计（亿）
    avg_chg    概念整体涨幅

目标变量：该概念内**涨停股**在打板口径下的次日平均收益
         = mean(close_{D+1} / close_D - 1)

然后：
  1. 每个因子单独分档 → 看收益差异（单因子有效性）
  2. 计算因子与收益的秩相关系数（Spearman）
  3. 多因子组合：用最优权重组合验证

## 注意
概念成分用当前映射（有前视偏差），只看相对差异。
"""
import sys
import time
from collections import defaultdict, Counter

sys.path.insert(0, '/opt/stock-mobile/backend')


def _stat(vals):
    if not vals:
        return None
    n = len(vals)
    wins = [v for v in vals if v > 0]
    s = sorted(vals)
    return {'n': n, 'avg': round(sum(vals) / n, 3), 'median': round(s[n // 2], 3),
            'win': round(len(wins) / n * 100, 1)}


def spearman(xs, ys):
    """秩相关系数（手算，不依赖 scipy）"""
    n = len(xs)
    if n < 30:
        return None
    def rank(v):
        idx = sorted(range(n), key=lambda i: v[i])
        r = [0.0] * n
        i = 0
        while i < n:
            j = i
            while j + 1 < n and v[idx[j + 1]] == v[idx[i]]:
                j += 1
            avg = (i + j) / 2.0 + 1
            for k in range(i, j + 1):
                r[idx[k]] = avg
            i = j + 1
        return r
    rx, ry = rank(xs), rank(ys)
    mx = sum(rx) / n
    my = sum(ry) / n
    num = sum((rx[i] - mx) * (ry[i] - my) for i in range(n))
    dx = sum((rx[i] - mx) ** 2 for i in range(n)) ** 0.5
    dy = sum((ry[i] - my) ** 2 for i in range(n)) ** 0.5
    if dx == 0 or dy == 0:
        return None
    return round(num / (dx * dy), 3)


def main(start='2024-11-01'):
    t0 = time.time()
    import backtest as BT
    import concepts as C

    print('① 载入概念映射')
    cc, sc, meta = C.load_concepts(use_cache=False)
    s2c = {str(k): [c for c in v if isinstance(c, str)] for k, v in sc.items() if isinstance(v, list)}
    c_size = {}
    for name, v in (meta or {}).items():
        try:
            c_size[str(name)] = int(v.get('n_member') or 0)
        except Exception:
            pass
    for name, codes in (cc or {}).items():
        if str(name) not in c_size and isinstance(codes, list):
            c_size[str(name)] = len(codes)
    print('  %d 只 / %d 个概念' % (len(s2c), len(c_size)))

    print('\n② 重建涨停池')
    daily, nxt = BT.build_market(start)
    dates = sorted(daily.keys())
    print('  %d 个交易日' % len(dates))

    print('\n③ 逐日逐概念计算因子 + 目标收益')
    # rows: [{factors..., ret}]
    rows = []
    for d in dates:
        zts = daily[d]['zt']
        if len(zts) < 20:
            continue
        # 概念 → 涨停股列表
        by_concept = defaultdict(list)
        for s in zts:
            nx = nxt.get((s['code'], d))
            if not nx:
                continue
            ret = nx['pct']       # 打板口径：今日收盘买 → 次日收盘卖
            for c in s2c.get(s['code'], ()):
                by_concept[c].append((s, ret))

        for cname, lst in by_concept.items():
            n_member = c_size.get(cname) or 0
            if n_member < 20:      # 成分太小的概念噪声大
                continue
            n_zt = len(lst)
            if n_zt < 3:
                continue
            ratio = n_zt / n_member * 100
            n_lian = sum(1 for s, _ in lst if s['lc'] >= 2)
            max_board = max((s['lc'] for s, _ in lst), default=1)
            rets = [r for _, r in lst]
            avg_ret = sum(rets) / len(rets)
            rows.append({
                'date': d, 'concept': cname,
                'n_zt': n_zt, 'ratio': round(ratio, 2),
                'n_lian': n_lian, 'max_board': max_board,
                'ret': avg_ret, 'n': len(rets),
            })

    print('  样本: %d 个「概念×日」观测' % len(rows))
    if len(rows) < 100:
        print('  ✗ 样本太少')
        return

    FACTORS = [
        ('n_zt', '涨停家数(绝对)', [(1, 3), (3, 5), (5, 8), (8, 15), (15, 999)]),
        ('ratio', '涨停占比(归一化%)', [(0, 1), (1, 2), (2, 4), (4, 8), (8, 999)]),
        ('n_lian', '连板家数', [(0, 1), (1, 2), (2, 3), (3, 5), (5, 99)]),
        ('max_board', '最高连板', [(1, 1), (2, 2), (3, 3), (4, 5), (5, 99)]),
    ]

    print()
    print('=' * 88)
    print('  ① 单因子有效性 —— 按因子分档看「打板口径次日收益」')
    print('=' * 88)
    for key, label, buckets in FACTORS:
        print()
        print('  ── %s (%s) ──' % (label, key))
        print('     %-16s %7s %10s %10s %8s' % ('分档', '样本', '收益均值', '中位', '胜率'))
        for lo, hi in buckets:
            vals = [r['ret'] for r in rows if lo <= r[key] < hi]
            st = _stat(vals)
            if st and st['n'] >= 50:
                print('     %-16s %7d %+9.3f%% %+9.3f%% %7.1f%%' % (
                    '%s~%s' % (lo, hi if hi < 900 else '+'), st['n'], st['avg'], st['median'], st['win']))
        xs = [r[key] for r in rows]
        ys = [r['ret'] for r in rows]
        sp = spearman(xs, ys)
        print('     Spearman 秩相关: %s  %s' % (sp, '← 显著' if sp and abs(sp) > 0.05 else ''))

    print()
    print('=' * 88)
    print('  ② 多因子组合：哪种权重最有效？')
    print('=' * 88)
    import itertools
    # 归一化因子
    def norm(key):
        vs = [r[key] for r in rows]
        mx = max(vs) or 1
        return [v / mx for v in vs]
    N = {k: norm(k) for k in ('n_zt', 'ratio', 'n_lian', 'max_board')}

    combos = [
        ('当前公式 n_zt*1+n_lian*2+max*3+ratio*0.5', (1.0, 2.0, 3.0, 0.5)),
        ('只用 ratio', (0, 0, 0, 1)),
        ('只用 n_zt', (1, 0, 0, 0)),
        ('ratio*2 + n_lian*1 + max*2', (0, 0, 1.0, 2.0)),
        ('ratio*3 + n_zt*0.5 + n_lian*1 + max*1.5', (0.5, 1.0, 1.5, 3.0)),
        ('ratio*2 + n_zt*0.5', (0.5, 0, 0, 2.0)),
        ('ratio*1 + n_zt*1 (等权)', (1.0, 0, 0, 1.0)),
    ]
    # 权重顺序: (n_zt, n_lian, max_board, ratio)
    print('  %-42s %8s %10s %10s %8s' % ('权重方案', '观测数', 'Top1/5收益', 'Top1/10收益', '提升'))
    base_all = _stat([r['ret'] for r in rows])
    print('  %-42s %8d %+9.3f%% %+9.3f%% %7s' % (
        '（全部概念均值，基线）', base_all['n'], base_all['avg'], base_all['avg'], '—'))
    for label, (w_zt, w_lian, w_max, w_ratio) in combos:
        # 按日排序，取每日 top5 / top10 概念
        by_date = defaultdict(list)
        for i, r in enumerate(rows):
            sc = (w_zt * N['n_zt'][i] + w_lian * N['n_lian'][i]
                  + w_max * N['max_board'][i] + w_ratio * N['ratio'][i])
            by_date[r['date']].append((sc, r['ret']))
        top5, top10 = [], []
        for d, lst in by_date.items():
            lst.sort(key=lambda x: -x[0])
            top5.extend(x[1] for x in lst[:5])
            top10.extend(x[1] for x in lst[:10])
        s5, s10 = _stat(top5), _stat(top10)
        lift = (s5['avg'] - base_all['avg']) if s5 else 0
        print('  %-42s %8d %+9.3f%% %+9.3f%% %+6.3fpp' % (
            label, s5['n'] if s5 else 0,
            s5['avg'] if s5 else 0, s10['avg'] if s10 else 0, lift))

    print('\n  耗时 %.1fs' % (time.time() - t0))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '2024-11-01')
