<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { getHoldings, sellHolding, delHolding, addHolding, fmtPct } from '../api'
import { openStock } from '../sheet'
import TradeReview from '../components/TradeReview.vue'

const loading = ref(true)
const err = ref('')
const data = ref(null)
let timer = null

async function load(silent = false) {
  if (!silent) loading.value = true
  err.value = ''
  try {
    data.value = await getHoldings()
    if (data.value && data.value.ok === false) err.value = data.value.error || '读取失败'
  } catch (e) {
    err.value = e.message
  } finally {
    loading.value = false
  }
}

async function onSell(x) {
  // 合并仓位：一次卖出所有分笔
  const ids = (x.ids && x.ids.length) ? x.ids.slice() : [x.id]
  if (ids.length > 1) {
    if (!confirm(`「${x.name}」有 ${ids.length} 笔持仓，全部按当前价卖出？`)) return
  } else {
    if (!confirm(`卖出「${x.name}」？按当前价记录`)) return
  }
  try {
    let last = null
    for (const id of ids) {
      last = await sellHolding({ id })
      if (!last.ok) break
    }
    const r = last || {}
    if (r.ok) {
      alert(`已记录卖出：${r.sell_price ?? '—'}${r.pnl_pct == null ? '' : `（${fmtPct(r.pnl_pct, 2)}）`}`)
      reviewKey.value++
      load(true)
    } else {
      alert('失败：' + (r.error || ''))
    }
    return
  } catch (e) {
    alert('失败：' + e.message)
  }
}

async function onSellOld(x) {
  try {
    const r = await sellHolding({ id: x.id })
    if (r.ok) {
      alert(`已记录卖出：${r.sell_price ?? '—'}${r.pnl_pct == null ? '' : `（${fmtPct(r.pnl_pct, 2)}）`}`)
      reviewKey.value++
      load(true)
    } else alert('失败：' + (r.error || ''))
  } catch (e) {
    alert('失败：' + e.message)
  }
}

async function onDel(x) {
  const ids = (x.ids && x.ids.length) ? x.ids.slice() : [x.id]
  if (ids.length > 1) {
    if (!confirm(`「${x.name}」有 ${ids.length} 笔，全部删除？（不记录卖出）`)) return
  } else {
    if (!confirm(`删除「${x.name}」的记录？（不记录卖出）`)) return
  }
  try {
    for (const id of ids) await delHolding(id)
    load(true)
  } catch (e) {
    alert('失败：' + e.message)
  }
}

function schedule() {
  clearTimeout(timer)
  timer = setTimeout(async () => {
    await load(true)
    schedule()
  }, 60000)
}
function onVis() {
  if (!document.hidden) {
    load(true)
    schedule()
  }
}

onMounted(async () => {
  await load()
  schedule()
  document.addEventListener('visibilitychange', onVis)
})
onUnmounted(() => {
  clearTimeout(timer)
  document.removeEventListener('visibilitychange', onVis)
})

const LEVEL = { good: 'ok', bad: 'hot', warn: 'warn', info: 'gray' }

/* 持仓明细用合并后的 groups（同一只票多笔 → 加权平均成本一个仓位） */
const merged = computed(() => {
  const g = data.value?.groups
  if (Array.isArray(g) && g.length) return g
  // 后端没返回 groups 时兜底用原始列表
  return (data.value?.holdings || []).map((x) => ({ ...x, lots: 1, ids: [x.id] }))
})

/* 展开看分笔明细 */
const expanded = ref({})
function toggleLots(code) {
  expanded.value = { ...expanded.value, [code]: !expanded.value[code] }
}

// 卖出后刷新复盘统计
const reviewKey = ref(0)

/* 批量录入：每行 "代码 成本 [股数]"，也支持逗号分隔 */
const batchOpen = ref(false)
const batchText = ref('')
const batchBusy = ref(false)

async function batchAdd() {
  const lines = batchText.value.split('\n').map((x) => x.trim()).filter(Boolean)
  if (!lines.length) return
  batchBusy.value = true
  const okList = [], failList = []
  for (const line of lines) {
    const parts = line.replace(/[,，\s]+/g, ' ').trim().split(' ')
    const code = parts[0]
    const cost = parseFloat(parts[1])
    const shares = parts[2] ? parseInt(parts[2], 10) : 0
    if (!code || !cost || isNaN(cost)) {
      failList.push(line + '（格式错误）')
      continue
    }
    try {
      const r = await addHolding({ code, cost, shares })
      if (r.ok) okList.push(r.name || code)
      else failList.push(code + '（' + (r.error || '失败') + '）')
    } catch (e) {
      failList.push(code + '（' + e.message + '）')
    }
  }
  batchBusy.value = false
  alert('成功 ' + okList.length + ' 笔' + (okList.length ? '：' + okList.join('、') : '') +
        (failList.length ? '\n失败 ' + failList.length + ' 笔：\n' + failList.join('\n') : ''))
  batchText.value = ''
  batchOpen.value = false
  load(true)
}
</script>

