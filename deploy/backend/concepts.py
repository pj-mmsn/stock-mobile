# -*- coding: utf-8 -*-
"""概念题材引擎 concepts.py

## 为什么需要这个模块

A 股短线的钱是跟着「题材/概念」走的，不是跟着「行业」走的。
  - 行业 = 静态分类（这家公司做什么生意）→ 一年都不变
  - 概念 = 动态叙事（市场今天在炒什么故事）→ 每天在变

之前 playbook 用涨停池的 `hybk`（行业）判定主线，得到「半导体 64 家」，
但真实情况是「华为链 129 家、机器人 88 家、算力 54 家」——
同一批股票，行业切分把主线切碎了。

## 数据来源

东财 datacenter `RPT_F10_CORETHEME_BOARDTYPE`（全量 110,855 行 = 5,672 股 × 1,088 板块）

⚠️ `push2.eastmoney.com` 及所有变体在本服务器已 502/断连，
   所以拿不到「概念板块涨幅榜」，只能自己从成分股 + 涨停池现算。
   这反而更贴合打法：我们要的是「哪个概念在批量涨停」。

## 分类难点：1088 个板块里只有约 400 个是真概念

其余是：
  - 行业（128 个，已在 sm:industry）
  - **自我指涉**（昨日涨停 414 家、昨日首板 380 家 —— 涨停率 98%，是结果不是原因）
  - **筛选标签**（融资融券 3895 只、深股通 1897 只、机构重仓 1500 只）
  - **风格/市值**（小盘股、中盘股、高市净率、反转股）
  - **地域**（广东板块、江苏板块、长江三角）
  - **财务事件**（2026中报预增、连续亏损、破发股）

用「名称黑名单 + 结构性过滤」两层剔除。
"""
import json
import os
import time
from collections import defaultdict

VERSION = 'concepts-2026-11-30c'

# 本地缓存（概念成分股变动很慢，每周全量一次即可）
CACHE_FILE = '/var/lib/stock-mobile/concepts_cache.json'
CACHE_MAX_DAYS = 7
NEW_CODE_THRESHOLD = 20      # 缓存里缺失的新代码超过这么多 → 强制刷新

# ── 伪板块关键词（命中即剔除）──
FAKE_KW = [
    # 自我指涉：板块本身 = 当日涨停股集合，涨停率必然接近 100%
    '昨日', '今日', '最近', '连板', '涨停', '跌停', '一字', '首板',
    '多板', '热股', '人气', '强势', '超跌', '反转股', '新高', '新低',
    # 交易机制/标的
    '融资融券', '沪股通', '深股通', '港股通', '标的', '转债', '期权', '期货',
    '两融', '北向', '陆股通',
    # 指数成分
    '标准普尔', '标普', '富时', '罗素', 'MSCI', '创业板综', '上证50', '沪深300',
    '中证', '深证', '科创50', '茅指数', '宁组合', '上证180', '红利',
    # 风格/市值
    '小盘股', '中盘股', '大盘股', '微盘股', '低价股', '高价股',
    '高市净率', '低市净率', '高市盈率', '低市盈率', '高股息',
    '题材股', '权重股', '蓝筹', '核心资产', '成长股', '价值股', '白马',
    # 资金属性
    '机构重仓', '基金重仓', '基金减仓', '社保', 'QFII', '券商重仓', '险资',
    '国家队', '证金', '汇金', '举牌', '增持', '回购', '股权激励', '员工持股',
    # 财务/公司事件
    '预增', '预亏', '预盈', '预减', '首亏', '扭亏', '减亏', '业绩',
    '高送转', '送转', '分红', '解禁', '增发', '定增', '配股',
    '摘帽', 'ST', 'st', '风险警示', '退市',
    # 上市状态
    '次新', '新股', '破发', '壳资源',
    # 量价指标
    '振幅', '换手', '成交额', '成交量', '市盈率', '市净率',
    # 资金属性补充（实测漏网：保险重仓/信托重仓/私募重仓/北上重仓）
    '重仓', '轻仓', '减仓', '加仓', '新进', '退出', '增仓',
    # 风格补充（实测漏网：小盘成长/中盘成长/科技风格/价值风格）
    '成长', '价值', '风格', '混合', '平衡',
    # 财务补充（实测漏网：连续亏损/百元股）
    '亏损', '盈利', '百元股', '元股', '高价', '低价',
    # 指数补充（实测漏网：深成500）
    '深成', '上证', '中证', '成份股', '成分股', '北证', '创业成份',
    # 实测漏网：减持计划
    '减持', '增减持',
]

