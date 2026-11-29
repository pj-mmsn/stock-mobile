<script setup>
import { computed } from 'vue'

const props = defineProps({
  ladder: { type: Object, default: () => ({}) },
})

const rows = computed(() => {
  const L = props.ladder || {}
  const keys = Object.keys(L).map(Number).sort((a, b) => b - a)
  const max = Math.max(1, ...keys.map(k => L[k]))
  return keys.map(k => ({
    n: k,
    cnt: L[k],
    w: Math.max(3, (L[k] / max) * 100),
    hi: k >= 3,
  }))
})
</script>

<template>
  <div v-if="rows.length" class="ladder">
    <div v-for="r in rows" :key="r.n" class="row">
      <div class="lb num">{{ r.n }}板</div>
      <div class="track">
        <div class="fill" :class="{ hi: r.hi }" :style="{ width: r.w + '%' }" />
      </div>
      <div class="ct num">{{ r.cnt }}</div>
    </div>
  </div>
</template>
