# -*- coding: utf-8 -*-
"""A股短线作战计划引擎 playbook.py

设计依据（游资体系，非因子模型）：
  炒股养家：情绪周期四阶段，退潮期空仓是最高胜率；买在分歧卖在一致
  陈小群：只做主线龙头；龙头需带动板块≥5家；换手10%~30%健康，>60%死亡换手
  赵老哥：二板定龙头，一板看不出；没爆量的不能算龙头

四层漏斗：
  Gate 0 情绪阶段  → 决定今天做不做、总仓位
  Gate 1 主线板块  → 涨停≥5家且有连板，否则杂毛
  Gate 2 龙头强度  → 连板/封单占比/封板时间/开板次数/换手
  Gate 3 买点条件  → 弱转强 / 分歧低吸 / 首板试错
  Gate 4 可买性    → 一字板买不到，必须排除

输出：明日作战计划（不是"选股名单"——不给大名单，不符合就明说今天不做）
"""
import json
import time
from datetime import datetime, timedelta
from collections import defaultdict, Counter

VERSION = 'pb-2026-11-30'

# ══════════════════════════════════════════════════════════════════
# BACKTEST_EVIDENCE —— 本文件里所有买点规则都用回测数据校准过
#
# 数据：2024-11-01 ~ 2026-11-27，504 个交易日，4359 只股票
# 方法：从 K 线重建历史涨停池（精确率 81.2% / 召回率 81.1%），
#       统计「今日涨停 → 次日不同开盘情形的收益」
#
# 核心结论：
#   1. 涨停股次日平均高开 3.05%，次日开盘追高 = 负期望（-0.60%）
#   2. 低开买入是唯一稳定正期望：低开<-5% +2.01%，低开-5~-2% +0.92%
#   3. 高开>5% 开盘买 -1.58%，胜率仅 29.5%
#   4. 但高开>5% 的 2 板最终晋级3板率 64.8% → 钱在回落里，不在开盘
#   5. 2板晋级率 32.7% vs 1板 16.7% → 「二板定龙头」筛选本身有效
#   6. 当日封板买入 → 次日高开卖出，才是打板的真实盈利来源（+6.99% @ 高开>5%）
# ══════════════════════════════════════════════════════════════════
STAGE_NAMES = ('冰点', '启动', '发酵', '高潮', '分歧', '退潮')


def _P():
    """惰性导入，避免与 predict_server 循环依赖"""
    import predict_server as P
    return P


# ══════════════════════════════════════════════════════════════════
# 工具
# ══════════════════════════════════════════════════════════════════
def _f(x, d=0.0):
    try:
        return float(x)
    except Exception:
        return d


def _i(x, d=0):
    try:
        return int(x)
    except Exception:
        return d


def first_seal_minutes(t):
    """首次封板时间(如 92500) → 距 9:30 开盘分钟数；集合竞价涨停记 0"""
    t = _i(t)
    if t <= 0:
        return 240.0
    hh, mm = t // 10000, (t % 10000) // 100
    if hh < 9 or (hh == 9 and mm <= 30):
        return 0.0
    mins = (hh - 9) * 60 + mm - 30
    if hh >= 13:
        mins -= 90                      # 午休
    elif hh == 11 and mm > 30:
        mins -= 0
    return max(0.0, min(240.0, float(mins)))


def is_one_word(zt_item, quote):
    """一字板：集合竞价就封 + 换手极低 → 开盘排不到队

    ⚠️ 回测修正（2024-11~2026-11）：一字板次日收益 +4.712%（中位+9.95%，胜率71.1%），
       远高于非一字板 +1.468%。所以「买不到」不等于「没价值」：
       - 已有持仓：绝对不要卖（次日中位+9.95%）
       - 空仓：可以挂涨停价排队博成交（早盘成交概率不低）
       - 不能因为它"买不到"就当成负面信号
    """
    fm = first_seal_minutes(zt_item.get('firstTime'))
    to = _f((quote or {}).get('turnover'), -1)
    if fm <= 0.5 and (to < 0 or to < 3.0):
        return True
    return False


def tradeable_score(zt_item, quote):
    """可买性 0~1：换手是否充分、封单是否坚决、会不会开板

    核心矛盾：最强的票买不到，能买到的是弱票。
    所以这一步要回答「在能买到的里面哪个最好」，而不是「哪个最好」。
    """
    to = _f((quote or {}).get('turnover'), -1)
    seal_ratio = _f(zt_item.get('sealRatio'))
    fm = first_seal_minutes(zt_item.get('firstTime'))
    bc = _i(zt_item.get('breakCount'))

    if is_one_word(zt_item, quote):
        return 0.3, ('一字板：排不到队（回测次日中位+9.95%，胜率71.1%，是最强形态）。'
                    '可挂涨停价排队，或用「已有持仓不卖」替代「买入」')
    s = 0.5
    if 5 <= to <= 30:
        s += 0.3                          # 换手健康，能买得到
    elif 3 <= to < 5:
        s += 0.1
    elif 30 < to <= 45:
        s += 0.05
    elif to > 60:
        s -= 0.4                          # 死亡换手
    if seal_ratio >= 3:
        s += 0.2
    elif seal_ratio >= 1:
        s += 0.1
    elif seal_ratio < 0.3:
        s -= 0.2                          # 封板不坚决
    if bc >= 3:
        s -= 0.15                         # 反复开板
    if fm <= 5:
        s += 0.1                          # 早封
    s = max(0.0, min(1.0, s))
    note = ''
    if s < 0.3:
        note = '可买性差'
    return round(s, 2), note