# ── 地名（用于识别「XX板块」是地域而非概念）──
PLACES = [
    '北京', '上海', '天津', '重庆', '河北', '山西', '辽宁', '吉林', '黑龙江',
    '江苏', '浙江', '安徽', '福建', '江西', '山东', '河南', '湖北', '湖南',
    '广东', '海南', '四川', '贵州', '云南', '陕西', '甘肃', '青海', '台湾',
    '内蒙古', '广西', '西藏', '宁夏', '新疆', '香港', '澳门', '深圳', '广州',
    '杭州', '南京', '武汉', '成都', '西安', '苏州', '无锡', '宁波', '厦门',
    '长三角', '珠三角', '京津冀', '粤港澳', '成渝', '长江三角', '环渤海',
    '雄安', '自贸区', '开发区', '高新区',
]


def _is_geo(name):
    """地域板块：'广东板块'、'江苏板块'、'长江三角' 等"""
    return any(p in name for p in PLACES) and ('板块' in name or len(name) <= 6)


def _is_fake(name):
    return any(k in name for k in FAKE_KW)


def classify(name, n_member, industry_names, geo_names=None):
    """板块分类 → '行业' | '地域' | '概念' | '伪板块'

    分类优先级（越靠前越可信）：
      1. 在 API `BOARD_TYPE="行业"` 返回的权威行业名单里 → 行业
      2. 在 API `BOARD_TYPE="板块"` 返回的权威地域名单里 → 地域
      3. 命中名称黑名单（昨日涨停/融资融券/新高...）       → 伪板块
      4. 成分 > 1500 或 < 4                               → 伪板块
      5. 其余                                             → 概念

    ⚠️ 早期版本只靠 sm:industry 的 128 个名字判行业，漏掉了
       「其他计算机设备」「底盘与发动机系统」等三级行业，它们被误判成概念。
       改用 API 自带过滤器拿全量行业名（约 200+ 个）后才彻底干净。
    """
    if name in industry_names:
        return '行业'
    if geo_names and name in geo_names:
        return '地域'
    if _is_fake(name):
        return '伪板块'
    if n_member > 1500 or n_member < 4:
        return '伪板块'
    return '概念'


# ══════════════════════════════════════════════════════════════
# 拉取与落库
# ══════════════════════════════════════════════════════════════
_BASE = ('https://datacenter-web.eastmoney.com/api/data/v1/get?'
         'reportName=RPT_F10_CORETHEME_BOARDTYPE&columns=ALL'
         '&pageNumber={}&pageSize=5000&source=WEB&client=WEB')


_FILTER_BASE = ('https://datacenter-web.eastmoney.com/api/data/v1/get?'
                'reportName=RPT_F10_CORETHEME_BOARDTYPE&columns=ALL'
                '&filter={}&pageNumber={}&pageSize=5000&source=WEB&client=WEB')

# 东财 RPT_F10_CORETHEME_BOARDTYPE 支持的两个 BOARD_TYPE 过滤值
# 实测：行业 → 16,983 行；板块(=地域) → 5,583 行
# 不支持「概念」过滤（返回 code=9201 参数错误），所以概念 = 全量 - 行业 - 地域
_FILTERS = {
    '行业': '(BOARD_TYPE%3D%22%E8%A1%8C%E4%B8%9A%22)',
    '地域': '(BOARD_TYPE%3D%22%E6%9D%BF%E5%9D%97%22)',
}


def fetch_board_names(kind, max_pages=6):
    """按 BOARD_TYPE 过滤，取该类下所有板块名"""
    import importlib
    P = importlib.import_module('predict_server')
    f = _FILTERS[kind]
    names = set()
    for page in range(1, max_pages + 1):
        try:
            d = P.fetch(_FILTER_BASE.format(f, page), retries=3, timeout=45)
        except Exception:
            break
        res = (d or {}).get('result') or {}
        rows = res.get('data') or []
        if not rows:
            break
        for r in rows:
            b = str(r.get('BOARD_NAME') or '')
            if b:
                names.add(b)
        pages = res.get('pages')
        if pages and page >= int(pages):
            break
        time.sleep(0.3)
    return names


