<script setup>
import { computed } from 'vue'
import { fmtNum } from '../api'

const props = defineProps({
  s: { type: Object, required: true },
  verdict: { type: String, default: '' },
})

const scoreClass = computed(() => {
  const v = props.s.score || 0
  return v > 0 ? 'pos' : v < 0 ? 'neg' : 'zero'
})
</script>

<template>
  <div class="stage">
    <div class="row1">
      <span class="name">{{ s.stage }}</span>
      <span class="score" :class="scoreClass">
        情绪分 {{ s.score > 0 ? '+' : '' }}{{ s.score }}
      </span>
    </div>

    <div class="posline">
      <span>仓位上限</span>
      <b>{{ Math.round((s.position_max || 0) * 100) }}%</b>
      <span>·</span>
      <span>涨停 {{ s.n_zt }} 家</span>
      <span>·</span>
      <span>炸板率 {{ fmtNum(s.break_rate) }}%</span>
      <span>·</span>
      <span>最高 {{ s.max_board }} 板</span>
    </div>

    <div class="verdict">{{ verdict }}</div>
    <div class="mode">战法：{{ s.mode }}</div>
  </div>
</template>
