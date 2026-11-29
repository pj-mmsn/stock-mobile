# -*- coding: utf-8 -*-
"""zt_snapshot.py —— 每日涨停池快照落库

## 为什么需要
封单占比 / 封板时间 / 开板次数 这三个因子我只能"拍脑袋"设阈值
（封单≥1% 算坚决、封板≤30分算强势、开板0次算锁筹），
因为它们**没有历史数据** —— ztpool 接口只返回当天。

东财的涨停池接口不带历史回补。所以唯一办法：**从今天开始每天存一份**。
存满 3~6 个月（60~120 个交易日）就能回测这三个因子。

## 表结构
pb_zt_snapshot(date, code, name, limit_count, seal, seal_ratio,
               first_time, break_count, turnover, amount, change_pct, industry, ts)
  主键 (date, code)

## 调用
  每天 15:40（收盘后涨停池定型）跑一次
"""
import sys
import json
import sqlite3
import time
from datetime import datetime

VERSION = 'zt-snapshot-2026-11-30'


def _db():
    import importlib
    P = importlib.import_module('predict_server')
    return P.DB


def init_table():
    with sqlite3.connect(_db()) as c:
        c.execute("""
            CREATE TABLE IF NOT EXISTS pb_zt_snapshot (
                date TEXT NOT NULL,
                code TEXT NOT NULL,
                name TEXT,
                limit_count INTEGER,
                seal REAL,
                seal_ratio REAL,
                first_time INTEGER,
                break_count INTEGER,
                turnover REAL,
                amount REAL,
                change_pct REAL,
                industry TEXT,
                ts REAL,
                PRIMARY KEY (date, code)
            )
        """)
        c.execute("CREATE INDEX IF NOT EXISTS idx_zt_date ON pb_zt_snapshot(date)")
        c.commit()


def snapshot(verbose=True):
    """把当前 sm:ztpool 落库"""
    import importlib
    P = importlib.import_module('predict_server')
    init_table()
    raw = P._REDIS.get('sm:ztpool')
    if not raw:
        return {'ok': False, 'error': 'sm:ztpool 不存在'}
    try:
        d = json.loads(raw.decode() if isinstance(raw, bytes) else raw)
    except Exception as e:
        return {'ok': False, 'error': '解析失败 %s' % e}
    date = str(d.get('date') or '')
    items = d.get('items') or []
    if not date or not items:
        return {'ok': False, 'error': '涨停池为空 date=%s n=%d' % (date, len(items))}

    now = time.time()
    rows = []
    for x in items:
        rows.append((
            date, str(x.get('code') or ''), str(x.get('name') or ''),
            int(x.get('limitCount') or 1),
            float(x.get('seal') or 0),
            float(x.get('sealRatio') or 0),
            int(x.get('firstTime') or 0),
            int(x.get('breakCount') or 0),
            float(x.get('turnover') or 0),
            float(x.get('amount') or 0),
            float(x.get('change_pct') or 0),
            str(x.get('industry') or ''),
            now,
        ))
    with sqlite3.connect(_db(), timeout=60) as c:
        c.executemany(
            "REPLACE INTO pb_zt_snapshot (date,code,name,limit_count,seal,seal_ratio,"
            "first_time,break_count,turnover,amount,change_pct,industry,ts)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        c.commit()
        total = c.execute("SELECT COUNT(DISTINCT date), COUNT(*) FROM pb_zt_snapshot").fetchone()
    if verbose:
        print('[ZTSNAP] %s 存入 %d 只  累计 %d 个交易日 / %d 条'
              % (date, len(rows), total[0], total[1]), flush=True)
    return {'ok': True, 'date': date, 'n': len(rows),
            'days': total[0], 'total': total[1]}


def backfill_from_history(verbose=True):
    """把 zt_history（每日连板数快照）能补的先补上

    zt_history 只有 code -> limitCount，没有封单/封板时间，
    但至少能补出「历史每天哪些票涨停 + 几板」。
    """
    import importlib
    P = importlib.import_module('predict_server')
    init_table()
    raw = P._REDIS.hgetall('sm:zt_hist') or {}
    # 也尝试 SQLite zt_history 表
    added = 0
    days = 0
    try:
        with sqlite3.connect(_db()) as c:
            rows = c.execute("SELECT date, data FROM zt_history").fetchall()
    except Exception:
        rows = []
    for date, data in rows:
        try:
            m = json.loads(data)
            if not isinstance(m, dict):
                continue
            if not m:
                continue
            days += 1
            for code, lc in m.items():
                try:
                    with sqlite3.connect(_db(), timeout=30) as c2:
                        c2.execute(
                            "INSERT OR IGNORE INTO pb_zt_snapshot"
                            " (date,code,name,limit_count,seal,seal_ratio,first_time,"
                            "  break_count,turnover,amount,change_pct,industry,ts)"
                            " VALUES (?,?,?,?,0,0,0,0,0,0,0,'',?)",
                            (str(date), str(code), '', int(lc or 1), time.time()))
                        c2.commit()
                    added += 1
                except Exception:
                    pass
        except Exception:
            continue
    if verbose:
        print('[ZTSNAP] 从 zt_history 回补 %d 个交易日 %d 条' % (days, added), flush=True)
    return {'ok': True, 'days': days, 'added': added}


def stats():
    """看当前累积了多少，还差多少才能回测"""
    init_table()
    with sqlite3.connect(_db()) as c:
        n_days = c.execute("SELECT COUNT(DISTINCT date) FROM pb_zt_snapshot").fetchone()[0]
        n_rows = c.execute("SELECT COUNT(*) FROM pb_zt_snapshot").fetchone()[0]
        days = [r[0] for r in c.execute(
            "SELECT DISTINCT date FROM pb_zt_snapshot ORDER BY date").fetchall()]
        # 有封单数据的天数（seal>0）
        n_real = c.execute(
            "SELECT COUNT(DISTINCT date) FROM pb_zt_snapshot WHERE seal > 0").fetchone()[0]
    need = 60
    return {
        'days': n_days, 'rows': n_rows,
        'days_with_seal': n_real,
        'first': days[0] if days else None,
        'last': days[-1] if days else None,
        'need_for_backtest': need,
        'remaining': max(0, need - n_real),
        'ready': n_real >= need,
        'note': ('还需要 %d 个交易日的封单数据才能回测封单/封板时间因子'
                 % max(0, need - n_real)) if n_real < need else '可以回测了',
    }


if __name__ == '__main__':
    import sys
    if '--backfill' in sys.argv:
        print(json.dumps(backfill_from_history(), ensure_ascii=False, indent=1))
    elif '--stats' in sys.argv:
        print(json.dumps(stats(), ensure_ascii=False, indent=1))
    else:
        r = snapshot()
        print(json.dumps(r, ensure_ascii=False, indent=1))