def fetch_boards(max_pages=26):
    """拉取全量「股票 × 板块」映射 → {board: [codes]}"""
    import importlib
    P = importlib.import_module('predict_server')
    out = defaultdict(list)
    total = 0
    t0 = time.time()
    for page in range(1, max_pages + 1):
        d = P.fetch(_BASE.format(page), retries=3, timeout=45)
        res = (d or {}).get('result') or {}
        rows = res.get('data') or []
        if not rows:
            break
        total += len(rows)
        for r in rows:
            c = str(r.get('SECURITY_CODE') or '')
            b = str(r.get('BOARD_NAME') or '')
            if c and b:
                out[b].append(c)
        pages = res.get('pages')
        if pages and page >= int(pages):
            break
        time.sleep(0.35)
    return dict(out), total, time.time() - t0


def load_industry_names():
    """从 Redis 读已知行业名"""
    import importlib
    P = importlib.import_module('predict_server')
    names = set()
    try:
        for _k, v in P._REDIS.hgetall('sm:industry').items():
            names.add(v.decode() if isinstance(v, bytes) else v)
    except Exception:
        pass
    return names


def _load_cache():
    """读本地缓存 → (boards, saved_at)"""
    try:
        with open(CACHE_FILE, encoding='utf-8') as f:
            d = json.load(f)
        boards = d.get('boards') or {}
        saved = d.get('saved_at') or 0
        if boards:
            return boards, saved
    except Exception:
        pass
    return None, 0


def _save_cache(boards, stat_info=None):
    """写本地缓存"""
    try:
        os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
        tmp = CACHE_FILE + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump({
                'saved_at': time.time(),
                'saved_str': time.strftime('%Y-%m-%d %H:%M:%S'),
                'stat': stat_info or {},
                'boards': boards,
            }, f, ensure_ascii=False)
        os.replace(tmp, CACHE_FILE)
        return True
    except Exception as e:
        print('[CONCEPT] 缓存写入失败: %s' % e, flush=True)
        return False


def _cache_age_days(saved_at):
    if not saved_at:
        return 9999
    return (time.time() - saved_at) / 86400.0


def _missing_code_count(cached_boards):
    """缓存 vs 当前行情池，缺多少只新代码"""
    import importlib
    P = importlib.import_module('predict_server')
    try:
        live = set()
        for k in P._REDIS.hkeys('sm:quotes') or []:
            live.add(k.decode() if isinstance(k, bytes) else k)
            if len(live) >= 8000:
                break
        known = set()
        for codes in cached_boards.values():
            known.update(codes)
        return len(live - known)
    except Exception:
        return 0