<template>
  <div class="page">
    <div v-if="loading" class="card">
      <div class="card-bd"><div class="skeleton" style="height:80px" /></div>
    </div>

    <div v-else-if="err" class="empty">
      <div class="ico">⚠</div>
      <div class="t">{{ err }}</div>
      <button class="btn" style="margin-top:14px;max-width:180px;margin-left:auto;margin-right:auto" @click="load()">重试</button>
    </div>

    <template v-else-if="data">
      <!-- 空态 -->
      <div v-if="!data.count" class="empty">
        <div class="ico">📋</div>
        <div class="t">还没有持仓记录</div>
        <div class="s">去「个股」页查任意股票，点「加入持仓」开始跟踪</div>
        <button class="btn primary" style="margin-top:16px;max-width:200px;margin-left:auto;margin-right:auto" @click="batchOpen = true">
          批量录入
        </button>
      </div>

      <template v-else>
        <!-- 汇总 -->
        <div class="card">
          <div class="card-hd">
            📋 持仓汇总
            <span class="spacer" />
            <span class="tag">{{ data.count }} 笔</span>
            <button class="btn sm" style="margin-left:8px" @click="batchOpen = true">批量</button>
          </div>
          <div class="card-bd">
            <div class="metrics" style="grid-template-columns:repeat(3,1fr)">
              <div class="metric">
                <div class="v num">{{ data.summary.total_cost ?? '—' }}</div>
                <div class="k">总成本</div>
              </div>
              <div class="metric">
                <div class="v num">{{ data.summary.total_now ?? '—' }}</div>
                <div class="k">当前市值</div>
              </div>
              <div class="metric">
                <div
                  class="v num"
                  :class="(data.summary.total_pnl || 0) >= 0 ? 'up' : 'down'"
                >{{ data.summary.total_pnl == null ? '—' : (data.summary.total_pnl > 0 ? '+' : '') + data.summary.total_pnl }}</div>
                <div class="k">
                  盈亏 {{ data.summary.total_pnl_pct == null ? '' : fmtPct(data.summary.total_pnl_pct, 2) }}
                </div>
              </div>
            </div>

            <div style="margin-top:12px;font-size:12px;color:var(--txt3)">
              情绪：{{ data.sentiment_stage }} · 数据日 {{ data.date }}
            </div>
          </div>
        </div>

        <!-- 告警 -->
        <div v-for="(w, i) in data.summary.warnings" :key="i" class="alert">
          <span>⚠</span><span>{{ w }}</span>
        </div>

        <!-- 每只 -->
        <div class="card">
          <div class="card-hd">持仓明细</div>
          <div class="card-bd">
            <div v-for="x in merged" :key="x.code" class="hrow">
              <div class="h1" @click="openStock(x.code)">
                <span class="hn">{{ x.name }}</span>
                <span class="hc num">{{ x.code }}</span>
                <span v-if="x.lots > 1" class="lots">{{ x.lots }}笔</span>
                <span class="badge" :class="LEVEL[x.level] || 'gray'" style="margin-left:auto">{{ x.action || '持有中' }}</span>
                <span
                  class="hp num"
                  :style="{ color: x.pnl_pct == null ? 'var(--txt3)' : x.pnl_pct >= 0 ? 'var(--up)' : 'var(--down)' }"
                >{{ x.pnl_pct == null ? '—' : fmtPct(x.pnl_pct, 2) }}</span>
              </div>

              <div class="h2">
                <span>成本 <b>{{ x.cost }}</b></span>
                <span>现价 <b>{{ x.price ?? '—' }}</b></span>
                <span v-if="x.shares">股数 <b>{{ x.shares }}</b></span>
                <span v-if="x.industry">{{ x.industry }}</span>
                <span v-if="x.limit_count" class="badge hot">{{ x.limit_count }}板</span>
              </div>

              <div v-if="x.pnl_amount != null" class="h3" :class="(x.pnl_amount || 0) >= 0 ? 'up' : 'dn'">
                浮动盈亏 {{ x.pnl_amount > 0 ? '+' : '' }}{{ x.pnl_amount }} 元
              </div>

              <div v-if="(x.reasons || []).length" class="h4">
                <div v-for="(r, i) in x.reasons" :key="i">· {{ r }}</div>
              </div>

              <div class="btn-row">
                <button class="btn sm" @click="openStock(x.code)">诊断</button>
                <button
                  v-if="(x.ids || []).length > 1"
                  class="btn sm" @click="toggleLots(x.code)"
                >{{ expanded[x.code] ? '收起' : '分笔' }}</button>
                <button class="btn sm" style="color:var(--warn);border-color:rgba(224,163,58,.35)" @click="onSell(x)">卖出</button>
                <button class="btn sm danger" @click="onDel(x)">删除</button>
              </div>

              <!-- 分笔明细 -->
              <div v-if="expanded[x.code]" class="lotbox">
                <div v-for="h in (data.holdings || []).filter(y => y.code === x.code)" :key="h.id" class="lotrow">
                  <span class="lb">#{{ h.id }}</span>
                  <span>成本 <b>{{ h.cost }}</b></span>
                  <span>{{ h.buy_date }}</span>
                  <span v-if="h.shares">股数 <b>{{ h.shares }}</b></span>
                  <span class="spacer" />
                  <button class="mini" @click="onDel(h)">删</button>
                </div>
              </div>
            </div>
          </div>
        </div>
      </template>
    </template>
    <!-- 复盘统计 + 历史交易 -->
    <TradeReview v-if="!loading" :key="reviewKey" ref="reviewRef" />

    <!-- 批量录入弹层 -->
    <div v-if="batchOpen" class="bmask" @click.self="batchOpen = false">
      <div class="bbox">
        <div class="bhd">
          <span>批量录入持仓</span>
          <button class="bx" @click="batchOpen = false">×</button>
        </div>
        <div class="bbd">
          <div class="btip">每行一只：<code>代码 成本价 [股数]</code><br>例：<code>600520 20.50 1000</code><br>股数可省略，逗号或空格分隔都行</div>
          <textarea v-model="batchText" class="bta" rows="8" placeholder="600520 20.50 1000&#10;000158 15.30 800&#10;603960 21.00"></textarea>
          <button class="btn primary" :disabled="batchBusy || !batchText.trim()" @click="batchAdd">
            {{ batchBusy ? '录入中…' : '确认录入' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.bmask {
  position: fixed; inset: 0; z-index: 200; background: rgba(0, 0, 0, .6);
  display: flex; align-items: center; justify-content: center; padding: 20px;
}
.bbox {
  background: var(--surface); border: 1px solid var(--line2);
  border-radius: 14px; width: 100%; max-width: 420px; overflow: hidden;
}
.bhd {
  display: flex; align-items: center; justify-content: space-between;
  padding: 13px 15px; border-bottom: 1px solid var(--line);
  font-size: 14px; font-weight: 650;
}
.bhd .bx { background: none; border: none; color: var(--txt2); font-size: 24px; cursor: pointer; padding: 0 4px; }
.bbd { padding: 14px 15px; }
.btip { font-size: 11.5px; color: var(--txt3); line-height: 1.9; margin-bottom: 10px; }
.btip code { background: var(--surface2); padding: 1px 5px; border-radius: 4px; color: var(--txt2); }
.bta {
  width: 100%; background: var(--surface2); border: 1px solid var(--line2);
  border-radius: 9px; padding: 11px; color: var(--txt); font-size: 13px;
  font-family: ui-monospace, monospace; line-height: 1.7; outline: none; resize: vertical;
}
.bta:focus { border-color: var(--info); }
.bbd .btn { margin-top: 12px; }
.hrow { padding: 12px 0; border-bottom: 1px solid rgba(35, 45, 58, .6); }
.hrow .btn-row { display: flex; gap: 7px; margin-top: 9px; flex-wrap: nowrap; }
.hrow .btn-row .btn { flex: 1; min-width: 0; min-height: 38px; white-space: nowrap; padding: 0 6px; font-size: 12px; display: inline-flex; align-items: center; justify-content: center; }
.hrow:last-of-type { border-bottom: none; }
.h1 { display: flex; align-items: baseline; gap: 8px; }
.h1 .hn { font-size: 15px; font-weight: 650; }
.h1 .hc { font-size: 11px; color: var(--txt3); }
.h1 .lots {
  font-size: 10px; padding: 0 5px; border-radius: 4px;
  background: rgba(74, 158, 255, .16); color: var(--info); font-weight: 700;
}
.h1 .hp { font-size: 16px; font-weight: 700; min-width: 74px; text-align: right; }
.h2 { display: flex; gap: 10px; flex-wrap: wrap; font-size: 11.5px; color: var(--txt2); margin-top: 6px; }
.h2 b { color: var(--txt); font-weight: 600; }
.h3 { font-size: 11.5px; margin-top: 5px; font-weight: 600; }
.h3.up { color: var(--up); }
.h3.dn { color: var(--down); }
.h4 { font-size: 12px; color: var(--txt2); margin-top: 7px; line-height: 1.6; }
.lotbox {
  margin-top: 9px; padding: 9px 11px; border-radius: 9px;
  background: var(--surface2); border: 1px dashed var(--line2);
}
.lotrow {
  display: flex; align-items: center; gap: 9px; flex-wrap: wrap;
  font-size: 11.5px; color: var(--txt2); padding: 4px 0;
}
.lotrow b { color: var(--txt); }
.lotrow .lb { color: var(--txt3); font-weight: 700; }
.lotrow .spacer { flex: 1; }
.mini {
  font-size: 11px; color: var(--txt3); background: none; border: none;
  padding: 4px 6px; cursor: pointer; font-family: inherit;
}
.mini:active { color: var(--up); }
</style>
