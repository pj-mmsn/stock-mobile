<script setup>
import { fmtNum } from '../api'

defineProps({
  main: { type: Array, default: () => [] },
  excludedCount: { type: Number, default: 0 },
  excludedTop: { type: Array, default: () => [] },
  // bare = 被外部折叠卡包裹时，不重复画卡片外壳与标题
  bare: { type: Boolean, default: false },
})
</script>

<template>
  <div :class="bare ? 'bare-wrap' : 'card'">
    <div v-if="!bare" class="card-hd">
      🏭 行业板块
      <span class="tag">辅助</span>
      <span class="spacer" />
      <span class="tag">排除 {{ excludedCount }} 个杂毛</span>
    </div>
    <div class="card-bd">
      <div v-if="!main.length" class="empty">
        <div class="ico">—</div>
        <div class="t">无合格行业</div>
        <div class="s">行业维度参考，主线看概念</div>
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
