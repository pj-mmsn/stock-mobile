# -*- coding: utf-8 -*-
"""concept_backtest.py —— 概念热度到底有没有用？

## 为什么必须验证
整套系统的 Gate 1 是「主线概念」：只有属于热门概念的票才进入后续漏斗。
如果概念热度对次日收益没有预测力，Gate 1 就是白设的，甚至会漏掉好票。

## 方法
1. 用当前概念映射（东财板块成分）作为「股票 → 概念」的静态关系
   ⚠️ 有前视偏差：现在的概念成分不一定等于当时。但概念成分相对稳定，
      且这是唯一可得的映射。结论只能看相对差异，不能看绝对收益。
2. 从 K 线重建每日涨停池（精确率/召回率约 81%）
3. 每个交易日 D：
   - 概念热度 = 该概念在 D 日的涨停家数
   - 概念热度占比 = 涨停家数 / 该概念成分股数（归一化，避免大概念占优）
4. 检验：D+1 日——
   a) 热门概念内的涨停股 vs 冷门概念内的涨停股，次日收益差异
   b) 按概念热度分档看收益
   ⚠️ 关键：控制「涨停」这个变量 —— 只比较「都是涨停股」的情况下，
      概念热度是否带来额外收益

## 期望
如果概念热度有用：热门概念涨停股次日收益 > 冷门概念涨停股
如果没用：两者差异在误差范围内
"""
import sys
import json
import time
from collections import defaultdict, Counter

sys.path.insert(0, '/opt/stock-mobile/backend')


def load_maps():
    """直接复用 concepts.load_concepts()

    返回:
      s2c : {code: [concept names]}   股票 → 概念
      c_size : {concept: 成分股数}
    """
    import concepts as C
    cc, sc, meta = C.load_concepts(use_cache=False)
    s2c = {}
    for code, cs in sc.items():
        if isinstance(cs, list):
            s2c[str(code)] = [c for c in cs if isinstance(c, str)]
    c_size = {}
    for name, v in (meta or {}).items():
        try:
            c_size[str(name)] = int(v.get('n_member') or 0)
        except Exception:
            pass
    # meta 缺失时用 cc 反推
    for name, codes in (cc or {}).items():
        if str(name) not in c_size and isinstance(codes, list):
            c_size[str(name)] = len(codes)
    return s2c, c_size

def _stat(vals):
    if not vals:
        return None
    n = len(vals)
    wins = [v for v in vals if v > 0]
    return {
        'n': n,
        'avg': round(sum(vals) / n, 3),
        'median': round(sorted(vals)[n // 2], 3),
        'win': round(len(wins) / n * 100, 1),
    }


def main(start='2024-11-01'):
    t0 = time.time()
    import backtest as BT

    print('① 载入概念映射...')
    s2c, c_size = load_maps()
    if not s2c:
        print('  ✗ 读不到概念映射')
        return
    print('  %d 只股票有概念归属' % len(s2c))
    print('  %d 个概念' % len(c_size))
    print('  成分股最多的 5 个:', sorted(c_size.items(), key=lambda x: -x[1])[:5])
    print('  成分股最少的 5 个:', sorted(c_size.items(), key=lambda x: x[1])[:5])

    print('\n② 重建涨停池（%s 起）...' % start)
    daily, nxt = BT.build_market(start)
    dates = sorted(daily.keys())
    print('  %d 个交易日 (%s ~ %s)' % (len(dates), dates[0], dates[-1]))

    print('\n③ 计算每日概念热度并检验...')
    # 收集：热门概念涨停股 / 冷门概念涨停股 的次日收益
    hot_vals = []
    cold_vals = []
    all_vals = []
    # 按概念热度分档
    tier_vals = defaultdict(list)
    # 按概念热度占比分档
    ratio_vals = defaultdict(list)
    days_used = 0

    for d in dates:
        zts = daily[d]['zt']
        if len(zts) < 20:
            continue
        # 概念热度 = 该概念当日涨停家数
        cnt = Counter()
        for s in zts:
            for c in s2c.get(s['code'], ()):
                cnt[c] += 1
        if not cnt:
            continue
        days_used += 1
        # 取前 10 热门概念（且至少 3 家涨停）
        top = [c for c, n in cnt.most_common(30) if n >= 3][:10]
        topp = set(top)

        for s in zts:
            nx = nxt.get((s['code'], d))
            if not nx or not nx.get('open') or not nx.get('close'):
                continue
            ret = (nx['close'] / nx['open'] - 1) * 100
            cs = s2c.get(s['code'], ())
            all_vals.append(ret)
            # 属于热门概念？
            my_hot = [c for c in cs if c in topp]
            if my_hot:
                hot_vals.append(ret)
                # 热度分档
                h = max(cnt[c] for c in my_hot)
                t = 'hot20+' if h >= 20 else ('hot10-20' if h >= 10 else 'hot3-10')
                tier_vals[t].append(ret)
                # 热度占比（涨停家数 / 成分股数）
                cbest = max(my_hot, key=lambda c: cnt[c] / max(c_size[c], 1))
                ratio = cnt[cbest] / max(c_size[cbest], 1) * 100
                rt = 'ratio10%+' if ratio >= 10 else ('ratio5-10%' if ratio >= 5 else 'ratio<5%')
                ratio_vals[rt].append(ret)
            else:
                cold_vals.append(ret)

    print('  可用交易日: %d' % days_used)
    print()
    print('=' * 84)
    print('  ① 核心问题：同为涨停股，属于热门概念 vs 不属于，次日收益有差异吗？')
    print('=' * 84)
    h = _stat(hot_vals)
    c = _stat(cold_vals)
    a = _stat(all_vals)
    print('  %-22s %8s %10s %10s %8s' % ('分组', '样本', '均值', '中位', '胜率'))
    for name, st in (('热门概念内涨停股', h), ('非热门概念涨停股', c), ('全部涨停股', a)):
        if st:
            print('  %-22s %8d %+9.2f%% %+9.2f%% %7.1f%%' % (
                name, st['n'], st['avg'], st['median'], st['win']))
    if h and c:
        diff = h['avg'] - c['avg']
        print()
        print('  → 差异: %+.3f 个百分点' % diff)
        if diff > 0.3:
            print('    ✅ 概念热度有正贡献')
        elif diff < -0.3:
            print('    ❌ 概念热度是负贡献（热门概念反而更差）')
        else:
            print('    ⚠️ 差异太小，概念热度基本没有预测力')

    print()
    print('=' * 84)
    print('  ② 概念热度绝对值分档（涨停家数越多 = 越热）')
    print('=' * 84)
    print('  %-16s %8s %10s %10s %8s' % ('概念热度', '样本', '均值', '中位', '胜率'))
    for t in ('hot3-10', 'hot10-20', 'hot20+'):
        st = _stat(tier_vals.get(t))
        if st:
            print('  %-16s %8d %+9.2f%% %+9.2f%% %7.1f%%' % (t, st['n'], st['avg'], st['median'], st['win']))

    print()
    print('=' * 84)
    print('  ③ 概念热度占比分档（涨停家数/成分股数，归一化避免大概念占优）')
    print('=' * 84)
    print('  %-16s %8s %10s %10s %8s' % ('热度占比', '样本', '均值', '中位', '胜率'))
    for t in ('ratio<5%', 'ratio5-10%', 'ratio10%+'):
        st = _stat(ratio_vals.get(t))
        if st:
            print('  %-16s %8d %+9.2f%% %+9.2f%% %7.1f%%' % (t, st['n'], st['avg'], st['median'], st['win']))

    print('\n  耗时 %.1fs' % (time.time() - t0))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '2024-11-01')