def refresh_concepts(verbose=True, force=False):
    """全量刷新概念映射 → Redis

    写入：
      sm:concept_codes     hash  board  → JSON[code]       （仅概念类）
      sm:stock_concepts    hash  code   → JSON[board]      （仅概念类）
      sm:concept_meta      hash  board  → JSON{n_member}   （全部板块的规模，供诊断用）
    """
    import importlib
    P = importlib.import_module('predict_server')

    force = force if 'force' in dir() else False
    total, secs = 0, 0.0
    cached, cached_at = _load_cache()
    age = _cache_age_days(cached_at)
    use_cache = False

    if cached and not force:
        miss = _missing_code_count(cached)
        if age <= CACHE_MAX_DAYS and miss < NEW_CODE_THRESHOLD:
            use_cache = True
            boards = cached
            if verbose:
                print('[CONCEPT] 使用本地缓存（%.1f 天前保存，缺新代码 %d 只）'
                      % (age, miss), flush=True)
        elif verbose:
            print('[CONCEPT] 缓存过期/缺失过多（%.1f 天，缺 %d 只）→ 重新全量拉取'
                  % (age, miss), flush=True)

    if not use_cache:
        boards, total, secs = fetch_boards()
        _save_cache(boards, {'rows': total, 'boards': len(boards)})

    ind_names = load_industry_names()
    # 权威名单：API 自带过滤器
    api_industries = fetch_board_names('行业')
    api_geos = fetch_board_names('地域')
    ind_names = ind_names | api_industries
    if verbose:
        print('[CONCEPT] %s %d 行 / %d 板块 / %.0fs' % (
            '缓存' if use_cache else '拉取', total, len(boards), secs), flush=True)
        print('[CONCEPT] 权威名单: 行业 %d 个(API %d + Redis %d) / 地域 %d 个'
              % (len(ind_names), len(api_industries), len(load_industry_names()),
                 len(api_geos)), flush=True)

    concept_codes = {}
    meta = {}
    stock_concepts = defaultdict(list)
    stat = defaultdict(int)

    for board, codes in boards.items():
        n = len(codes)
        kind = classify(board, n, ind_names, api_geos)
        stat[kind] += 1
        meta[board] = {'n_member': n, 'kind': kind}
        if kind == '概念':
            concept_codes[board] = codes
            for c in codes:
                stock_concepts[c].append(board)

    if P._REDIS is not None:
        pipe = P._REDIS.pipeline()
        pipe.delete('sm:concept_codes', 'sm:stock_concepts', 'sm:concept_meta')
        if concept_codes:
            pipe.hset('sm:concept_codes', mapping={
                k: json.dumps(v) for k, v in concept_codes.items()})
        if stock_concepts:
            pipe.hset('sm:stock_concepts', mapping={
                k: json.dumps(v) for k, v in stock_concepts.items()})
        if meta:
            pipe.hset('sm:concept_meta', mapping={
                k: json.dumps(v) for k, v in meta.items()})
        pipe.execute()

    if verbose:
        print('[CONCEPT] 分类: 概念 %d / 行业 %d / 地域 %d / 伪板块 %d'
              % (stat.get('概念', 0), stat.get('行业', 0), stat.get('地域', 0),
                 stat.get('伪板块', 0)), flush=True)
        print('[CONCEPT] 落库: %d 个概念, %d 只股票有概念归属'
              % (len(concept_codes), len(stock_concepts)), flush=True)

    return {
        'concepts': len(concept_codes),
        'stocks': len(stock_concepts),
        'rows': total,
        'elapsed_s': round(secs, 1),
        'stat': dict(stat),
    }


# ══════════════════════════════════════════════════════════════
# 读取
# ══════════════════════════════════════════════════════════════
_CACHE = {'at': 0.0, 'data': None}
_CACHE_TTL = 300.0   # 概念映射每天只更新一次，5 分钟缓存足够


def load_concepts(use_cache=True):
    """读 Redis → (concept_codes, stock_concepts, meta)

    加进程内缓存：概念映射日更，但每个 /api/playbook 请求都会读，
    3 个 hgetall（457 + 5619 + 1088 条）每次 ~150ms，缓存后命中 0ms。
    gunicorn 2 worker 各自持有一份，最坏多占几 MB。
    """
    import importlib
    if use_cache and _CACHE['data'] is not None and (time.time() - _CACHE['at']) < _CACHE_TTL:
        return _CACHE['data']
    P = importlib.import_module('predict_server')
    cc, sc, meta = {}, {}, {}
    try:
        raw = P._REDIS.hgetall('sm:concept_codes') or {}
        for k, v in raw.items():
            kk = k.decode() if isinstance(k, bytes) else k
            vv = v.decode() if isinstance(v, bytes) else v
            cc[kk] = json.loads(vv)
    except Exception:
        pass
    try:
        raw = P._REDIS.hgetall('sm:stock_concepts') or {}
        for k, v in raw.items():
            kk = k.decode() if isinstance(k, bytes) else k
            vv = v.decode() if isinstance(v, bytes) else v
            sc[kk] = json.loads(vv)
    except Exception:
        pass
    try:
        raw = P._REDIS.hgetall('sm:concept_meta') or {}
        for k, v in raw.items():
            kk = k.decode() if isinstance(k, bytes) else k
            vv = v.decode() if isinstance(v, bytes) else v
            meta[kk] = json.loads(vv)
    except Exception:
        pass
    _CACHE['data'] = (cc, sc, meta)
    _CACHE['at'] = time.time()
    return cc, sc, meta


def stock_concept_list(code, stock_concepts, meta, limit=12):
    """某只股票所属概念（按成分规模升序 = 越细分越靠前）"""
    boards = stock_concepts.get(str(code)) or []
    rows = []
    for b in boards:
        m = meta.get(b) or {}
        rows.append({'name': b, 'n_member': m.get('n_member') or 0})
    rows.sort(key=lambda r: r['n_member'] or 9999)
    return rows[:limit]


