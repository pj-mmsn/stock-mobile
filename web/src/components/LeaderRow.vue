<script setup>
import { fmtNum } from '../api'

defineProps({
  l: { type: Object, required: true },
  rank: { type: Number, default: 0 },
})

const emit = defineEmits(['open'])

function sealText(l) {
  const v = l.first_min
  if (v == null) return '—'
  return v <= 0.5 ? '集合竞价' : Math.round(v) + '分'
}
function trText(l) {
  return l.turnover == null ? '—' : Math.round(l.turnover) + '%'
}
</script>

<template>
  <div class="row tappable" @click="emit('open', l.code)">
    <div class="rank" :class="{ top: rank <= 1 }">{{ rank || 1 }}</div>
    <div class="main">
      <div class="t1">
        {{ l.name }}
        <span class="code num">{{ l.code }}</span>
        <span class="badge" :class="l.limit_count >= 3 ? 'hot' : 'gray'">{{ l.limit_count }}板</span>
      </div>
      <div class="t2">
        <span>封单比 <b>{{ fmtNum(l.seal_ratio, 2) }}%</b></span>
        <span>封板 <b>{{ sealText(l) }}</b></span>
        <span>开板 <b>{{ l.break_count }}</b></span>
        <span>换手 <b>{{ trText(l) }}</b></span>
        <span>可买 <b>{{ fmtNum(l.tradeable, 2) }}</b></span>
      </div>
    </div>
    <div class="side">
      <div class="big num" style="color:var(--info)">{{ fmtNum(l.strength, 1) }}</div>
      <div class="small">强度</div>
    </div>
  </div>
</template>