# ══════════════════════════════════════════════════════════════════
# 数据装载
# ══════════════════════════════════════════════════════════════════
def load_data():
    P = _P()
    r = P._REDIS
    out = {'ts': datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

    raw = r.get('sm:ztpool')
    if not raw:
        out['error'] = '涨停池缺失（需先跑 refresh_ztpool）'
        return out
    zt = json.loads(raw)
    out['date'] = zt.get('date')
    out['zt'] = zt.get('items') or []

    raw = r.get('sm:zbpool')
    out['zb'] = (json.loads(raw).get('items') or []) if raw else []

    quotes = {}
    try:
        for k, v in r.hgetall('sm:quotes').items():
            kk = k.decode() if isinstance(k, bytes) else k
            try:
                quotes[kk] = json.loads(v)
            except Exception:
                pass
    except Exception:
        pass
    out['quotes'] = quotes

    ind = {}
    try:
        for k, v in r.hgetall('sm:industry').items():
            kk = k.decode() if isinstance(k, bytes) else k
            ind[kk] = v.decode() if isinstance(v, bytes) else v
    except Exception:
        pass
    out['industry'] = ind

    out['hist'] = load_history(12)
    return out


def load_history(n=12):
    """读 zt_history 最近 n 个交易日: {date: {code: limitCount}}"""
    P = _P()
    import sqlite3
    out = {}
    try:
        c = sqlite3.connect('file:%s?mode=ro' % P.DB, uri=True)
        rows = c.execute('SELECT date, data FROM zt_history ORDER BY date DESC LIMIT ?',
                         (n,)).fetchall()
        c.close()
        for d, ds in rows:
            d = str(d).replace('-', '')
            if len(d) != 8:
                continue
            try:
                arr = json.loads(ds)
            except Exception:
                continue
            out[d] = {str(a.get('code')): _i(a.get('limitCount'), 1) for a in arr if a.get('code')}
    except Exception:
        pass
    return out


def snapshot_today():
    """把当日涨停梯队写入 zt_history（后端自己写，不再依赖前端上报）"""
    P = _P()
    import sqlite3
    raw = P._REDIS.get('sm:ztpool')
    if not raw:
        return 0, '涨停池缺失'
    zt = json.loads(raw)
    date = zt.get('date')
    items = zt.get('items') or []
    if not date or not items:
        return 0, '无数据'
    slim = [{'code': str(x.get('code')), 'limitCount': _i(x.get('limitCount'), 1),
             'industry': x.get('industry') or '', 'seal': _f(x.get('seal'))} for x in items]
    try:
        with sqlite3.connect(P.DB, timeout=15) as c:
            c.execute('CREATE TABLE IF NOT EXISTS zt_history (date TEXT PRIMARY KEY, data TEXT)')
            c.execute('REPLACE INTO zt_history VALUES (?,?)',
                      (date, json.dumps(slim, ensure_ascii=False)))
        return len(slim), date
    except Exception as e:
        return 0, 'db error %s' % e


# ══════════════════════════════════════════════════════════════════
# Gate 0：情绪阶段
# ══════════════════════════════════════════════════════════════════
def gate0_sentiment(d):
    """情绪周期判定

    ⚠️ 回测修正（2024-11~2026-11，504 交易日）：
       打板口径下，情绪档位对次日收益**没有明显区分度**：
         冰点 +2.129% / 启动 +1.760% / 发酵 +1.862% / 退潮 +2.717%
       全样本 +1.830%。差异在 ±0.9pp 内，且冰点期反而偏高。
       真正有区分度的是**连板高度**：
         1板 +1.49~2.04% / 2板 +2.26~4.30% / 3板+ +2.52~4.03%
       所以：情绪档位只用于「说明市场状态」，不应用来机械地决定空仓。
       position_max 保留作为风险上限，但冰点期不建议强制空仓。
    """
    zt, zb, quotes, hist = d['zt'], d['zb'], d['quotes'], d.get('hist') or {}
    date = str(d.get('date') or '')

    n_zt, n_zb = len(zt), len(zb)
    break_rate = n_zb / (n_zt + n_zb) * 100 if (n_zt + n_zb) else 0.0
    ladder = Counter(_i(x.get('limitCount'), 1) for x in zt)
    max_board = max(ladder) if ladder else 0
    n_lian = sum(v for k, v in ladder.items() if k >= 2)
    n_hi = sum(v for k, v in ladder.items() if k >= 3)

    # ── 晋级率：需要"上一个交易日"的梯队，且必须是紧邻的（数据断档就不算） ──
    prev_dates = sorted([x for x in hist if x < date], reverse=True)
    prev, prev_ok = {}, False
    if prev_dates:
        try:
            d0 = datetime.strptime(date, '%Y%m%d')
            d1 = datetime.strptime(prev_dates[0], '%Y%m%d')
            # 相隔 ≤5 个自然日才算"上一个交易日"（覆盖周末+短假）；更早说明断档
            prev_ok = (d0 - d1).days <= 5
        except Exception:
            prev_ok = False
        if prev_ok:
            prev = hist[prev_dates[0]]
    promo, premium = None, None
    if prev:
        cur = {str(x.get('code')): _i(x.get('limitCount'), 1) for x in zt}
        base = [c for c, lc in prev.items() if lc == 1]
        if base:
            ok = sum(1 for c in base if cur.get(c, 0) >= 2)
            promo = ok * 100.0 / len(base)          # 首板→2板 晋级率
        # 昨日涨停今日溢价
        chs = []
        for c in prev:
            q = quotes.get(c) or {}
            ch = q.get('chg')
            if ch is not None:
                try:
                    chs.append(float(ch))
                except Exception:
                    pass
        if chs:
            premium = sum(chs) / len(chs)

    # ── 阶段判定（多因子打分，避免单指标误判）──
    score = 0
    if n_zt >= 100: score += 2
    elif n_zt >= 60: score += 1
    elif n_zt < 40: score -= 2
    if max_board >= 6: score += 2
    elif max_board >= 4: score += 1
    elif max_board <= 2: score -= 1
    if break_rate < 15: score += 2
    elif break_rate < 25: score += 1
    elif break_rate > 35: score -= 2
    elif break_rate > 28: score -= 1
    if n_lian >= 25: score += 2
    elif n_lian >= 12: score += 1
    elif n_lian <= 5: score -= 1
    if promo is not None:
        if promo >= 35: score += 2
        elif promo >= 25: score += 1
        elif promo < 12: score -= 2
    if premium is not None:
        if premium >= 2: score += 2
        elif premium >= 0: score += 1
        elif premium < -3: score -= 2

    if score >= 7:
        stage, pos, mode = '发酵期(主升)', 0.50, '锁仓龙头，加仓中军/首板补涨'
    elif score >= 4:
        stage, pos, mode = '启动期(试错)', 0.25, '首板/二板轻仓试错，确认后加仓'
    elif score >= 2:
        stage, pos, mode = '过渡期', 0.15, '观察为主，只做最强主线'
    elif score >= -1:
        stage, pos, mode = '高位分歧期', 0.15, '分批减仓，只留绝对龙头'
    elif score >= -3:
        stage, pos, mode = '退潮初期', 0.05, '减到极轻仓，不新开'
    else:
        stage, pos, mode = '冰点/退潮期', 0.00, '空仓。空仓是最高胜率的操作'

    # 高潮期特判：涨停很多但连板高度回落 = 一致性耗尽，反而是减仓点
    if n_zt >= 120 and max_board <= 3:
        stage, pos, mode = '高潮(一致性耗尽)', 0.10, '分批止盈，不追高'

    return {
        'stage': stage, 'score': score,
        'position_max': round(pos, 2), 'mode': mode,
        'n_zt': n_zt, 'n_zb': n_zb, 'break_rate': round(break_rate, 1),
        'max_board': max_board, 'n_lian': n_lian, 'n_hi': n_hi,
        'ladder': dict(sorted(ladder.items(), reverse=True)),
        'promotion': round(promo, 1) if promo is not None else None,
        'promotion_ok': bool(prev_ok),
        'premium': round(premium, 2) if premium is not None else None,
        'prev_date': prev_dates[0] if (prev_dates and prev_ok) else None,
        'prev_gap_note': (None if prev_ok else
                          ('上一份梯队是 %s，与今日断档，晋级率/溢价率不计算'
                           % (prev_dates[0] if prev_dates else '无'))),
    }


# ══════════════════════════════════════════════════════════════════
# Gate 1（新）：主线概念
#
# A 股短线炒的是「概念/题材」而不是「行业」。
#   行业 = 静态分类（半导体、IT服务）→ 一年不变，无法反映资金叙事
#   概念 = 动态叙事（华为概念、机器人、算力、CPO）→ 每天在变
# 实测 2026-11-27：按行业看是「半导体 64家」，
#   按概念看是「华为概念 129家 / 人工智能 98家 / 机器人 88家(最高6板)」。
# 同一批股票，行业切分把主线切碎了。
# ══════════════════════════════════════════════════════════════════
def gate1_concepts(d, min_zt=5, topn=8):
    """概念强度榜。返回 None 表示概念数据缺失，调用方应降级到行业"""
    try:
        import concepts as C
        cc, sc, meta = C.load_concepts()
        if not cc:
            return None
        res = C.concept_strength(d['zt'], d.get('quotes') or {}, cc, meta, min_zt=min_zt)
        for i, r in enumerate(res):
            r['is_main'] = i < topn
        return {'all': res, 'main': res[:topn], 'stock_concepts': sc, 'meta': meta}
    except Exception as e:
        import traceback
        traceback.print_exc()
        return None


def concepts_of(code, cc_data=None):
    """某只股票所属概念（按成分规模升序，越细分越靠前）"""
    try:
        import concepts as C
        if cc_data is None:
            _cc, sc, meta = C.load_concepts()
        else:
            sc, meta = cc_data.get('stock_concepts') or {}, cc_data.get('meta') or {}
        return C.stock_concept_list(code, sc, meta, 10)
    except Exception:
        return []


# ══════════════════════════════════════════════════════════════════
# 动量/异动缓存（进程内 60s）
# ══════════════════════════════════════════════════════════════════
_MOM_CACHE = {'at': 0.0, 'data': None}


def _momentum_map():
    """{code: momentum_record}，带 60 秒进程内缓存"""
    import time as _t
    if _MOM_CACHE['data'] is not None and (_t.time() - _MOM_CACHE['at']) < 60:
        return _MOM_CACHE['data']
    try:
        import momentum as MOM
        m = MOM.load_momentum()
    except Exception:
        m = {}
    _MOM_CACHE['data'] = m
    _MOM_CACHE['at'] = _t.time()
    return m


def data_status(data_date=None):
    """数据日期口径：告诉用户「你看到的这些是哪个交易日的」

    返回 {date, date_str, expected, expected_str, is_stale, stale_days, note, level}
    """
    P = _P()
    now = datetime.now()
    iso = None
    try:
        iso = now.isoweekday()      # 1=周一 ... 7=周日
    except Exception:
        pass
    hm = now.hour * 60 + now.minute

    def is_td(d):
        try:
            return bool(P.is_trade_day(d))
        except Exception:
            return d.isoweekday() <= 5

    # 期望数据日：今天交易日且过了 09:30 → 今天；否则往前找最近交易日
    expected = None
    if is_td(now) and hm >= 9 * 60 + 30:
        expected = now
    else:
        cur = now
        for _ in range(20):
            cur = cur - timedelta(days=1)
            if is_td(cur):
                expected = cur
                break

    def fmt(d):
        if not d:
            return ''
        wd = '周一周二周三周四周五周六周日'[d.isoweekday() * 2 - 2:d.isoweekday() * 2]
        return '%s（%s）' % (d.strftime('%Y-%m-%d'), wd)

    out = {
        'server_time': now.strftime('%Y-%m-%d %H:%M'),
        'date': str(data_date) if data_date else None,
        'date_str': '',
        'expected': expected.strftime('%Y%m%d') if expected else None,
        'expected_str': fmt(expected),
        'is_stale': False,
        'stale_days': 0,
        'level': 'ok',
        'note': '',
    }

    if not data_date:
        out['level'] = 'unknown'
        out['note'] = '数据日期未知'
        return out

    ds = str(data_date)
    if len(ds) == 8:
        try:
            d = datetime.strptime(ds, '%Y%m%d')
            out['date_str'] = fmt(d)
            if expected:
                gap = (expected - d).days
                out['stale_days'] = gap
                if gap <= 0:
                    out['note'] = '数据为最新交易日'
                elif gap <= 4:
                    out['is_stale'] = True
                    out['level'] = 'warn'
                    out['note'] = ('数据为 %s，比应有交易日 %s 落后 %d 天。'
                                   '若刚收盘，盘后任务可能还在跑'
                                   % (out['date_str'], out['expected_str'], gap))
                else:
                    out['is_stale'] = True
                    out['level'] = 'bad'
                    out['note'] = ('⚠ 数据严重滞后：%s，应为 %s（落后 %d 天）。'
                                   '请检查盘后任务是否正常'
                                   % (out['date_str'], out['expected_str'], gap))
        except Exception:
            pass
    return out


def momentum_watch(topn=12, nearn=10):
    """热门股榜 + 异动监控

    热门股 = 趋势分最高的非涨停股（涨停股已在别处展示）
    异动监控 = 临近异动阈值（卡异动）+ 已达严重异动（停牌核查风险）
    """
    store = _momentum_map()
    if not store:
        return {'available': False, 'hot': [], 'near': [], 'super': [], 'counts': {}}

    zt_codes = set()
    try:
        raw = _P()._REDIS.get('sm:ztpool')
        if raw:
            zt = json.loads(raw)
            zt_codes = {str(x.get('code')) for x in (zt.get('items') or [])}
    except Exception:
        pass

    hot, near, sup = [], [], []
    for code, r in store.items():
        ab = r.get('abn') or {}
        lv = ab.get('level') or 'safe'
        item = {
            'code': code, 'name': r.get('name') or '',
            'chg': r.get('chg'), 'chg5': r.get('chg5'), 'chg20': r.get('chg20'),
            'amt': r.get('amt'), 'turnover': r.get('turnover'),
            'score': r.get('score'),
            'level': lv,
            'chg3': (ab.get('today') or {}).get('cum3'),
            'need_chg': ((ab.get('next') or {}).get('d3') or {}).get('need_chg'),
            'next_state': ((ab.get('next') or {}).get('d3') or {}).get('state'),
            'event_count': ab.get('event_count'),
            'event_limit': ab.get('event_limit'),
            'stop_risk': bool(ab.get('stop_risk')),
            'in_zt': code in zt_codes,
        }
        if lv in ('super',):
            sup.append(item)
        elif lv == 'near':
            near.append(item)
        # 热门股：有趋势且成交够，不限是否涨停（涨停股也列出，标注）
        if _f(r.get('amt')) >= 3 and _f(r.get('chg20'), -999) >= 15:
            hot.append(item)

    hot.sort(key=lambda r: -_f(r.get('score')))
    near.sort(key=lambda r: _f(r.get('need_chg'), 999))
    sup.sort(key=lambda r: -(_f(r.get('event_count')) or 0))

    return {
        'available': True,
        'hot': hot[:topn],
        'near': near[:nearn],
        'super': sup[:topn],
        'counts': {
            'hot': len(hot), 'near': len(near), 'super': len(sup),
        },
    }


# ══════════════════════════════════════════════════════════════════
# Gate 1：主线板块
# ══════════════════════════════════════════════════════════════════
def gate1_mainlines(zt, topn=3, min_zt=5):
    by_ind = defaultdict(list)
    for x in zt:
        by_ind[x.get('industry') or '未分类'].append(x)

    rows = []
    for ind, arr in by_ind.items():
        cnt = len(arr)
        mx = max(_i(a.get('limitCount'), 1) for a in arr)
        lian = sum(1 for a in arr if _i(a.get('limitCount'), 1) >= 2)
        seal = sum(_f(a.get('seal')) for a in arr)
        if cnt >= min_zt and lian >= 1:          # 硬条件：≥5家涨停 + 至少1只连板
            score = cnt * 1.0 + mx * 2.0 + lian * 1.5 + (seal / 1e8) * 0.3
            rows.append({'industry': ind, 'n_zt': cnt, 'max_board': mx,
                         'n_lian': lian, 'seal_sum': round(seal / 1e8, 2),
                         'score': round(score, 1)})
    rows.sort(key=lambda r: -r['score'])
    for i, r in enumerate(rows):
        r['rank'] = i + 1
        r['is_main'] = i < topn

    excluded = [{'industry': ind, 'n_zt': len(arr),
                 'max_board': max(_i(a.get('limitCount'), 1) for a in arr)}
                for ind, arr in by_ind.items()
                if not (len(arr) >= min_zt and any(_i(a.get('limitCount'), 1) >= 2 for a in arr))]
    excluded.sort(key=lambda r: -r['n_zt'])
    return {'all': rows, 'main': rows[:topn], 'excluded_count': len(excluded),
            'by_ind': by_ind, 'excluded_top': excluded[:8]}


# ══════════════════════════════════════════════════════════════════
# Gate 2：龙头强度
# ══════════════════════════════════════════════════════════════════
def gate2_leaders(d, mainlines, min_board=2):
    zt, quotes, by_ind = d['zt'], d['quotes'], mainlines['by_ind']
    main_names = {m['industry'] for m in mainlines['main']}
    out = []
    for x in zt:
        ind = x.get('industry') or ''
        if ind not in main_names:
            continue
        lc = _i(x.get('limitCount'), 1)
        if lc < min_board:                  # 赵老哥：一板看不出个毛
            continue
        code = str(x.get('code'))
        q = quotes.get(code) or {}
        seal_ratio = _f(x.get('sealRatio'))
        fm = first_seal_minutes(x.get('firstTime'))
        bc = _i(x.get('breakCount'))
        ind_cnt = len(by_ind.get(ind) or [])
        to = q.get('turnover')
        to = float(to) if to is not None else None

        s = 0.0
        s += lc * 3.0                                  # 连板数
        s += min(seal_ratio, 15) * 1.5                 # 封单占流通比（封顶防异常）
        s += (1 - fm / 240.0) * 2.0                    # 越早封越强
        s -= bc * 2.0                                  # 开板次数扣分
        s += min(ind_cnt, 40) * 0.2                    # 板块带动性
        pen = []
        if to is not None:
            if to < 5:
                s -= 1.0; pen.append('缩量')
            elif to > 60:
                s -= 3.0; pen.append('死亡换手')

        trade, tnote = tradeable_score(x, q)

        # 异动状态（严重异动要否决）
        mmap = _momentum_map()
        mr = mmap.get(code) or {}
        mab = mr.get('abn') or {}

        out.append({
            'code': code, 'name': x.get('name') or '', 'industry': ind,
            'limit_count': lc, 'seal': round(_f(x.get('seal')) / 1e8, 2),
            'seal_ratio': seal_ratio, 'first_time': x.get('firstTime'),
            'first_min': fm, 'break_count': bc, 'ind_zt': ind_cnt,
            'turnover': to, 'strength': round(s, 2),
            'tradeable': trade, 'trade_note': tnote,
            'price': q.get('price') or round(_f(x.get('price')) / 1000.0, 2),
            'penalty': pen,
            'abn_level': mab.get('level') or 'safe',
            'abn_event': mab.get('event_count'),
            'abn_limit': mab.get('event_limit'),
            'abn_stop_risk': bool(mab.get('stop_risk')),
            'abn_facts': mab.get('facts') or [],
            'abn_forward': mab.get('forward') or [],
            'chg20': mr.get('chg20'),
        })
    out.sort(key=lambda r: -r['strength'])
    return out


# ══════════════════════════════════════════════════════════════════
# Gate 3+4：买点 + 可买性
# ══════════════════════════════════════════════════════════════════
def gate3_entries(sent, leaders, max_out=5):
    stage = sent['stage']
    pos_max = sent['position_max']
    res = []
    for L in leaders:
        if len(res) >= max_out:
            break
        veto = None
        veto_soft = None
        entries = []

        # ── 否决项 ──
        # ① 严重异常波动（10日内异动次数达门槛）→ 随时停牌核查，绝对不能碰
        if L.get('abn_level') == 'super':
            # 【回测 2024-11~2026-11】已触发异动的涨停股次日 +2.462%，胜率59.3%（最高档）
            # 停牌核查风险真实存在但"否决"会错过最强的一批票
            # → 软否决：允许做，仓位砍半，风险写清楚
            veto_soft = ('已触发严重异常波动（10日内 %s 次同向异动，门槛 %s 次）。'
                         '【回测】这类票次日收益最高(+2.46%%，胜率59%%），'
                         '但停牌核查风险不可控 —— 可做，仓位砍半'
                         % (L.get('abn_event'), L.get('abn_limit')))
        elif L.get('abn_level') == 'near' and L.get('abn_stop_risk'):
            veto = '10日内 %s 次同向异动，再异动就触发停牌核查，风险过高' % L.get('abn_event')

        # ② 陈小群铁律
        if not veto and L['turnover'] is not None and L['turnover'] > 60:
            veto = '换手 %.0f%% 死亡换手，不碰' % L['turnover']
        elif not veto and (L.get('tradeable') or 0.0) <= 0.0:
            veto = L['trade_note'] or '买不到'
        elif not veto and L['seal_ratio'] is not None and L['seal_ratio'] <= 0.3:
            # seal_ratio 可能为 None（东财接口偶发缺字段）→ 必须判 None
            veto = '封单占流通仅 %.2f%%，封板不坚决' % L['seal_ratio']

        if not veto:
            to = L['turnover']
            lc = L['limit_count']

            # ① 二板定龙头（赵老哥核心）—— 规则按回测证据重写
            # 【回测数据 2024-11~2026-11 / 504交易日 / 4359只】
            #   2板次日各开盘情形（开盘买→当日收盘卖）：
            #     大幅低开<-5%  +2.52% 胜率50.4%
            #     低开 -5~-2%   +0.79% 胜率48.7%
            #     平开 0~2%     -0.07%
            #     高开>5%       -1.95% 胜率22.9%   ← 但晋级3板率 64.8%
            #   → 结论：低开才买；高开>5% 等回落，不追
            # None 保护：first_min / seal_ratio 可能为 None
            _fm = L.get('first_min')
            _sr = L.get('seal_ratio')
            if (lc == 2
                    and _fm is not None and _fm <= 30
                    and _sr is not None and _sr >= 1.0
                    and to is not None and 5 <= to <= 35
                    and (L.get('break_count') or 0) == 0):
                entries.append({
                    'type': '二板定龙头',
                    'trigger': ('次日【低开 -2% 以内】才介入；若大幅低开<-3% 更好（回测 +2.52%）。'
                                '高开 0~2% 观望，高开 >5% 绝对不追（回测 -1.95%，胜率仅22.9%）'),
                    'invalid': ('明日高开 >5% 仍追高；或盘中跌破前一日收盘价且不回头'),
                    'note': ('开盘%d分封板、封单占比%.2f%%、换手%.0f%%=充分换手。'
                             '回测：2板晋级3板率 32.7%%（1板仅16.7%%），是有效的龙头筛选；'
                             '但买入时机决定盈亏 —— 低开买赚，高开追亏'
                             % (_fm, _sr, to)),
                    'weight': 1.0,
                })
                # ⭐ 高开情形的独立提示（这是回测里最大的坑）
                entries.append({
                    'type': '高开处理',
                    'trigger': ('若次日高开 >5%：不要开盘买。等回落到前一日收盘价附近再看，'
                                '回落不破且分时走强才是「买在分歧」'),
                    'invalid': '高开后一路阴跌不回，或直接跌破前日收盘价',
                    'note': '回测：2板高开>5% 当天开盘买平均亏 1.95%，胜率仅 22.9%；'
                            '但这批票最终晋级3板率高达 64.8% —— 钱在回落里，不在开盘',
                    'weight': 0.9,
                })

            # ② 弱转强打板：昨日分歧/烂板 → 明日翻红+放量
            if (L.get('break_count') or 0) >= 1:
                entries.append({
                    'type': '弱转强打板',
                    'trigger': ('竞价平开或小幅低开(-2%~+1%)，开盘5分钟内放量拉到 +5% 以上再打。'
                                '⚠️ 不要竞价就追——回测显示高开>5%开盘买胜率只有22.9%'),
                    'invalid': '竞价高开>5%（已透支）、或开盘10分钟站不上+3%',
                    'note': '昨日开板%d次=分歧。弱转强的本质是「低开/平开后转强」，不是「高开追」'
                            % L['break_count'],
                    'weight': 0.95,
                })

            # ③ 分歧低吸：龙头 + 缩量 + 回踩
            # 【回测最强的一类】低开买入是唯一在统计上稳定正收益的入场方式
            if lc >= 3 and to is not None and to < 10:
                entries.append({
                    'type': '分歧低吸',
                    'trigger': ('盘中回踩 5 日线/前日均价，缩量止跌且有大单承接。'
                                '开盘大幅低开(<-3%)直接分批接，是回测最优入场点'),
                    'invalid': '放量跌破前低，或板块出现批量炸板',
                    'note': (f'换手仅{to:.0f}%=缩量。回测：低开<-5%买入的涨停股次日当日收益 +2.01%'
                             '（胜率46.5%），低开-5~-2% 收益 +0.92%（胜率50.3%）——'
                             '低开接是统计上唯一稳定的正期望'),
                    'weight': 1.0,
                })

            # ④ 首板试错：只在启动期，且封单必须坚决
            if (stage.startswith('启动') and lc == 1
                    and L.get('seal_ratio') is not None and L['seal_ratio'] >= 1.0):
                entries.append({
                    'type': '启动期首板试错',
                    'trigger': '次日低开(<-1%)或平开后再放量上攻才买；高开>5%放弃',
                    'invalid': '次日高开>5%追高、或炸板',
                    'note': ('启动期首板，封单占比%.2f%%。回测：1板晋级2板率仅 16.7%%，'
                             '首板是概率最差的买点，只能轻仓' % L['seal_ratio']),
                    'weight': 0.6,
                })

            # ⑤ 发酵期锁仓/加仓提示
            if stage.startswith('发酵') and lc >= 3:
                entries.append({
                    'type': '锁仓/加仓',
                    'trigger': '已持有则锁仓；未持有则等回踩不破5日线再加，不追高',
                    'invalid': '缩量加速后炸板，或板块跟风批量下跌',
                    'note': '发酵期龙头加速段，追高性价比低',
                    'weight': 0.5,
                })

        item = dict(L)
        item['veto'] = veto
        item['veto_soft'] = veto_soft
        item['entries'] = entries
        item['position'] = round(min(pos_max / max(1, max_out), 0.30), 2) if entries else 0.0
        px = L.get('price')
        if px:
            item['stop_loss'] = round(float(px) * 0.95, 2)
            item['stop_note'] = '-5% 铁律止损'
        res.append(item)
    return res


# ══════════════════════════════════════════════════════════════════
# 卖点/离场条件
#
# 买入只占一半，卖出才是决定盈亏的关键。
# 之前只有「-5% 止损」，那是兜底，不是策略。
# ══════════════════════════════════════════════════════════════════
def build_sell_plan(zt_item, zb_item, quote, abn, intra, mom, sector_zt):
    """生成卖点条件列表

    每条 { when, action, why, priority }
    priority: high(立即) / mid(盘中) / low(观察)
    """
    out = []
    lc = _i((zt_item or {}).get('limitCount'), 0)
    to = None
    try:
        to = float((quote or {}).get('turnover'))
    except Exception:
        to = None
    abn_lv = (abn or {}).get('level') or 'safe'
    abn_nd = ((abn or {}).get('next') or {}).get('d3') or {}
    abn_hd = abn_nd.get('need_chg')      # 明日触发异动所需涨幅（滚动窗口）
    beh = (intra or {}).get('behavior') or ''
    c20 = _f((mom or {}).get('chg20'))

    # ① 缩量加速涨停 → 次日冲高止盈
    if lc >= 2 and to is not None and to < 10:
        out.append({
            'when': '次日冲高到 +5% 以上，或触及涨停后无力封板',
            'action': '止盈一半',
            'why': '今日换手仅 %.0f%%（缩量加速），次日容易一致转分歧' % to,
            'priority': 'mid',
        })

    # ② 触及异动阈值 → 减仓（监管风险）
    if abn_lv == 'near' and abn_hd is not None and abn_hd > 0:
        out.append({
            'when': '明日涨幅达到 %.2f%%（触发普通异动公告线）' % abn_hd,
            'action': '减仓 1/3 以上',
            'why': '触发普通异常波动会发公告，且实证触发后易回调',
            'priority': 'high',
        })
    elif abn_lv in ('super', 'triggered'):
        out.append({
            'when': '开盘后任何时点',
            'action': '优先减仓，不恋战',
            'why': '已处严重异常波动区间，随时可能被停牌核查',
            'priority': 'high',
        })

    # ③ 开板/炸板 → 卖一半
    if lc >= 1:
        out.append({
            'when': '次日开板，且 10 分钟内回封不上',
            'action': '卖一半',
            'why': '连板股开板不回封 = 分歧确认',
            'priority': 'mid',
        })
    if zb_item:
        out.append({
            'when': '今日已炸板',
            'action': '次日竞价不强势就减',
            'why': '炸板说明抛压重，次日溢价通常为负',
            'priority': 'high',
        })

    # ④ 高位爆量 → 分批止盈
    if to is not None and to > 45:
        out.append({
            'when': '当前位置（换手已 >45%）',
            'action': '分批止盈，先出一半',
            'why': '换手 %.0f%% 属于高位爆量，接盘资金可能枯竭' % to,
            'priority': 'high',
        })

    # ⑤ 跌破 5 日线 → 清仓
    out.append({
        'when': '收盘价跌破 5 日均线',
        'action': '清仓',
        'why': '短线生命线，破位说明趋势结束',
        'priority': 'high',
    })

    # ⑥ 板块退潮 → 清仓
    if sector_zt and sector_zt < 5:
        out.append({
            'when': '所属板块涨停家数仍 <5 家',
            'action': '不补仓，反弹即走',
            'why': '板块无效应，个股难独立走强',
            'priority': 'mid',
        })

    # ⑦ 分时出货特征 → 次日低开走
    if beh and ('出货' in beh or '压制' in beh):
        out.append({
            'when': '次日低开或冲高回落',
            'action': '减仓',
            'why': '今日分时呈「%s」' % beh,
            'priority': 'high',
        })

    # ⑧ 高位滞涨（20日涨幅大但今日不动）
    if c20 >= 50 and lc == 0 and to is not None and to >= 15:
        out.append({
            'when': '明日仍未创新高',
            'action': '减仓',
            'why': '20日已涨 %.0f%%，今日巨量（换手 %.0f%%）却不涨 = 滞涨' % (c20, to),
            'priority': 'mid',
        })

    # 去重 + 排序
    seen = set()
    uniq = []
    for x in out:
        k = x['when'] + x['action']
        if k in seen:
            continue
        seen.add(k)
        uniq.append(x)
    order = {'high': 0, 'mid': 1, 'low': 2}
    uniq.sort(key=lambda x: order.get(x['priority'], 9))
    return uniq[:6]


# ══════════════════════════════════════════════════════════════════
# 总入口
# ══════════════════════════════════════════════════════════════════
def build_plan(write_snapshot=True):
    t0 = time.time()
    d = load_data()
    if d.get('error'):
        return {'ok': False, 'error': d['error'], 'version': VERSION}

    snap = None
    if write_snapshot:
        try:
            n, dt = snapshot_today()
            snap = {'count': n, 'date': dt}
            d['hist'] = load_history(12)
        except Exception as e:
            snap = {'error': str(e)}

    sent = gate0_sentiment(d)
    ml = gate1_mainlines(d['zt'])
    cc_data = gate1_concepts(d)
    mwatch = momentum_watch()
    lifecycle = None
    try:
        import concepts as C_LIFE
        lifecycle = C_LIFE.concept_lifecycle(topn=12, window=6)
    except Exception:
        lifecycle = None
    lhb_flow = None
    try:
        import lhb as LHB_FLOW
        lhb_flow = LHB_FLOW.daily_flow_summary(topn=8)
    except Exception:
        lhb_flow = None
    leaders = gate2_leaders(d, ml)
    entries = gate3_entries(sent, leaders)

    # 硬否决（veto）不进可执行；软否决（veto_soft）可以进，但仓位砍半
    actionable = [x for x in entries
                  if x.get('entries') and (not x.get('veto') or x.get('veto_soft'))]
    # 软否决 → 仓位砍半
    for x in actionable:
        if x.get('veto_soft'):
            try:
                x['position'] = round((x.get('position') or 0) * 0.5, 3)
            except Exception:
                pass
    rejected = [x for x in entries if x.get('veto') and not x.get('veto_soft')]

    # 一句话结论
    if sent['position_max'] <= 0:
        verdict = '今日空仓：%s。空仓是最高胜率的操作。' % sent['stage']
    elif not actionable:
        verdict = '今日不出手：%s，但主线里没有符合买点的标的。宁缺勿滥。' % sent['stage']
    else:
        verdict = '%s，仓位≤%.0f%%，可执行 %d 只（见下）' % (
            sent['stage'], sent['position_max'] * 100, len(actionable))

    return {
        'ok': True, 'version': VERSION,
        'ts': d['ts'], 'date': d.get('date'),
        'elapsed_ms': int((time.time() - t0) * 1000),
        'verdict': verdict,
        'data_status': data_status(d.get('date')),
        'sentiment': sent,
        'mainlines': {
            'main': ml['main'], 'top8': ml['all'][:8],
            'excluded_count': ml['excluded_count'],
            'excluded_top': ml['excluded_top'],
        },
        'momentum': mwatch,
        'lifecycle': lifecycle,
        'lhb_flow': lhb_flow,
        'concepts': {
            'available': cc_data is not None,
            'main': (cc_data['main'] if cc_data else []),
            'top': ((cc_data['all'] or [])[:20] if cc_data else []),
            'total': (len(cc_data['all']) if cc_data else 0),
        },
        'leaders': leaders[:12],
        'entries': entries,
        'actionable': actionable,
        'rejected': rejected,
        'snapshot': snap,
    }


if __name__ == '__main__':
    import sys
    plan = build_plan(write_snapshot='--no-snapshot' not in sys.argv)
    print(json.dumps(plan, ensure_ascii=False, indent=1)[:6000])


# ══════════════════════════════════════════════════════════════════
# 个股诊断：给任意一只股票做「漏斗定位」
# ══════════════════════════════════════════════════════════════════
def _secid_of(code, quotes):
    q = quotes.get(code) or {}
    sid = q.get('secid')
    if sid:
        return sid
    c = str(code)
    if c.startswith(('60', '68', '9')):
        return '1.' + c
    return '0.' + c


def _kline_tech(code, quotes, n=90):
    """从 Redis K线算技术面：均线位置、量能、近期涨幅"""
    P = _P()
    out = {}
    try:
        sid = _secid_of(code, quotes)
        kl = P.kline_get(sid)
    except Exception:
        return out
    if not kl or len(kl) < 30:
        return out
    try:
        c = [float(b.get('c') or 0) for b in kl]
        v = [float(b.get('v') or b.get('volume') or 0) for b in kl]
    except Exception:
        return out
    if c[-1] <= 0:
        return out

    def ma(n):
        if len(c) < n:
            return None
        return sum(c[-n:]) / n

    for n in (5, 10, 20, 60):
        m = ma(n)
        if m:
            out['ma%d' % n] = round(m, 2)
            out['above_ma%d' % n] = bool(c[-1] > m)

    out['close'] = round(c[-1], 2)
    if len(c) > 5 and c[-6] > 0:
        out['chg_5d'] = round((c[-1] / c[-6] - 1) * 100, 2)
    if len(c) > 20 and c[-21] > 0:
        out['chg_20d'] = round((c[-1] / c[-21] - 1) * 100, 2)
    if len(v) >= 21:
        vma20 = sum(v[-21:-1]) / 20
        if vma20 > 0:
            out['vol_ratio_20'] = round(v[-1] / vma20, 2)
    # 近 30 日涨停次数（按 9.8% / 19.8% 近似）
    lim = 0.198 if str(code).startswith(('30', '68')) else 0.098
    lu = 0
    maxb = 0
    streak = 0
    for i in range(max(1, len(c) - 31), len(c)):
        if c[i - 1] <= 0:
            continue
        r = c[i] / c[i - 1] - 1
        if r >= lim - 0.003:
            lu += 1
            streak += 1
            maxb = max(maxb, streak)
        else:
            streak = 0
    out['limit_up_30d'] = lu
    out['max_streak_30d'] = maxb
    return out


def analyze_stock(code, d=None):
    """单只股票诊断。code 可为 6 位代码或名称"""
    P = _P()
    if d is None:
        d = load_data()
    if d.get('error'):
        return {'ok': False, 'error': d['error']}

    zt, zb, quotes, hist = d['zt'], d['zb'], d['quotes'], d.get('hist') or {}
    code = str(code or '').strip()
    if not code:
        return {'ok': False, 'error': '缺少 code'}

    # 支持按名称搜（6 位以下且非纯数字时按名称匹配）
    if not (code.isdigit() and len(code) == 6):
        hit = None
        for x in zt:
            if code in str(x.get('name') or ''):
                hit = x.get('code')
                break
        if not hit:
            for cd, q in quotes.items():
                if code in str(q.get('name') or ''):
                    hit = cd
                    break
        if not hit:
            return {'ok': False, 'error': '未找到股票：%s' % code}
        code = str(hit)

    q = quotes.get(code) or {}
    zt_item = next((x for x in zt if str(x.get('code')) == code), None)
    zb_item = next((x for x in zb if str(x.get('code')) == code), None)

    # 代码必须真实存在：既不在行情快照、也不在涨停/炸板池 → 报错
    # （否则 999999 这种假代码会返回一个「未涨停」的正常结构，误导用户）
    if not q and not zt_item and not zb_item:
        return {'ok': False, 'error': '未找到股票：%s（不在行情快照/涨停池/炸板池中）' % code}

    name = q.get('name') or (zt_item or {}).get('name') or (zb_item or {}).get('name') or code

    # ── 板块定位 ──
    ind = (zt_item or {}).get('industry') or d['industry'].get(code) or '未分类'
    by_ind = {}
    for x in zt:
        by_ind.setdefault(x.get('industry') or '未分类', []).append(x)
    sector = by_ind.get(ind) or []
    sector_zt = len(sector)
    sector_max = max((_i(a.get('limitCount'), 1) for a in sector), default=0)
    sector_lian = sum(1 for a in sector if _i(a.get('limitCount'), 1) >= 2)
    is_main = sector_zt >= 5 and sector_lian >= 1

    # 板块内排名（按连板 + 封单）
    rank_in_sector = None
    if zt_item and sector:
        ordered = sorted(sector, key=lambda a: (-_i(a.get('limitCount'), 1), -_f(a.get('seal'))))
        for i, a in enumerate(ordered):
            if str(a.get('code')) == code:
                rank_in_sector = i + 1
                break

    # ── 涨停信息 ──
    limits = {'is_zt': bool(zt_item), 'is_zb': bool(zb_item)}
    if zt_item:
        fm = first_seal_minutes(zt_item.get('firstTime'))
        limits.update({
            'limit_count': _i(zt_item.get('limitCount'), 1),
            'seal': round(_f(zt_item.get('seal')) / 1e8, 2),
            'seal_ratio': _f(zt_item.get('sealRatio')),
            'first_min': fm,
            'first_time_text': ('集合竞价' if fm <= 0.5 else '%d分' % fm),
            'break_count': _i(zt_item.get('breakCount')),
        })
    if zb_item:
        limits['zb_break_count'] = _i(zb_item.get('breakCount'))

    # ── 趋势强度 + 异动风险（必须先算，角色判定要用）──
    mom, abn, mom_rank, mab = None, None, None, {}
    try:
        import momentum as MOM
        mom = MOM.get_one(code)
        if mom:
            abn = mom.get('abn')
            mab = abn or {}
            store = MOM.load_momentum()
            ranked = sorted(
                [r for r in store.values() if _f(r.get('chg20'), -999) >= 10],
                key=lambda r: -_f(r.get('score')))
            for i, r in enumerate(ranked):
                if r.get('code') == code:
                    mom_rank = i + 1
                    break
    except Exception:
        pass

    # ── 分时分析（主力行为：日K看不到的过程）──
    intra = None
    try:
        import intraday as INTRA
        intra = INTRA.analyze_intraday(code, q)
        if intra:
            intra.pop('bars', None)      # 分时明细另开接口，这里只留分析结论
    except Exception:
        intra = None

    # ── 对子顶（市场说法，无统计依据，仅情绪参考）──
    duizi = None
    try:
        import patterns as PAT
        kl2 = _P().kline_get(_secid_of(code, quotes))
        if kl2:
            duizi = PAT.check_today_high(kl2)
            if not duizi:
                dr = PAT.scan_duizi(kl2, 10)
                if dr.get('recent'):
                    duizi = {'price': dr['recent']['price'], 'level': dr['recent']['level'],
                             'desc': '近期' + dr['recent']['desc'],
                             'when': dr['recent']['t'],
                             'note': '无统计依据，仅情绪参考'}
    except Exception:
        duizi = None

    # ── 龙虎榜席位（T+1 数据：说明昨天买这只票的是谁）──
    lhb_data = None
    lhb_an = None
    try:
        import lhb as LHB
        lhb_data = LHB.get_stock_lhb(code)
        lhb_an = LHB.analyze_lhb(code)      # 多日：机构/游资连续买卖
    except Exception:
        lhb_an = None

    # ── 强度 / 可买性 / 买点 ──
    strength, parts, tradeable, trade_note, entries, veto = None, {}, None, '', [], None
    if zt_item:
        lc = limits['limit_count']
        seal_ratio = limits['seal_ratio']
        fm = limits['first_min']
        bc = limits['break_count']
        ind_cnt = sector_zt
        to = q.get('turnover')
        to = float(to) if to is not None else None

        s = 0.0
        s += lc * 3.0
        s += min(seal_ratio, 15) * 1.5
        s += (1 - fm / 240.0) * 2.0
        s -= bc * 2.0
        s += min(ind_cnt, 40) * 0.2
        pen = []
        if to is not None:
            if to < 5:
                s -= 1.0; pen.append('缩量')
            elif to > 60:
                s -= 3.0; pen.append('死亡换手')
        strength = round(s, 2)
        parts = {
            '连板贡献': round(lc * 3.0, 1),
            '封单贡献': round(min(seal_ratio, 15) * 1.5, 1),
            '早封贡献': round((1 - fm / 240.0) * 2.0, 1),
            '开板扣分': round(-bc * 2.0, 1),
            '板块带动': round(min(ind_cnt, 40) * 0.2, 1),
            '换手调整': round(s - (lc * 3.0 + min(seal_ratio, 15) * 1.5 + (1 - fm / 240.0) * 2.0 - bc * 2.0 + min(ind_cnt, 40) * 0.2), 1),
        }
        tradeable, trade_note = tradeable_score(zt_item, q)

        # 复用 gate3 的买点规则
        fake = [{
            'code': code, 'name': name, 'industry': ind, 'limit_count': lc,
            'seal': limits['seal'], 'seal_ratio': seal_ratio,
            'first_time': zt_item.get('firstTime'), 'first_min': fm,
            'break_count': bc, 'ind_zt': ind_cnt, 'turnover': to,
            'strength': strength, 'tradeable': tradeable, 'trade_note': trade_note,
            'price': q.get('price') or round(_f(zt_item.get('price')) / 1000.0, 2),
            'penalty': pen,
            # ⚠️ 必须带上异动字段，否则 gate3 的「严重异动否决」在这里失效
            'abn_level': (mab or {}).get('level') or 'safe',
            'abn_event': (mab or {}).get('event_count'),
            'abn_limit': (mab or {}).get('event_limit'),
            'abn_stop_risk': bool((mab or {}).get('stop_risk')),
            'abn_facts': (mab or {}).get('facts') or [],
            'abn_forward': (mab or {}).get('forward') or [],
        }]
        sent = gate0_sentiment(d)
        res = gate3_entries(sent, fake)
        if res:
            veto = res[0].get('veto')
            entries = res[0].get('entries') or []
            strength = res[0]['strength']

    # ── 角色判定（打板线 + 趋势线，两条腿）──
    c20 = _f((mom or {}).get('chg20'), 0)
    c5 = _f((mom or {}).get('chg5'), 0)
    mom_score = _f((mom or {}).get('score'), 0)

    if zt_item:
        lc = limits['limit_count']
        if not is_main:
            role = '杂毛（板块无效应）'
        elif rank_in_sector == 1 and lc >= 2:
            role = '打板龙头'
        elif lc >= 3:
            role = '高位连板'
        elif rank_in_sector and rank_in_sector <= 3:
            role = '板块前排（二龙头候选）'
        elif lc == 1:
            role = '首板跟风'
        else:
            role = '跟风'
        # 同时是趋势龙的，标注出来
        if c20 >= 50 and mom_score >= 60:
            role += ' · 兼趋势龙头'
    elif zb_item:
        role = '炸板股（分歧）'
    elif c20 >= 50 or (mom_score >= 80 and c20 >= 30):
        # ⭐ 不涨停但持续大涨 —— 但要看今天分时是"护盘"还是"出货"
        intra_bad = bool(intra and intra.get('level') == 'bad')
        intra_beh = (intra or {}).get('behavior') or ''
        if intra_bad and ('出货' in intra_beh or '空方' in intra_beh):
            # 高位 + 今天在出货 → 不是龙头，是要跑的票
            role = '高位出货中'
        elif intra_bad:
            role = '高位走弱'
        else:
            role = '趋势龙头（主升浪）'
            # 机构连续净买的，标注资金性质
            if lhb_an and lhb_an.get('inst_streak', 0) >= 2:
                role += ' · 机构连续%d日买入' % lhb_an['inst_streak']
    elif c20 >= 20:
        role = '趋势股（中等强度）'
    elif mom_score >= 50:
        role = '偏强势'
    else:
        role = '非热点（既没涨停也没趋势）'

    # ── 技术面 ──
    tech = _kline_tech(code, quotes)

    # ── 历史 ──
    hist_cnt, hist_max = 0, 0
    for dt, mp in hist.items():
        if mp.get(code):
            hist_cnt += 1
            hist_max = max(hist_max, mp[code])

    # ── 结论 ──
    abn_level = (abn or {}).get('level') or 'safe'
    intra_bad = bool(intra and intra.get('level') == 'bad')
    intra_beh = (intra or {}).get('behavior') or ''

    if veto:
        verdict, level = '不做：%s' % veto, 'bad'
    elif intra_bad and ('出货' in intra_beh or '空方' in intra_beh or '开盘集中抛压' in intra_beh):
        # 分时确认出货 → 优先级高于一切（异动、趋势都得让路）
        verdict, level = '回避：%s。分时形态：%s' % (
            intra_beh, '、'.join(intra.get('patterns') or [])[:40]), 'bad'
    elif abn_level == 'triggered':
        verdict, level = '风险：%s。触发后易回调，不追高' % \
            (((abn or {}).get('forward') or (abn or {}).get('facts') or ['已触发异动'])[0]), 'bad'
    elif entries:
        verdict, level = '可做：%s' % entries[0]['type'], 'good'
    elif abn_level == 'near':
        verdict, level = '观察：%s。' % \
            (((abn or {}).get('forward') or ['临近异动阈值'])[0]), 'wait'
    elif zt_item and not is_main:
        verdict, level = '不做：所属板块涨停仅%d家，没有板块效应，属杂毛' % sector_zt, 'bad'
    elif zt_item and limits['limit_count'] == 1:
        verdict, level = '观察：首板不构成龙头（赵老哥：一板看不出个毛），等二板确认', 'wait'
    elif zt_item:
        verdict, level = '观察：强度够但暂无买点，等信号', 'wait'
    elif zb_item:
        verdict, level = '观察：今日炸板，若明日弱转强可关注', 'wait'
    elif c20 >= 50:
        verdict, level = '趋势股：近20日 %+.0f%%，非涨停路线，只能回踩低吸不能追高' % c20, 'wait'
    elif c20 >= 20:
        verdict, level = '偏强：近20日 %+.0f%%，但不在当前主线核心，观察' % c20, 'wait'
    else:
        verdict, level = '非热点：既没涨停也不在趋势里，不在短线射程内', 'info'


    # ── 所属概念（含每个概念当日强度）──
    my_concepts = []
    try:
        cc_main = gate1_concepts(d, min_zt=3)
        if cc_main:
            ranked = {r['name']: r for r in cc_main['all']}
            for c in concepts_of(code, cc_main):
                r = ranked.get(c['name'])
                my_concepts.append({
                    'name': c['name'],
                    'n_member': c['n_member'],
                    'n_zt': r['n_zt'] if r else 0,
                    'ratio': r['ratio'] if r else 0.0,
                    'rank': r['rank'] if r else None,
                    'max_board': r['max_board'] if r else 0,
                    'is_hot': bool(r and (r['rank'] <= 15 or r['ratio'] >= 20.0)),
                })
            my_concepts.sort(key=lambda x: (not x['is_hot'], x['rank'] or 9999))
    except Exception:
        pass

    # ⚠️ 重要：区分「已发生的事实」和「前瞻性的风险」
    #   旧版把「主力今天在卡异动」当风险提示 —— 那是已经发生的事，不是风险。
    #   风险必须是"明天可能发生什么"。
    facts = []      # 已发生 / 当前状态
    risks = []      # 前瞻性风险（会影响明天怎么操作）

    if limits.get('seal_ratio') is not None and limits['seal_ratio'] < 0.5:
        risks.append('封单占流通仅%.2f%%，封板很不坚决，容易开板' % limits['seal_ratio'])
    if limits.get('break_count', 0) >= 2:
        risks.append('今日开板%d次，分歧较大' % limits['break_count'])
    to = q.get('turnover')
    if to is not None and float(to) > 60:
        risks.append('换手%.0f%%，死亡换手，接盘风险大' % float(to))
    if limits.get('first_min') and limits['first_min'] > 120:
        risks.append('尾盘才封板（%s），资金意愿弱' % limits['first_time_text'])
    if not is_main and zt_item:
        risks.append('板块仅%d家涨停，缺乏接力资金' % sector_zt)
    if zb_item:
        risks.append('今日炸板 %d 次，封板失败说明抛压重' % _i(zb_item.get('breakCount')))
    if tech.get('chg_5d') is not None and tech['chg_5d'] > 30:
        risks.append('近5日已涨%.0f%%。【回测】高位涨停反而更强（20日涨幅60%%+ 次日+2.35%%、胜率61%%），但回撤更深，仓位别重' % tech['chg_5d'])
    # 异动：把「已发生」放 facts，把「前瞻」放 risks
    if abn:
        # 新版 abnormal 已经把「今日事实」和「明日预测」彻底分开：
        #   abn['facts']   = 今日已发生的（历史事实）
        #   abn['forward'] = 明日会怎样（滚动窗口预测）
        for f in (abn.get('facts') or []):
            facts.append(f)
        for f in (abn.get('forward') or []):
            risks.insert(len(risks), f) if False else risks.append(f)
        if abn.get('level') == 'super' and not any('停牌' in x for x in risks):
            risks.insert(0, '已处严重异常波动区间，随时可能被要求停牌核查')
    if intra and intra.get('level') == 'bad':
        _id = (intra.get('date') or '')
        if _id and len(str(_id)) == 8:
            _id = '%s-%s-%s' % (str(_id)[:4], str(_id)[4:6], str(_id)[6:8])
        risks.insert(0, '%s 分时显示%s，下一交易日低开风险大' % (
            _id or '上一个交易日', intra.get('behavior', '弱势')))

    sent = gate0_sentiment(d)
    return {
        'ok': True,
        'code': code, 'name': name,
        'price': q.get('price'), 'change_pct': q.get('chg'),
        'turnover': q.get('turnover'), 'vol_ratio': q.get('vol_ratio'),
        'amount': round((q.get('amount') or 0) / 1e8, 2),
        'role': role, 'role_level': level,
        'sentiment': {'stage': sent['stage'], 'position_max': sent['position_max']},
        'limits': limits,
        'sector': {'industry': ind, 'is_main': is_main, 'n_zt': sector_zt,
                   'max_board': sector_max, 'n_lian': sector_lian,
                   'rank_in_sector': rank_in_sector},
        'strength': strength, 'strength_parts': parts,
        'tradeable': tradeable, 'trade_note': trade_note,
        'entries': entries, 'veto': veto,
        'technical': tech,
        'momentum': None if not mom else {
            'chg5': mom.get('chg5'),
            'chg10': mom.get('chg10'),
            'chg20': mom.get('chg20'),
            'amt': mom.get('amt'),
            'turnover': mom.get('turnover'),
            'vol_ratio': mom.get('vol_ratio'),
            'score': mom.get('score'),
            'market_rank': mom_rank,
        },
        'abnormal': abn,
        'intraday': intra,
        'duizi': duizi,
        'facts': facts,
        'data_date': d.get('date'),
        'data_date_note': ('数据为 %s（最近一个交易日）收盘后。'
                           '「今日」指该交易日，「明日」指其后一个交易日'
                           % d.get('date')),
        'sell_plan': build_sell_plan(zt_item, zb_item, q, abn, intra, mom, sector_zt),
        'concepts': my_concepts,
        'lhb': lhb_data,
        'lhb_analysis': None if not lhb_an else {
            'days': lhb_an['days'],
            'inst_net': lhb_an['inst_net'],
            'hot_net': lhb_an['hot_net'],
            'retail_net': lhb_an['retail_net'],
            'inst_streak': lhb_an['inst_streak'],
            'hot_streak': lhb_an['hot_streak'],
            'verdict': lhb_an['verdict'],
        },
        'history': {'appearances': hist_cnt, 'max_board': hist_max},
        'verdict': verdict,
        'risks': risks,
        'date': d.get('date'),
    }


# ══════════════════════════════════════════════════════════════════
# 持仓管理：买什么已经有了，这里解决「买了之后怎么拿、什么时候走」
#
# 纪律来自公开游资打法（陈小群/养家），按优先级判定：
#   1 单笔亏损 > 5%           -> 无条件止损（铁律）
#   2 跌破 5 日线             -> 走
#   3 今日炸板                -> 减仓
#   4 板块不再是主线          -> 减仓
#   5 高位爆量 / 开板过多     -> 分批离场
#   6 持有 >=2 日且涨幅 < 3%  -> 买入2日未达预期，平仓
#   7 否则                    -> 继续持有
# ══════════════════════════════════════════════════════════════════
def _db():
    P = _P()
    import sqlite3
    return sqlite3.connect(P.DB, timeout=15)


def init_holdings():
    with _db() as c:
        c.execute(
            "CREATE TABLE IF NOT EXISTS pb_holdings ("
            " id INTEGER PRIMARY KEY AUTOINCREMENT,"
            " code TEXT NOT NULL, name TEXT, cost REAL NOT NULL,"
            " shares INTEGER NOT NULL DEFAULT 0,"
            " buy_date TEXT, note TEXT, created TEXT,"
            " sold INTEGER NOT NULL DEFAULT 0,"
            " sell_price REAL, sell_date TEXT)")


def _qname(code):
    P = _P()
    try:
        for k, v in P._REDIS.hgetall('sm:quotes').items():
            kk = k.decode() if isinstance(k, bytes) else k
            if kk == str(code):
                return (json.loads(v).get('name') or str(code))
    except Exception:
        pass
    return str(code)


def add_holding(code, cost, shares=0, buy_date=None, note=''):
    """加一笔持仓。shares 可为 0（只记成本不记数量，用于跟踪）"""
    init_holdings()
    code = str(code).strip()
    try:
        cost = float(cost)
    except Exception:
        return {'ok': False, 'error': '成本价不是数字'}
    if cost <= 0:
        return {'ok': False, 'error': '成本价必须 > 0'}
    name = _qname(code)
    bd = buy_date or datetime.now().strftime('%Y-%m-%d')
    with _db() as c:
        cur = c.execute(
            "INSERT INTO pb_holdings (code,name,cost,shares,buy_date,note,created,sold)"
            " VALUES (?,?,?,?,?,?,?,0)",
            (code, name, cost, int(shares or 0), bd, note,
             datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
        return {'ok': True, 'id': cur.lastrowid, 'code': code, 'name': name,
                'cost': cost, 'shares': int(shares or 0), 'buy_date': bd}


def list_holdings(include_sold=False):
    init_holdings()
    with _db() as c:
        sql = ("SELECT id,code,name,cost,shares,buy_date,note,created,sold,sell_price,sell_date"
               " FROM pb_holdings " + ("" if include_sold else "WHERE sold=0 ") + "ORDER BY id DESC")
        rows = c.execute(sql).fetchall()
    keys = ('id', 'code', 'name', 'cost', 'shares', 'buy_date', 'note',
            'created', 'sold', 'sell_price', 'sell_date')
    return [dict(zip(keys, r)) for r in rows]


def sell_holding(hid, price=None, sell_date=None):
    init_holdings()
    with _db() as c:
        row = c.execute("SELECT code,name,cost,shares FROM pb_holdings WHERE id=?",
                        (hid,)).fetchone()
        if not row:
            return {'ok': False, 'error': '持仓不存在'}
        code, name, cost, shares = row
        px = None
        if price not in (None, ''):
            try:
                px = float(price)
            except Exception:
                px = None
        if px is None:
            q = {}
            try:
                P = _P()
                for k, v in P._REDIS.hgetall('sm:quotes').items():
                    kk = k.decode() if isinstance(k, bytes) else k
                    if kk == code:
                        q = json.loads(v)
                        break
            except Exception:
                pass
            v = q.get('price')
            px = float(v) if v else None
        sd = sell_date or datetime.now().strftime('%Y-%m-%d')
        c.execute("UPDATE pb_holdings SET sold=1, sell_price=?, sell_date=? WHERE id=?",
                  (px, sd, hid))
    pnl = round((px / cost - 1) * 100, 2) if (px and cost and cost > 0) else None
    return {'ok': True, 'id': hid, 'name': name, 'sell_price': px,
            'sell_date': sd, 'pnl_pct': pnl}


def list_trades(limit=100):
    """已平仓交易列表（卖出记录 + 盈亏）"""
    init_holdings()
    with _db() as c:
        rows = c.execute(
            "SELECT id, code, name, cost, shares, buy_date, sell_price, sell_date, note"
            " FROM pb_holdings WHERE sold=1 ORDER BY sell_date DESC, id DESC LIMIT ?",
            (int(limit),)).fetchall()
    out = []
    for r in rows:
        hid, code, name, cost, shares, bd, sp, sd, note = r
        pnl_pct = None
        pnl_amt = None
        days = None
        try:
            if sp and cost and cost > 0:
                pnl_pct = round((float(sp) / cost - 1) * 100, 2)
                if shares:
                    pnl_amt = round((float(sp) - cost) * shares, 2)
        except Exception:
            pass
        try:
            if bd and sd:
                from datetime import datetime as _dt
                d1 = _dt.strptime(str(bd)[:10], '%Y-%m-%d')
                d2 = _dt.strptime(str(sd)[:10], '%Y-%m-%d')
                days = (d2 - d1).days
        except Exception:
            pass
        out.append({
            'id': hid, 'code': code, 'name': name,
            'cost': cost, 'shares': shares or 0,
            'sell_price': sp, 'buy_date': bd, 'sell_date': sd,
            'pnl_pct': pnl_pct, 'pnl_amount': pnl_amt,
            'days_held': days, 'note': note or '',
        })
    return out


def trade_stats(limit=500):
    """复盘统计：这套方法到底行不行，用数字说话"""
    trades = list_trades(limit)
    closed = [t for t in trades if t.get('pnl_pct') is not None]
    if not closed:
        return {
            'ok': True, 'count': 0, 'win_rate': None, 'total_pnl': None,
            'avg_win': None, 'avg_loss': None, 'profit_factor': None,
            'avg_days': None, 'best': None, 'worst': None,
            'note': '还没有已平仓的交易。卖出持仓后会在这里统计胜率。',
        }
    pnls = [t['pnl_pct'] for t in closed]
    wins = [x for x in pnls if x > 0]
    losses = [x for x in pnls if x <= 0]
    amts = [t['pnl_amount'] for t in closed if t.get('pnl_amount') is not None]
    days = [t['days_held'] for t in closed if t.get('days_held') is not None]
    pf = None
    if losses:
        sw = sum(wins) if wins else 0
        sl = abs(sum(losses))
        pf = round(sw / sl, 2) if sl > 0 else None
    # 连续亏损（心理承受力指标）
    streak = 0
    max_streak = 0
    for x in pnls:
        if x <= 0:
            streak += 1
            max_streak = max(max_streak, streak)
        else:
            streak = 0
    best = max(closed, key=lambda t: t['pnl_pct'])
    worst = min(closed, key=lambda t: t['pnl_pct'])
    return {
        'ok': True,
        'count': len(closed),
        'win_rate': round(len(wins) / len(closed) * 100, 1),
        'win_count': len(wins),
        'loss_count': len(losses),
        'total_pnl': round(sum(amts), 2) if amts else None,
        'avg_pnl': round(sum(pnls) / len(pnls), 2),
        'avg_win': round(sum(wins) / len(wins), 2) if wins else None,
        'avg_loss': round(sum(losses) / len(losses), 2) if losses else None,
        'profit_factor': pf,
        'avg_days': round(sum(days) / len(days), 1) if days else None,
        'max_loss_streak': max_streak,
        'best': {'name': best['name'], 'code': best['code'], 'pnl_pct': best['pnl_pct']},
        'worst': {'name': worst['name'], 'code': worst['code'], 'pnl_pct': worst['pnl_pct']},
        'note': '',
    }


def holding_groups(d=None):
    """按代码合并持仓（同一只票买多次 → 加权平均成本）

    前端显示合并后的仓位，点开看每笔明细。
    """
    resp = list_holdings(include_sold=False)
    # list_holdings 返回的是 list（不是 dict），兼容两种情况
    if isinstance(resp, dict):
        items = resp.get('holdings') or []
    else:
        items = resp or []
    g = {}
    for h in items:
        code = h.get('code')
        if not code:
            continue
        x = g.get(code)
        shares = h.get('shares') or 0
        cost = h.get('cost') or 0
        price = h.get('price') or cost
        if x is None:
            g[code] = {
                'code': code, 'name': h.get('name'), 'lots': 1,
                'shares': shares, 'cost_sum': cost * shares,
                'cost_avg': cost, 'price': price,
                'pnl_pct': h.get('pnl_pct'), 'level': h.get('level'),
                'action': h.get('action'), 'industry': h.get('industry'),
                'limit_count': h.get('limit_count'), 'is_main': h.get('is_main'),
                'reasons': list(h.get('reasons') or [])[:2],
                'ids': [h.get('id')],
                'latest_id': h.get('id'),
                'latest_buy_date': h.get('buy_date'),
                'first_buy_date': h.get('buy_date'),
            }
        else:
            x['lots'] += 1
            # 加权平均成本（无股数的按等权计入）
            if shares and x['shares']:
                x['cost_sum'] += cost * shares
                x['shares'] += shares
                x['cost_avg'] = round(x['cost_sum'] / x['shares'], 3)
            else:
                x['cost_avg'] = round((x['cost_avg'] * x['lots'] + cost) / (x['lots'] + 1), 3)
            x['price'] = price
            x['ids'].append(h.get('id'))
            x['latest_id'] = h.get('id')  # 后插入的是更新的
            x['latest_buy_date'] = h.get('buy_date')
    # 补现价（list_holdings 只给成本，没有现价）
    try:
        P = _P()
        quotes = {}
        for k, v in P._REDIS.hgetall('sm:quotes').items():
            kk = k.decode() if isinstance(k, bytes) else k
            try:
                quotes[kk] = json.loads(v.decode() if isinstance(v, bytes) else v)
            except Exception:
                pass
        for code, x in g.items():
            q = quotes.get(code)
            if q and q.get('price'):
                try:
                    x['price'] = float(q['price'])
                except Exception:
                    pass
    except Exception:
        pass

    out = []
    for x in g.values():
        cost_avg = x.get('cost_avg') or 0
        price = x.get('price') or cost_avg
        pnl = round((price / cost_avg - 1) * 100, 2) if cost_avg > 0 else None
        amt = round((price - cost_avg) * (x.get('shares') or 0), 2) if (cost_avg > 0 and x.get('shares')) else None
        out.append({
            'code': x['code'], 'name': x['name'], 'lots': x['lots'],
            'shares': x.get('shares') or 0, 'cost': round(cost_avg, 3),
            'price': price, 'pnl_pct': pnl, 'pnl_amount': amt,
            'level': x.get('level'), 'action': x.get('action'),
            'industry': x.get('industry'),
            'limit_count': x.get('limit_count'), 'is_main': x.get('is_main'),
            'reasons': x.get('reasons') or [],
            'ids': x.get('ids') or [],
            'latest_id': x.get('latest_id'),
            'buy_date': x.get('first_buy_date'),
        })
    out.sort(key=lambda y: -(y.get('pnl_amount') or 0))
    return out


def delete_holding(hid):
    init_holdings()
    with _db() as c:
        c.execute("DELETE FROM pb_holdings WHERE id=?", (hid,))
    return {'ok': True, 'id': hid}


def _days_between(d0):
    try:
        a = datetime.strptime(str(d0)[:10], '%Y-%m-%d')
        return max(0, (datetime.now() - a).days)
    except Exception:
        return 0


def analyze_holding(h, d, sent, zt_map, zb_map, by_ind):
    """单笔持仓的纪律诊断"""
    code = str(h['code'])
    try:
        cost = float(h['cost'] or 0)
    except Exception:
        cost = 0.0
    q = (d.get('quotes') or {}).get(code) or {}
    px = q.get('price')
    pnl = round((float(px) / cost - 1) * 100, 2) if (px and cost > 0) else None
    days = _days_between(h.get('buy_date')) if h.get('buy_date') else 0

    tech = _kline_tech(code, d.get('quotes') or {})
    zt = zt_map.get(code)
    zb = zb_map.get(code)
    ind = (zt or {}).get('industry') or (d.get('industry') or {}).get(code) or '未分类'
    sector = by_ind.get(ind) or []
    sector_zt = len(sector)
    sector_lian = sum(1 for a in sector if _i(a.get('limitCount'), 1) >= 2)
    is_main = (sector_zt >= 5 and sector_lian >= 1)

    reasons = []
    action, level = '继续持有', 'good'

    if pnl is not None and pnl <= -5:
        action, level = '止损', 'bad'
        reasons.append('亏损 %.1f%%，触发 -5%% 铁律，无条件止损' % pnl)
    elif tech.get('ma5') and tech.get('close') and tech['close'] < tech['ma5']:
        action, level = '止损', 'bad'
        reasons.append('收盘 %.2f 跌破5日线 %.2f' % (tech['close'], tech['ma5']))
    elif zb:
        action, level = '减仓', 'warn'
        reasons.append('今日炸板 %d 次，封板失败' % _i(zb.get('breakCount')))
    elif zt and not is_main:
        action, level = '减仓', 'warn'
        reasons.append('所属板块「%s」今日仅 %d 家涨停，已无板块效应' % (ind, sector_zt))
    elif zt:
        lc = _i(zt.get('limitCount'), 1)
        bc = _i(zt.get('breakCount'))
        to = q.get('turnover')
        if bc >= 3:
            action, level = '减仓', 'warn'
            reasons.append('今日开板 %d 次，分歧巨大' % bc)
        elif to is not None and float(to) > 45:
            action, level = '分批止盈', 'warn'
            reasons.append('换手 %.0f%%，高位爆量，分批离场' % float(to))
        else:
            reasons.append('%d 板，封板正常' % lc)
    elif days >= 2 and pnl is not None and pnl < 3:
        action, level = '平仓', 'warn'
        reasons.append('持有 %d 日仅 %+.1f%%，不达预期（铁律：2 日不达预期就走）' % (days, pnl))
    else:
        if tech.get('above_ma5'):
            reasons.append('未涨停但仍在 5 日线上方，趋势未破')
        else:
            action, level = '减仓', 'warn'
            reasons.append('已跌出涨停池且跌破 5 日线')

    if zt:
        reasons.append('仍在涨停池：%d 板，封单占比 %.2f%%' % (
            _i(zt.get('limitCount'), 1), _f(zt.get('sealRatio'))))
    if pnl is not None:
        reasons.append('当前浮盈亏 %+.2f%%，持有 %d 天' % (pnl, days))

    sh = h.get('shares') or 0
    return {
        'id': h['id'], 'code': code, 'name': h.get('name') or code,
        'cost': cost, 'shares': sh,
        'price': px, 'pnl_pct': pnl,
        'pnl_amount': round((float(px) - cost) * sh, 2) if (px and sh) else None,
        'days_held': days, 'buy_date': h.get('buy_date'),
        'industry': ind, 'is_main': is_main, 'sector_zt': sector_zt,
        'limit_count': _i(zt.get('limitCount'), 1) if zt else None,
        'in_zt_pool': bool(zt), 'is_zb': bool(zb),
        'action': action, 'level': level, 'reasons': reasons,
        'stop_price': round(cost * 0.95, 2) if cost else None,
        'above_ma5': tech.get('above_ma5'), 'ma5': tech.get('ma5'),
        'note': h.get('note') or '',
    }


def holdings_plan(include_analysis=True, d=None):
    """持仓作战计划：每只给动作 + 总体风险检查"""
    if d is None:
        d = load_data()
    if d.get('error'):
        return {'ok': False, 'error': d['error']}
    hs = list_holdings()
    if not hs:
        return {'ok': True, 'count': 0, 'holdings': [],
                'summary': None, 'message': '还没有持仓记录'}

    zt_map = {str(x.get('code')): x for x in d['zt']}
    zb_map = {str(x.get('code')): x for x in d['zb']}
    by_ind = {}
    for x in d['zt']:
        by_ind.setdefault(x.get('industry') or '未分类', []).append(x)

    sent = gate0_sentiment(d)
    items = [analyze_holding(h, d, sent, zt_map, zb_map, by_ind) for h in hs]

    total_cost = sum((x['cost'] or 0) * (x['shares'] or 0) for x in items if x.get('shares'))
    total_now = sum((x['price'] or x['cost'] or 0) * (x['shares'] or 0)
                    for x in items if x.get('shares'))
    total_pnl = round(total_now - total_cost, 2) if total_cost else None
    total_pnl_pct = round((total_now / total_cost - 1) * 100, 2) if total_cost else None

    by_action = {}
    for x in items:
        by_action.setdefault(x['action'], []).append(x['name'])

    conc = {}
    for x in items:
        conc[x['industry']] = conc.get(x['industry'], 0) + 1
    over = [k for k, v in conc.items() if v >= 3]

    warnings = []
    bad = [x for x in items if x['level'] == 'bad']
    if bad:
        warnings.append('有 %d 只触发止损铁律：%s' % (len(bad), '、'.join(x['name'] for x in bad)))
    if len(items) > 5:
        warnings.append('持仓 %d 只，超过短线建议的 5 只，分散注意力' % len(items))
    if over:
        warnings.append('板块集中：%s 各持 3 只以上，同涨同跌风险大' % '、'.join(over))
    if sent['position_max'] <= 0:
        warnings.append('当前情绪为「%s」，建议空仓，但你仍有 %d 只持仓' % (sent['stage'], len(items)))

    # 按代码合并（同一只票买多次 → 加权平均成本），避免显示成多条看着像 bug
    try:
        groups = holding_groups()
    except Exception as _e:
        groups = []
    return {
        'ok': True, 'count': len(items),
        'groups': groups,
        'date': d.get('date'), 'sentiment_stage': sent['stage'],
        'holdings': items if include_analysis else [],
        'summary': {
            'total_cost': round(total_cost, 2) if total_cost else None,
            'total_now': round(total_now, 2) if total_now else None,
            'total_pnl': total_pnl, 'total_pnl_pct': total_pnl_pct,
            'by_action': by_action, 'concentration': conc,
            'warnings': warnings,
        },
    }
