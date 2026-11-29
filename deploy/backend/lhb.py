# -*- coding: utf-8 -*-
"""lhb.py —— 龙虎榜席位识别

## 龙虎榜有什么用（先回答这个问题）

龙虎榜是交易所对「异动股票」强制披露的**买卖前 5 名营业部**。
它唯一的、不可替代的价值是：**告诉你今天买这只票的是谁。**

股价只反映"结果"，龙虎榜反映"原因"：
  - 外资/机构买 → 有基本面锚，次日相对抗跌，可能不是一日游
  - 游资买     → 短线接力资金，次日看情绪，可能连板也可能核按钮
  - 拉萨天团买 → 散户+量化大本营，筹码极度分散，次日大概率冲高回落
  - 深股通买   → 北向资金认可，中期偏正面

对打法的意义：
  1. **确认龙头成色** —— 6 板龙头如果全是拉萨天团在买，是散户抬轿子，随时崩；
     如果是知名游资接力，说明一线资金认可，还有空间
  2. **判断一日游** —— 昨日上榜全是一日游席位，今日大概率走弱
  3. **找接力机会** —— 游资昨天买了还没走，今天可能继续

## 局限（必须说清楚）
  - **T+1 数据**：收盘后才公布，对"今天买什么"没用，只对"明天怎么处理"有用
  - 只有异动股才有，普通股没有
  - 席位名称会变（营业部改名、游资换马甲）

## 数据源
东财 datacenter RPT_BILLBOARD_DAILYDETAILSBUY / ...SELL
过滤语法：`(TRADE_DATE='2026-11-27')(SECURITY_CODE="600520")`  ← 注意日期用单引号、代码用双引号
"""
import json
import time
from collections import defaultdict

VERSION = 'lhb-2026-11-30'

# ── 席位性质分类（按营业部名称关键词）──
# 顺序敏感：先匹配到的优先
SEAT_RULES = [
    ('北向资金', ['股通专用']),
    ('量化/散户', ['拉萨', '浙江互联网分公司', '互联网分公司', '东方财富证券股份有限公司']),
    ('外资', ['高盛', '摩根大通', '摩根士丹利', '瑞银', 'UBS', '花旗', '汇丰', '渣打',
              '德意志', '野村', '麦格理', '巴黎证券', '瑞士信贷']),
    ('机构自营', ['总部', '证券投资部', '自营', '机构专用', '资产管理']),
    ('游资', [
        # 一线游资著名席位（公开资料整理，会过时）
        '华鑫证券有限责任公司上海分公司', '华鑫证券上海分公司',
        '华鑫证券有限责任公司上海陆家嘴', '华宝证券股份有限公司上海东大名路',
        '财通证券股份有限公司杭州上塘路', '中国银河证券股份有限公司绍兴路',
        '中国银河证券股份有限公司绍兴', '国盛证券有限责任公司宁波桑田路',
        '国泰君安证券股份有限公司上海江苏路', '国泰海通证券股份有限公司上海江苏路',
        '中信证券股份有限公司上海溧阳路', '华泰证券股份有限公司深圳益田路荣超商务中心',
        '招商证券股份有限公司深圳益田路', '国泰君安证券股份有限公司上海新闸路',
        '国泰海通证券股份有限公司上海新闸路', '中信证券股份有限公司上海分公司',
        '中国中金财富证券有限公司北京建国门外大街', '上海证券有限责任公司深圳民田路',
        '中国银河证券股份有限公司北京中关村大街', '华泰证券股份有限公司厦门厦禾路',
        '东方证券股份有限公司上海浦东新区银城中路',
    ]),
]


def classify_seat(name):
    """营业部名称 → 性质"""
    n = str(name or '')
    for kind, kws in SEAT_RULES:
        for kw in kws:
            if kw in n:
                return kind
    return '一般营业部'


def is_aggregate(name):
    """交易所对「严重异常波动」只披露分类投资者汇总，不是真营业部"""
    n = str(name or '')
    if '营业部' in n or '证券' in n:
        return False
    return any(k in n for k in ('自然人', '投资者', '中小', '其他'))


