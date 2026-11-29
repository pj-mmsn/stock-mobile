<script setup>
defineProps({
  x: { type: Object, required: true },
})

const emit = defineEmits(['open'])
</script>

<template>
  <div class="entry">
    <div class="entry-hd">
      <span class="nm">{{ x.name }}</span>
      <span class="cd num">{{ x.code }}</span>
      <span class="badge hot">{{ x.limit_count }}板</span>
      <span class="pos">≤{{ Math.round((x.position || 0) * 100) }}%</span>
    </div>

    <div class="entry-bd">
      <div v-for="(e, i) in x.entries" :key="i">
        <div class="cond">
          <span class="tag go">{{ e.type }}</span>
          <div class="tx">{{ e.trigger }}</div>
        </div>
        <div class="cond">
          <span class="tag no">失效</span>
          <div class="tx dim">{{ e.invalid }}</div>
        </div>
        <div v-if="e.note" class="cond">
          <span class="tag why">依据</span>
          <div class="tx dim">{{ e.note }}</div>
        </div>
      </div>

      <div class="stop">
        <span>止损（-5% 铁律）</span>
        <b class="num">{{ x.stop_loss ?? '—' }}</b>
      </div>

      <button class="btn primary" style="margin-top:11px" @click="emit('open', x.code)">
        查看个股诊断 ›
      </button>
    </div>
  </div>
</template>
