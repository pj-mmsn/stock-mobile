<script setup>
import { ref, watch, onMounted } from 'vue'
import { getStock, addHolding } from '../api'
import { sheetCode, closeStock } from '../sheet'
import StockDetail from './StockDetail.vue'

const loading = ref(true)
const err = ref('')
const d = ref(null)
const adding = ref(false)

async function load() {
  if (!sheetCode.value) return
  loading.value = true
  err.value = ''
  d.value = null
  try {
    const r = await getStock(sheetCode.value)
    if (r.ok === false) {
      err.value = r.error || '查询失败'
    } else {
      d.value = r
    }
  } catch (e) {
    err.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)
watch(sheetCode, load)

async function doAdd() {
  if (!d.value) return
  const cost = prompt(`「${d.value.name}」买入成本价：`, d.value.price ?? '')
  if (!cost) return
  const sh = prompt('股数（可留空，只跟踪不记金额）：', '')
  adding.value = true
  try {
    const r = await addHolding({
      code: d.value.code,
      cost: parseFloat(cost),
      shares: sh ? parseInt(sh, 10) : 0,
    })
    if (r.ok) {
      alert('已加入持仓')
      closeStock()
    } else {
      alert('失败：' + (r.error || ''))
    }
  } catch (e) {
    alert('失败：' + e.message)
  } finally {
    adding.value = false
  }
}
</script>

<template>
  <div class="sheet-mask" @click="closeStock" />
  <div class="sheet">
    <div class="sheet-hd">
      <span class="t">{{ d ? `${d.name} ${d.code}` : '个股诊断' }}</span>
      <button class="x" @click="closeStock">×</button>
    </div>

    <div class="sheet-bd">
      <div v-if="loading" class="empty">
        <div class="spin" />
        <div class="t" style="margin-top:10px">正在分析…</div>
      </div>

      <div v-else-if="err" class="empty">
        <div class="ico">⚠</div>
        <div class="t">{{ err }}</div>
      </div>

      <template v-else-if="d">
        <StockDetail :d="d" />
        <button class="btn primary" :disabled="adding" @click="doAdd">
          {{ adding ? '处理中…' : '＋ 加入持仓，开始跟踪' }}
        </button>
      </template>
    </div>
  </div>
</template>

<style scoped>
.sheet-mask { position: fixed; inset: 0; z-index: 90; background: rgba(0, 0, 0, .55); }
.sheet {
  position: fixed; inset: 0; z-index: 91;
  max-width: 680px; margin: 0 auto;
  background: var(--bg);
  display: flex; flex-direction: column;
  animation: up .24s cubic-bezier(.4, 0, .2, 1);
}
@keyframes up { from { transform: translateY(3%); opacity: .6 } to { transform: none; opacity: 1 } }
.sheet-hd {
  display: flex; align-items: center; gap: 10px;
  padding: 12px 16px; border-bottom: 1px solid var(--line);
  background: rgba(11, 15, 20, .98);
  backdrop-filter: blur(14px);
}
.sheet-hd .t {
  flex: 1; min-width: 0; font-size: 15px; font-weight: 650;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.sheet-hd .x {
  background: none; border: none; color: var(--txt2);
  font-size: 26px; line-height: 1; padding: 0 4px; cursor: pointer;
}
.sheet-bd {
  flex: 1; overflow-y: auto; -webkit-overflow-scrolling: touch;
  padding: 14px 16px calc(30px + var(--safe-b));
}
</style>