# ══════════════════════════════════════════════════════════════
# 拉取
# ══════════════════════════════════════════════════════════════
_UP = ('https://datacenter-web.eastmoney.com/api/data/v1/get?'
       'reportName=RPT_BILLBOARD_DAILYDETAILSBUY&columns=ALL'
       '&filter=(TRADE_DATE%%3D%%27%s%%27)&pageNumber=1&pageSize=500'
       '&sortColumns=BUY&sortTypes=-1&source=WEB&client=WEB')
_DOWN = ('https://datacenter-web.eastmoney.com/api/data/v1/get?'
         'reportName=RPT_BILLBOARD_DAILYDETAILSSELL&columns=ALL'
         '&filter=(TRADE_DATE%%3D%%27%s%%27)&pageNumber=1&pageSize=500'
         '&sortColumns=SELL&sortTypes=-1&source=WEB&client=WEB')


def _fetch(url):
    import importlib
    P = importlib.import_module('predict_server')
    try:
        d = P.fetch(url, retries=3, timeout=40)
    except Exception:
        return []
    return ((d or {}).get('result') or {}).get('data') or []


def fetch_lhb(date):
    """拉某日龙虎榜买卖席位 → {code: {'name':..., 'buy':[...], 'sell':[...], 'change_pct':...}}"""
    out = {}
    for side, url in (('buy', _UP % date), ('sell', _DOWN % date)):
        rows = _fetch(url)
        for x in rows:
            code = str(x.get('SECURITY_CODE') or '')
            if not code:
                continue
            item = out.setdefault(code, {
                'code': code,
                'name': x.get('SECURITY_NAME_ABBR') or '',
                'change_pct': x.get('CHANGE_RATE'),
                'buy': [], 'sell': [],
            })
            seat = str(x.get('OPERATEDEPT_NAME') or '')
            rec = {
                'seat': seat,
                'buy': round(float(x.get('BUY') or 0), 0),
                'sell': round(float(x.get('SELL') or 0), 0),
                'net': round(float(x.get('NET') or 0), 0),
                'type': classify_seat(seat),
                'aggregate': is_aggregate(seat),
            }
            item[side].append(rec)
        time.sleep(0.4)
    return out


# ══════════════════════════════════════════════════════════════
# 汇总
# ══════════════════════════════════════════════════════════════
def summarize(item):
    """单只股票：各性质资金净买 + 真营业部明细"""
    # ⚠️ 同一席位会同时出现在买入榜和卖出榜（如「深股通专用」），
    #    必须按席位名合并，否则净额被重复计算两次。
    merged = {}
    for side in ('buy', 'sell'):
        for r in item.get(side) or []:
            if r.get('aggregate'):
                continue
            key = r['seat']
            m = merged.get(key)
            if m is None:
                merged[key] = {
                    'seat': key, 'type': r['type'],
                    'buy': r['buy'], 'sell': r['sell'], 'net': r['net'],
                }
            else:
                # 买榜给 BUY，卖榜给 SELL；NET 只在有值时累加一次
                m['buy'] = max(m['buy'], r['buy'])
                m['sell'] = max(m['sell'], r['sell'])
                if abs(r['net']) > abs(m['net']):
                    m['net'] = r['net']

    by_type = defaultdict(float)
    cnt_type = defaultdict(int)
    seats = list(merged.values())
    for r in seats:
        by_type[r['type']] += r['net']
        cnt_type[r['type']] += 1
    seats.sort(key=lambda s: -abs(s['net']))
    total = sum(v for v in by_type.values())
    return {
        'types': {k: round(v, 0) for k, v in by_type.items()},
        'n_seats': len(seats),
        'net_total': round(total, 0),
        'seats': seats[:10],
        'has_real_seat': bool(seats),
    }


def refresh_lhb(date=None):
    """拉取并落库 → Redis sm:lhb_seats (hash: code → JSON)"""
    import importlib
    from datetime import datetime
    P = importlib.import_module('predict_server')
    if date is None:
        date = datetime.now().strftime('%Y-%m-%d')

    raw = fetch_lhb(date)
    if not raw:
        return {'ok': False, 'error': '无数据', 'date': date}

    store = {}
    stat = defaultdict(int)
    for code, item in raw.items():
        s = summarize(item)
        s['name'] = item.get('name') or ''
        s['change_pct'] = item.get('change_pct')
        store[code] = s
        if s['has_real_seat']:
            stat['有真席位'] += 1
        for t in s['types']:
            stat[t] += 1

    if P._REDIS is not None:
        pipe = P._REDIS.pipeline()
        pipe.delete('sm:lhb_seats', 'sm:lhb_date')
        if store:
            pipe.hset('sm:lhb_seats', mapping={
                k: json.dumps(v, ensure_ascii=False) for k, v in store.items()})
        pipe.set('sm:lhb_date', date, ex=86400 * 5)
        pipe.execute()

    return {'ok': True, 'date': date, 'stocks': len(store), 'stat': dict(stat)}


