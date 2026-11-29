# -*- coding: utf-8 -*-
"""concept_backtest2.py —— 打板口径下，概念热度有没有用？

## 第一个回测的结论
次日「开盘买 → 收盘卖」口径下，概念热度是负贡献（-0.17pp），越热越差。

## 但这不是打板的口径
打板的真实玩法是：**今日封板时买入（≈今日收盘价）→ 次日卖出**。
这个口径下，概念热度是否提升收益？这才是决定 Gate 1 去留的关键。

## 本测试
对每个涨停股：
  收益 = close_{D+1} / close_D - 1   （今日收盘买，次日收盘卖）
按概念热度分组比较。

同时分两个子口径：
  a) 全部涨停股
  b) 只 2 板（二板定龙头）
  c) 只 3 板+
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
    return {
        'n': n,
        'avg': round(sum(vals) / n, 3),
        'median': round(s[n // 2], 3),
        'win': round(len(wins) / n * 100, 1),
        'avg_win': round(sum(wins) / len(wins), 3) if wins else 0,
        'avg_loss': round(sum(v for v in vals if v <= 0) / max(n - len(wins), 1), 3),
    }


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
    print('  %d 只股票 / %d 个概念' % (len(s2c), len(c_size)))

    print('\n② 重建涨停池')
    daily, nxt = BT.build_market(start)
    dates = sorted(daily.keys())
    print('  %d 个交易日' % len(dates))

    print('\n③ 打板口径：今日收盘买（≈封板价）→ 次日收盘卖')

    # 分组容器
    G = {
        'all': defaultdict(list),      # 全部涨停股
        'b2': defaultdict(list),      # 2板
        'b3p': defaultdict(list),     # 3板+
    }
    for d in dates:
        zts = daily[d]['zt']
        if len(zts) < 20:
            continue
        cnt = Counter()
        for s in zts:
            for c in s2c.get(s['code'], ()):
                cnt[c] += 1
        top = [c for c, n in cnt.most_common(40) if n >= 3][:10]
        topp = set(top)

        for s in zts:
            nx = nxt.get((s['code'], d))
            if not nx:
                continue
            # 今日收盘买 → 次日收盘卖
            ret = nx['pct']
            code = s['code']
            cs = s2c.get(code, ())
            hot_cs = [c for c in cs if c in topp]
            heat = max((cnt[c] for c in hot_cs), default=0)
            # 热度占比（归一化）
            ratio = 0.0
            if hot_cs:
                cb = max(hot_cs, key=lambda c: cnt[c] / max(c_size.get(c, 1), 1))
                ratio = cnt[cb] / max(c_size.get(cb, 1), 1) * 100

            def put(kind):
                if heat >= 20:
                    G[kind]['hot20+'].append(ret)
                elif heat >= 10:
                    G[kind]['hot10-20'].append(ret)
                elif heat >= 3:
                    G[kind]['hot3-10'].append(ret)
                else:
                    G[kind]['cold'].append(ret)
                if ratio >= 10:
                    G[kind]['ratio10%+'].append(ret)
                elif ratio >= 5:
                    G[kind]['ratio5-10%'].append(ret)
                elif ratio > 0:
                    G[kind]['ratio<5%'].append(ret)
                else:
                    G[kind]['ratio0'].append(ret)

            put('all')
            if s['lc'] == 2:
                put('b2')
            elif s['lc'] >= 3:
                put('b3p')

    def show(title, kind):
        print()
        print('=' * 86)
        print('  ' + title)
        print('=' * 86)
        print('  %-14s %8s %10s %10s %8s %9s %9s' % ('分组', '样本', '均值', '中位', '胜率', '均盈', '均亏'))
        order = ['cold', 'hot3-10', 'hot10-20', 'hot20+', 'ratio<5%', 'ratio5-10%', 'ratio10%+']
        for k in order:
            st = _stat(G[kind].get(k))
            if st and st['n'] >= 30:
                print('  %-14s %8d %+9.3f%% %+9.3f%% %7.1f%% %+8.2f%% %+8.2f%%' % (
                    k, st['n'], st['avg'], st['median'], st['win'], st['avg_win'], st['avg_loss']))
        # 对比
        cold = _stat(G[kind].get('cold'))
        h20 = _stat(G[kind].get('hot20+'))
        r10 = _stat(G[kind].get('ratio10%+'))
        print()
        if cold and h20:
            print('  冷门 vs hot20plus 差异: %+.3f pp' % (h20['avg'] - cold['avg']))
        if cold and r10:
            print('  冷门 vs ratio10percent 差异: %+.3f pp' % (r10['avg'] - cold['avg']))
        base = _stat([v for vals in G[kind].values() for v in vals])
        if base:
            print('  该组整体基线: %+.3f%%  (n=%d)' % (base['avg'], base['n']))

    show('全部涨停股', 'all')
    show('只 2 板（二板定龙头）', 'b2')
    show('只 3 板+', 'b3p')

    print('\n  耗时 %.1fs' % (time.time() - t0))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '2024-11-01')