# ══════════════════════════════════════════════════════════════
# 概念强度（当日）
# ══════════════════════════════════════════════════════════════
def concept_strength(zt_items, quotes=None, concept_codes=None, meta=None,
                     min_zt=3, min_ratio=2.0):
    """计算每个概念的当日涨停情况

    zt_items: 涨停池列表，元素需有 code / limitCount / seal
    返回按强度降序的列表。
    """
    if concept_codes is None:
        concept_codes, _sc, meta = load_concepts()
    if meta is None:
        meta = {}

    code_info = {}
    for x in zt_items:
        c = str(x.get('code') or '')
        if not c:
            continue
        code_info[c] = {
            'code': c,
            'name': x.get('name') or '',
            'lc': int(x.get('limitCount') or 1),
            'seal': float(x.get('seal') or 0),
            'seal_ratio': float(x.get('sealRatio') or 0),
            'first_time': x.get('firstTime'),
            'break_count': int(x.get('breakCount') or 0),
        }

    zt_codes = set(code_info)
    out = []
    for board, codes in concept_codes.items():
        m = meta.get(board) or {}
        n_member = m.get('n_member') or len(codes)
        if n_member < 4:
            continue
        hit = [c for c in codes if c in zt_codes]
        n_zt = len(hit)
        if n_zt < min_zt:
            continue
        ratio = n_zt / n_member * 100
        if ratio < min_ratio:
            continue

        infos = [code_info[c] for c in hit]
        n_lian = sum(1 for i in infos if i['lc'] >= 2)
        max_board = max((i['lc'] for i in infos), default=1)
        seal_sum = sum(i['seal'] for i in infos) / 1e8

        # 概念平均涨幅（用行情快照，可选）
        avg_chg = None
        if quotes:
            chs = []
            for c in codes:
                q = quotes.get(c) or {}
                v = q.get('chg')
                if v is None:
                    continue
                try:
                    chs.append(float(v))
                except Exception:
                    pass
            if chs:
                avg_chg = round(sum(chs) / len(chs), 2)

        # ── 强度评分：FACTOR_CALIBRATED（按因子回测校准，不再拍脑袋）──
        # 回测：2024-11~2026-11，35895 个「概念×日」观测，4359 只股票
        # 单因子 Spearman（vs 打板口径次日收益）：
        #   ratio 0.061（最强） > max_board 0.057 > n_lian 0.051 > n_zt 0.036（最弱）
        # 多因子组合（每日 Top5 概念的平均次日收益，基线 +1.876%）：
        #   ratio*2 + n_zt*0.5  → +2.377%（+0.501pp）★最优
        #   旧公式 n_zt*1+n_lian*2+max*3+ratio*0.5 → +2.119%（+0.243pp）
        # 结论：归一化占比 ratio 才是核心指标，绝对涨停数只是辅助
        ratio_n = min(ratio, 60) / 60.0
        nzt_n = min(n_zt, 30) / 30.0
        board_n = min(max_board, 8) / 8.0
        score = (ratio_n * 2.0
                 + nzt_n * 0.5
                 + board_n * 0.15)

        top = sorted(infos, key=lambda i: (-i['lc'], -i['seal']))[:5]
        out.append({
            'name': board,
            'n_zt': n_zt,
            'n_member': n_member,
            'ratio': round(ratio, 1),
            'n_lian': n_lian,
            'max_board': max_board,
            'seal_sum': round(seal_sum, 2),
            'avg_chg': avg_chg,
            'score': round(score, 1),
            'top': [{'code': i['code'], 'name': i['name'],
                     'lc': i['lc'], 'seal_ratio': round(i['seal_ratio'], 2)} for i in top],
        })

    out.sort(key=lambda r: -r['score'])
    for i, r in enumerate(out):
        r['rank'] = i + 1
    return out


if __name__ == '__main__':
    import sys
    if '--refresh' in sys.argv:
        print(json.dumps(refresh_concepts(), ensure_ascii=False, indent=1))
    else:
        cc, sc, meta = load_concepts()
        print('概念 %d 个, 有概念归属的股票 %d 只' % (len(cc), len(sc)))
        # 抽 3 只看看
        for c in list(sc)[:3]:
            print('  %s → %s' % (c, stock_concept_list(c, sc, meta, 8)))