def get_stock_lhb(code):
    """读某只股票的龙虎榜（无则 None）"""
    import importlib
    P = importlib.import_module('predict_server')
    try:
        raw = P._REDIS.hget('sm:lhb_seats', str(code))
        if not raw:
            return None
        d = json.loads(raw if isinstance(raw, str) else raw.decode())
        try:
            d['date'] = (P._REDIS.get('sm:lhb_date') or b'').decode() or None
        except Exception:
            d['date'] = None
        return d
    except Exception:
        return None


def load_all():
    """全部龙虎榜 → {code: summary}"""
    import importlib
    P = importlib.import_module('predict_server')
    out = {}
    try:
        raw = P._REDIS.hgetall('sm:lhb_seats') or {}
        for k, v in raw.items():
            kk = k.decode() if isinstance(k, bytes) else k
            vv = v.decode() if isinstance(v, bytes) else v
            out[kk] = json.loads(vv)
    except Exception:
        pass
    return out


if __name__ == '__main__':
    import sys
    if '--refresh' in sys.argv:
        d = sys.argv[sys.argv.index('--refresh') + 1] if len(sys.argv) > sys.argv.index('--refresh') + 1 else None
        print(json.dumps(refresh_lhb(d), ensure_ascii=False, indent=1))
    else:
        all_lhb = load_all()
        print('龙虎榜股票数:', len(all_lhb))
        for code, s in list(all_lhb.items())[:5]:
            print('  %s %-10s 净%+.0f万  类型: %s' % (
                code, s.get('name') or '', (s.get('net_total') or 0) / 1e4, s.get('types')))


# ══════════════════════════════════════════════════════════════
# 多日历史：机构/游资连续买卖分析
# ══════════════════════════════════════════════════════════════
def _recent_trade_days(n=6):
    """最近 n 个交易日（YYYY-MM-DD）"""
    import importlib
    from datetime import datetime, timedelta
    P = importlib.import_module('predict_server')
    out = []
    d = datetime.now()
    for _ in range(n * 3):
        if len(out) >= n:
            break
        try:
            if P.is_trade_day(d):
                out.append(d.strftime('%Y-%m-%d'))
        except Exception:
            pass
        d = d - timedelta(days=1)
    return out


def refresh_lhb_history(days=6):
    """拉近 N 日龙虎榜 → sm:lhb_hist（按股票聚合）

    存储：sm:lhb_hist  hash  code → JSON[{date, types, net_total, top_seats}]
    """
    import importlib
    P = importlib.import_module('predict_server')
    dates = _recent_trade_days(days)
    hist = {}          # code -> [record]
    got = 0
    for dt in dates:
        try:
            raw = fetch_lhb(dt)
        except Exception:
            continue
        if not raw:
            continue
        got += 1
        for code, item in raw.items():
            summ = summarize(item)
            if not summ.get('has_real_seat'):
                continue
            rec = {
                'date': dt,
                'name': item.get('name') or '',
                'change_pct': item.get('change_pct'),
                'types': summ['types'],
                'net_total': summ['net_total'],
                'n_seats': summ['n_seats'],
                'top': [{'seat': x['seat'], 'type': x['type'], 'net': x['net']}
                        for x in (summ.get('seats') or [])[:5]],
            }
            hist.setdefault(code, []).append(rec)

    if P._REDIS is not None and hist:
        pipe = P._REDIS.pipeline()
        pipe.delete('sm:lhb_hist')
        items = list(hist.items())
        for i in range(0, len(items), 500):
            chunk = dict(items[i:i + 500])
            pipe.hset('sm:lhb_hist', mapping={
                k: json.dumps(v, ensure_ascii=False) for k, v in chunk.items()})
        pipe.execute()

    return {'ok': True, 'dates': got, 'stocks': len(hist), 'range': [dates[-1], dates[0]] if dates else []}


