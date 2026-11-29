<script setup>
import { ref } from 'vue'
import { getStock, fmtPct } from '../api'
import { openStock } from '../sheet'
import StockDetail from '../components/StockDetail.vue'

const q = ref('')
const loading = ref(false)
const err = ref('')
const d = ref(null)
const history = ref([])

async function search() {
  const code = q.value.trim()
  if (!code) return
  loading.value = true
  err.value = ''
  try {
    const r = await getStock(code)
    if (r.ok === false) {
      err.value = r.error || '未找到'
      d.value = null
    } else {
      d.value = r
      if (!history.value.find((h) => h.code === r.code)) {
        history.value.unshift({
          code: r.code, name: r.name, role: r.role, chg: r.change_pct,
        })
        if (history.value.length > 12) history.value.pop()
      }
    }
  } catch (e) {
    err.value = e.message
  } finally {
    loading.value = false
  }
}

function pick(code) {
  q.value = code
  search()
}

function blur() {
  if (document.activeElement) document.activeElement.blur()
}
</script>

<template>
  <div class="page">
    <div class="search">
      <input
        v-model="q"
        placeholder="输入代码或名称，如 600519 / 茅台"
        autocomplete="off"
        autocorrect="off"
        spellcheck="false"
        @keydown.enter.prevent="search(); blur()"
      />
      <button :disabled="loading || !q.trim()" @click="search(); blur()">
        {{ loading ? '…' : '诊断' }}
      </button>
    </div>

    <div v-if="!d && !err && !loading" class="empty">
      <div class="ico">🔍</div>
      <div class="t">查任意一只股票</div>
      <div class="s">
        看它在四层漏斗里是什么位置：<br />
        龙头 / 前排 / 跟风 / 杂毛 / 炸板 / 未涨停<br />
        以及所属概念、K 线、技术面
      </div>
    </div>

    <div v-if="err" class="empty">
      <div class="ico">⚠</div>
      <div class="t">{{ err }}</div>
    </div>

    <div v-if="loading" class="card">
      <div class="card-bd"><div class="skeleton" style="height:110px" /></div>
    </div>

    <template v-if="d && !loading">
      <StockDetail :d="d" />
      <button class="btn primary" @click="openStock(d.code)">在抽屉中打开（可加入持仓）</button>
    </template>

    <div v-if="history.length && !d && !loading" class="card">
      <div class="card-hd">最近查过</div>
      <div class="card-bd">
        <div v-for="h in history" :key="h.code" class="row tappable" @click="pick(h.code)">
          <div class="main">
            <div class="t1">{{ h.name }}<span class="code num">{{ h.code }}</span></div>
            <div class="t2">{{ h.role }}</div>
          </div>
          <div class="side">
            <div class="big num" :style="{ color: (h.chg || 0) >= 0 ? 'var(--up)' : 'var(--down)' }">
              {{ fmtPct(h.chg, 2) }}
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
