<script setup>
import { computed } from 'vue'
import { route, go, TABS, currentTab } from './router'
import { sheetOpen } from './sheet'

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
</script>

<template>
  <header class="topbar">
    <h1>{{ currentTab.label }}</h1>
    <span class="meta">短线作战台</span>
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
