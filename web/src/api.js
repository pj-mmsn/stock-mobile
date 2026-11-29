/**
 * API 层：所有后端调用集中在这里
 *
 * 为什么单独一层：
 *   1. 改接口路径只改一处
 *   2. 统一错误处理与超时
 *   3. 组件只关心数据结构，不关心 HTTP
 */

const BASE = ''  // 同源，走 nginx 反代

/** 带超时的 fetch —— 前端只等 sec 秒，超时立刻放弃（避免页面卡住） */
async function req(path, { method = 'GET', body, timeout = 20000 } = {}) {
  const ctl = new AbortController()
  const timer = setTimeout(() => ctl.abort(), timeout)
  try {
    const r = await fetch(BASE + path, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
      signal: ctl.signal,
      cache: 'no-store',
    })
    const text = await r.text()
    let data
    try {
      data = text ? JSON.parse(text) : {}
    } catch {
      throw new Error(`返回不是 JSON（HTTP ${r.status}）`)
    }
    if (!r.ok) throw new Error(data.error || `HTTP ${r.status}`)
    return data
  } catch (e) {
    if (e.name === 'AbortError') throw new Error('请求超时')
    throw e
  } finally {
    clearTimeout(timer)
  }
}

/* ── 作战计划 ── */
export const getPlan = () => req('/api/playbook')

/* ── 个股诊断 ── */
export const getStock = (code) =>
  req('/api/playbook/stock?code=' + encodeURIComponent(code))

/* ── K 线 ── */
export const getKline = (code, days = 120) =>
  req(
    '/api/playbook/kline?code=' + encodeURIComponent(code) + '&days=' + days,
    { timeout: 25000 }
  )

/* ── 分时 ── */
export const getIntraday = (code) =>
  req('/api/playbook/intraday?code=' + encodeURIComponent(code), { timeout: 20000 })

/* ── 持仓 ── */
export const getHoldings = () => req('/api/playbook/holdings')
export const getAllHoldings = () => req('/api/playbook/holdings?all=1')
export const addHolding = (p) => req('/api/playbook/holdings', { method: 'POST', body: p })
export const delHolding = (id) => req('/api/playbook/holdings?id=' + id, { method: 'DELETE' })
export const sellHolding = (p) => req('/api/playbook/sell', { method: 'POST', body: p })

/* ── 数据新鲜度 ── */
export const getFreshness = () => req('/api/playbook/freshness')

export const getTrades = (limit = 100) => req('/api/playbook/trades?limit=' + limit)

/* ── 市场数据（事实数据，不是预测）── */
export const getZtPool = () => req('/api/zt-pool')
export const getZbPool = () => req('/api/zb-pool')
export const getLhb = () => req('/api/lhb')
export const getMarketTemp = () => req('/api/market-temp')
export const getStatus = () => req('/api/status')

/* ── 工具 ── */
export const fmtPct = (v, d = 1) =>
  v == null || isNaN(v) ? '—' : (v > 0 ? '+' : '') + Number(v).toFixed(d) + '%'

export const fmtNum = (v, d = 1) =>
  v == null || isNaN(v) ? '—' : Number(v).toFixed(d)

export const fmtAmt = (v) => {
  if (v == null || isNaN(v)) return '—'
  const n = Number(v)
  if (Math.abs(n) >= 1e8) return (n / 1e8).toFixed(1) + '亿'
  if (Math.abs(n) >= 1e4) return (n / 1e4).toFixed(0) + '万'
  return String(Math.round(n))
}
