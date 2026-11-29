<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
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
  if (!confirm(`卖出「${x.name}」？按当前价记录`)) return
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
  if (!confirm(`删除「${x.name}」的记录？（不记录卖出）`)) return
  try {
    await delHolding(x.id)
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
            <div v-for="x in data.holdings" :key="x.id" style="padding:12px 0;border-bottom:1px solid rgba(35,45,58,.6)">
              <div style="display:flex;align-items:baseline;gap:8px" @click="openStock(x.code)">
                <span style="font-size:15px;font-weight:650">{{ x.name }}</span>
                <span class="num" style="font-size:11px;color:var(--txt3)">{{ x.code }}</span>
                <span class="badge" :class="LEVEL[x.level] || 'gray'" style="margin-left:auto">{{ x.action }}</span>
                <span
                  class="num"
                  style="font-size:16px;font-weight:700;min-width:74px;text-align:right"
                  :style="{ color: x.pnl_pct == null ? 'var(--txt3)' : x.pnl_pct >= 0 ? 'var(--up)' : 'var(--down)' }"
                >{{ x.pnl_pct == null ? '—' : fmtPct(x.pnl_pct, 2) }}</span>
              </div>

              <div style="display:flex;gap:10px;flex-wrap:wrap;font-size:11.5px;color:var(--txt2);margin-top:6px">
                <span>成本 <b style="color:var(--txt)">{{ x.cost }}</b></span>
                <span>现价 <b style="color:var(--txt)">{{ x.price ?? '—' }}</b></span>
                <span>持 <b style="color:var(--txt)">{{ x.days_held }}</b> 天</span>
                <span>{{ x.industry }}</span>
                <span v-if="x.in_zt_pool" class="badge hot">{{ x.limit_count }}板</span>
              </div>

              <div style="font-size:12px;color:var(--txt2);margin-top:7px;line-height:1.6">
                <div v-for="(r, i) in x.reasons" :key="i">· {{ r }}</div>
              </div>

              <div class="btn-row" style="margin-top:9px">
                <button class="btn sm" @click="openStock(x.code)">诊断</button>
                <button class="btn sm" style="color:var(--warn);border-color:rgba(224,163,58,.35)" @click="onSell(x)">卖出</button>
                <button class="btn sm danger" @click="onDel(x)">删除</button>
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
</style>