# ══════════════════════════════════════════════════════════════
# 概念生命周期：每日快照 + 趋势判定
# ══════════════════════════════════════════════════════════════
def _hist_key(date):
    return str(date).replace('-', '')


def snapshot_concept_history(date, zt_items=None, quotes=None):
    """把某日各概念的强度落库 → sm:concept_hist hash: date → JSON

    zt_items 为空时从 sm:ztpool 读
    """
    import importlib
    P = importlib.import_module('predict_server')
    cc, sc, meta = load_concepts()
    if not cc:
        return {'ok': False, 'error': '概念映射为空'}

    if zt_items is None:
        try:
            raw = P._REDIS.get('sm:ztpool')
            zt = json.loads(raw) if raw else {}
            zt_items = zt.get('items') or []
            date = date or zt.get('date')
        except Exception:
            zt_items = []
    if not zt_items:
        return {'ok': False, 'error': '涨停池为空'}

    rows = concept_strength(zt_items, quotes or {}, cc, meta, min_zt=2)
    snap = {}
    for r in rows:
        snap[r['name']] = {
            'n_zt': r['n_zt'],
            'n_lian': r['n_lian'],
            'max_board': r['max_board'],
            'ratio': r['ratio'],
            'score': r['score'],
        }
    key = _hist_key(date)
    if P._REDIS is not None and snap:
        P._REDIS.hset('sm:concept_hist', key, json.dumps(snap, ensure_ascii=False))
        P._REDIS.set('sm:concept_hist_ts', time.strftime('%Y-%m-%d %H:%M:%S'), ex=86400 * 3)
    return {'ok': True, 'date': key, 'concepts': len(snap)}


def load_concept_history(limit=12):
    """读 → {date: {concept: {...}}}，按日期升序"""
    import importlib
    P = importlib.import_module('predict_server')
    out = {}
    try:
        raw = P._REDIS.hgetall('sm:concept_hist') or {}
        for k, v in raw.items():
            kk = (k.decode() if isinstance(k, bytes) else k)
            vv = (v.decode() if isinstance(v, bytes) else v)
            try:
                out[kk] = json.loads(vv)
            except Exception:
                pass
    except Exception:
        pass
    keys = sorted(out.keys())[-limit:]
    return {k: out[k] for k in keys}


def backfill_from_zt_history(max_days=20):
    """从 SQLite zt_history 回填概念历史（涨停梯队已存了 35 个交易日）"""
    import importlib
    import sqlite3
    P = importlib.import_module('predict_server')
    cc, sc, meta = load_concepts()
    if not cc:
        return {'ok': False, 'error': '概念映射为空'}

    dates = []
    try:
        c = sqlite3.connect('file:%s?mode=ro' % P.DB, uri=True)
        rows = c.execute('SELECT date, data FROM zt_history ORDER BY date DESC LIMIT ?',
                         (max_days,)).fetchall()
        c.close()
        for d, ds in rows:
            d = _hist_key(d)
            if len(d) != 8:
                continue
            try:
                arr = json.loads(ds)
            except Exception:
                continue
            dates.append((d, arr))
    except Exception as e:
        return {'ok': False, 'error': 'db: %s' % e}

    done = 0
    for d, arr in dates:
        items = [{'code': str(x.get('code')), 'limitCount': x.get('limitCount') or 1,
                  'seal': x.get('seal') or 0, 'sealRatio': 0, 'firstTime': 0,
                  'breakCount': 0, 'name': ''} for x in arr if x.get('code')]
        if not items:
            continue
        rows2 = concept_strength(items, {}, cc, meta, min_zt=2)
        if not rows2:
            continue
        snap = {r['name']: {'n_zt': r['n_zt'], 'n_lian': r['n_lian'],
                            'max_board': r['max_board'], 'ratio': r['ratio'],
                            'score': r['score']} for r in rows2}
        if P._REDIS is not None:
            P._REDIS.hset('sm:concept_hist', d, json.dumps(snap, ensure_ascii=False))
        done += 1
    return {'ok': True, 'filled_days': done, 'dates': [d for d, _ in dates]}