def analyze_lhb(code):
    """某只股票的龙虎榜多日分析

    返回：
      days        上榜天数
      inst_net    机构类（机构自营+外资+北向）累计净买
      hot_net     游资类累计净买
      retail_net  量化/散户类累计净买
      inst_streak 机构连续净买天数（从最近一天往回数）
      hot_streak  游资连续净买天数
      verdict     结论
    """
    import importlib
    P = importlib.import_module('predict_server')
    try:
        raw = P._REDIS.hget('sm:lhb_hist', str(code))
    except Exception:
        return None
    if not raw:
        return None
    try:
        recs = json.loads(raw if isinstance(raw, str) else raw.decode())
    except Exception:
        return None
    if not recs:
        return None
    recs.sort(key=lambda r: r.get('date') or '')

    INST = ('机构自营', '外资', '北向资金')
    HOT = ('游资',)
    RETAIL = ('量化/散户',)

    def sumby(rec, keys):
        t = rec.get('types') or {}
        return sum(v for k, v in t.items() if k in keys)

    inst_net = sum(sumby(r, INST) for r in recs)
    hot_net = sum(sumby(r, HOT) for r in recs)
    retail_net = sum(sumby(r, RETAIL) for r in recs)
    total = sum(r.get('net_total') or 0 for r in recs)

    def streak(keys):
        n = 0
        for r in reversed(recs):
            if sumby(r, keys) > 0:
                n += 1
            else:
                break
        return n

    inst_streak = streak(INST)
    hot_streak = streak(HOT)

    # 结论
    parts = []
    if inst_streak >= 2:
        parts.append('机构连续 %d 日净买入（累计 %+.0f万），真建仓' % (inst_streak, inst_net / 1e4))
    elif inst_net > 0 and abs(inst_net) > 3e7:
        parts.append('机构净买 %+.0f万' % (inst_net / 1e4))
    if hot_streak >= 2:
        parts.append('游资连续 %d 日净买（累计 %+.0f万），短线接力中' % (hot_streak, hot_net / 1e4))
    elif hot_net > 0 and abs(hot_net) > 3e7:
        parts.append('游资净买 %+.0f万' % (hot_net / 1e4))
    if retail_net < -3e7:
        parts.append('散户/量化净卖 %+.0f万（筹码在集中）' % (retail_net / 1e4))
    elif retail_net > 3e7:
        parts.append('散户/量化净买 %+.0f万（筹码在分散，谨慎）' % (retail_net / 1e4))

    verdict = '；'.join(parts) if parts else '榜单无明显资金特征'

    return {
        'days': len(recs),
        'dates': [r.get('date') for r in recs],
        'inst_net': round(inst_net, 0),
        'hot_net': round(hot_net, 0),
        'retail_net': round(retail_net, 0),
        'total_net': round(total, 0),
        'inst_streak': inst_streak,
        'hot_streak': hot_streak,
        'verdict': verdict,
        'history': recs,
    }


def daily_flow_summary(topn=10):
    """当日龙虎榜资金总览：机构/游资净买最多的票"""
    import importlib
    P = importlib.import_module('predict_server')
    all_lhb = load_all()
    if not all_lhb:
        return {'available': False}
    rows = []
    for code, s in all_lhb.items():
        t = s.get('types') or {}
        inst = sum(v for k, v in t.items() if k in ('机构自营', '外资', '北向资金'))
        hot = t.get('游资') or 0
        retail = t.get('量化/散户') or 0
        rows.append({
            'code': code, 'name': s.get('name') or '',
            'net_total': s.get('net_total') or 0,
            'inst_net': round(inst, 0), 'hot_net': round(hot, 0),
            'retail_net': round(retail, 0),
            'n_seats': s.get('n_seats') or 0,
            'change_pct': s.get('change_pct'),
        })
    by_inst = sorted(rows, key=lambda r: -r['inst_net'])[:topn]
    by_hot = sorted(rows, key=lambda r: -r['hot_net'])[:topn]
    return {
        'available': True,
        'date': None,
        'total': len(rows),
        'by_inst': by_inst,
        'by_hot': by_hot,
    }
