<script setup>
import { fmtNum } from '../api'

defineProps({
  main: { type: Array, default: () => [] },
  excludedCount: { type: Number, default: 0 },
  excludedTop: { type: Array, default: () => [] },
})
</script>

<template>
  <div class="card">
    <div class="card-hd">
      🔥 主线板块
      <span class="tag">Gate 1</span>
      <span class="spacer" />
      <span class="tag">排除 {{ excludedCount }} 个杂毛</span>
    </div>
    <div class="card-bd">
      <div v-if="!main.length" class="empty">
        <div class="ico">—</div>
        <div class="t">无合格主线</div>
        <div class="s">需要涨停 ≥5 家 且 有连板股</div>
      </div>

      <template v-else>
        <div v-for="(m, i) in main" :key="m.industry" class="row">
          <div class="rank" :class="{ top: i === 0 }">{{ m.rank || i + 1 }}</div>
          <div class="main">
            <div class="t1">{{ m.industry }}</div>
            <div class="t2">
              <span>涨停 <b>{{ m.n_zt }}</b></span>
              <span>最高 <b>{{ m.max_board }}</b> 板</span>
              <span>连板 <b>{{ m.n_lian }}</b></span>
              <span>封单 <b>{{ fmtNum(m.seal_sum, 1) }}</b> 亿</span>
            </div>
          </div>
          <div class="side">
            <div class="big num" style="color:var(--info)">{{ fmtNum(m.score, 1) }}</div>
            <div class="small">强度</div>
          </div>
        </div>

        <div v-if="excludedTop.length" style="margin-top:11px;font-size:11.5px;color:var(--txt3)">
          被排除：
          <template v-for="(e, i) in excludedTop" :key="e.industry">
            {{ e.industry }}({{ e.n_zt }}家/{{ e.max_board }}板)<span v-if="i < excludedTop.length - 1">、</span>
          </template>
        </div>
      </template>
    </div>
  </div>
</template>