def _stage_of(seq):
    """根据涨停家数序列判定概念所处阶段

    seq: [old...new] 的涨停家数列表
    """
    if not seq:
        return ('无数据', 'info', '')
    cur = seq[-1]
    prev = seq[-2] if len(seq) >= 2 else None
    peak = max(seq)
    avg = sum(seq) / len(seq)

    if cur <= 0:
        return ('无涨停', 'info', '该概念今日已无涨停股')

    # 退潮：从峰值大幅回落
    if peak >= 5 and cur <= peak * 0.6:
        return ('退潮', 'bad', '涨停从峰值 %d 家降到 %d 家（-%d%%）' % (
            peak, cur, round((1 - cur / peak) * 100)))

    # 高潮：当前就在峰值附近，但前一日更高 或 连板高度见顶
    if cur >= peak and peak >= 8:
        return ('高潮', 'warn', '涨停 %d 家处于近期最高位，注意一致性耗尽' % cur)

    # 发酵：连续上升
    if prev is not None and cur > prev and prev >= 3:
        return ('发酵', 'good', '涨停 %d → %d 家，持续升温' % (prev, cur))

    # 启动：今日明显高于历史均值
    if cur >= 5 and avg > 0 and cur >= avg * 1.8:
        return ('启动', 'good', '涨停 %d 家，远高于近期均值 %.1f 家' % (cur, avg))

    # 回落
    if prev is not None and cur < prev:
        return ('走弱', 'warn', '涨停 %d → %d 家，开始减少' % (prev, cur))

    return ('平稳', 'info', '涨停 %d 家，无明显变化' % cur)


def concept_lifecycle(topn=10, window=6):
    """概念生命周期榜：哪些在上涨、哪些在衰退

    返回按「变化幅度」排序的概念列表
    """
    hist = load_concept_history(window * 2)
    if not hist:
        return {'available': False, 'items': [], 'dates': [],
                'note': '还没有概念历史，从下一个交易日起每日自动积累'}

    # ⚠️ 只保留连续日期：相邻日期跨度 > 5 个自然日说明数据断档，
    #    拿断档前后对比会得出假趋势（如 09-28 直接对比 11-27，变化 +7 是假象）
    all_dates = sorted(hist.keys())
    from datetime import datetime as _dt
    def _d(x):
        try:
            return _dt.strptime(x, '%Y%m%d')
        except Exception:
            return None

    # 从最新一天往回找连续段
    runs = []
    cur = []
    for d in all_dates:
        if not cur:
            cur = [d]
            continue
        d0, d1 = _d(cur[-1]), _d(d)
        if d0 and d1 and (d1 - d0).days <= 5:
            cur.append(d)
        else:
            runs.append(cur)
            cur = [d]
    if cur:
        runs.append(cur)

    dates = runs[-1] if runs else []
    dates = dates[-window:]
    if len(dates) < 2:
        return {'available': False, 'items': [], 'dates': dates,
                'note': ('连续历史不足 2 天（已回填 %d 个分散日期，但中间断档）。'
                         '从下一个交易日起每日自动积累，约 3~5 个交易日后可判定阶段'
                         % len(all_dates))}

    hist = {k: hist[k] for k in dates}

    # 收集所有概念
    allc = set()
    for d in dates:
        allc |= set(hist[d].keys())

    items = []
    for c in allc:
        seq = []
        details = []
        for d in dates:
            rec = (hist[d] or {}).get(c)
            if rec:
                seq.append(rec.get('n_zt') or 0)
                details.append({'d': d, 'n_zt': rec.get('n_zt') or 0,
                                'max_board': rec.get('max_board') or 0})
            else:
                seq.append(0)
                details.append({'d': d, 'n_zt': 0, 'max_board': 0})
        cur = seq[-1]
        if cur < 3:                      # 只关心今天还有 3 家以上涨停的
            continue
        stage, level, why = _stage_of(seq)
        delta = cur - seq[0]
        items.append({
            'name': c,
            'n_zt': cur,
            'seq': seq,
            'delta': delta,
            'peak': max(seq),
            'stage': stage,
            'level': level,
            'why': why,
            'max_board': details[-1]['max_board'],
        })

    order = {'发酵': 0, '启动': 1, '高潮': 2, '平稳': 3, '走弱': 4, '退潮': 5, '无涨停': 6}
    items.sort(key=lambda r: (order.get(r['stage'], 9), -r['delta']))
    return {
        'available': True,
        'items': items[:topn],
        'all_count': len(items),
        'dates': dates,
        'window': len(dates),
        'span': '%s ~ %s' % (dates[0], dates[-1]) if dates else '',
    }
