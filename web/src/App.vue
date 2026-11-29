<script setup>
import { computed, ref } from 'vue'
import { route, go, TABS, currentTab } from './router'
import { sheetOpen, openStock } from './sheet'
import { getStock } from './api'

import PlanView from './views/PlanView.vue'
import HoldingsView from './views/HoldingsView.vue'
import StockView from './views/StockView.vue'
import MarketView from './views/MarketView.vue'
import StockSheet from './components/StockSheet.vue'

const VIEWS = {
  plan: PlanView,
  holdings: HoldingsView,
  stock: StockView,
  market: MarketView,
}
const CurrentView = computed(() => VIEWS[route.value] || PlanView)

/* ── 全局搜索：任何页面都能直接搜，结果用抽屉展示 ── */
const q = ref('')
const searching = ref(false)

async function doSearch() {
  const code = q.value.trim()
  if (!code || searching.value) return
  searching.value = true
  try {
    // 先校验能查到，再打开抽屉（避免抽屉里报错）
    const r = await getStock(code)
    if (r.ok === false) {
      alert(r.error || '未找到该股票')
      return
    }
    openStock(r.code)
    q.value = ''
    if (document.activeElement) document.activeElement.blur()
  } catch (e) {
    alert('查询失败：' + e.message)
  } finally {
    searching.value = false
  }
}
</script>

<template>
  <header class="topbar">
    <h1>{{ currentTab.label }}</h1>
    <div class="gsearch">
      <input
        v-model="q"
        type="search"
        inputmode="search"
        placeholder="搜代码/名称"
        autocomplete="off"
        autocorrect="off"
        spellcheck="false"
        :disabled="searching"
        @keydown.enter.prevent="doSearch"
      />
      <button :disabled="searching || !q.trim()" @click="doSearch">
        {{ searching ? '…' : '🔍' }}
      </button>
    </div>
  </header>

  <main>
    <component :is="CurrentView" :key="route" />
  </main>

  <nav class="tabbar">
    <button
      v-for="t in TABS"
      :key="t.key"
      class="tab"
      :class="{ on: route === t.key }"
      @click="go(t.key)"
    >
      <span class="ic">{{ t.icon }}</span>
      <span class="lb">{{ t.label }}</span>
    </button>
  </nav>

  <StockSheet v-if="sheetOpen" />
</template>

<style scoped>
.gsearch {
  display: flex; align-items: center; gap: 4px;
  background: var(--surface); border: 1px solid var(--line);
  border-radius: 10px; padding: 0 2px 0 10px;
  height: 42px; width: 168px;
  transition: width .2s, border-color .2s;
}
.gsearch:focus-within { width: 210px; border-color: var(--info); }
.gsearch input {
  flex: 1; min-width: 0;
  background: none; border: none; outline: none;
  color: var(--txt); font-size: 12.5px;
  font-family: inherit;
  -webkit-appearance: none;
}
.gsearch input::placeholder { color: var(--txt3); font-size: 11.5px; }
.gsearch input::-webkit-search-cancel-button { display: none; }
.gsearch button {
  background: none; border: none; color: var(--txt3);
  font-size: 15px; cursor: pointer; line-height: 1;
  width: 40px; height: 40px; flex-shrink: 0;
  display: flex; align-items: center; justify-content: center;
  border-radius: 8px;
}
.gsearch button:active { background: rgba(255, 255, 255, .08); }
.gsearch button:disabled { opacity: .35; }
</style>
