<script setup>
/**
 * 概念生命周期榜
 *
 * 用户要的：「不能只看到哪些概念是火的，还要知道哪些在上涨、哪些在衰退」
 *
 * 阶段：启动 → 发酵 → 高潮 → 退潮
 * 数据来源：每日收盘后落库的概念强度快照（sm:concept_hist）
 */
import { computed } from 'vue'

const props = defineProps({
  lc: { type: Object, default: null },
})

const emit = defineEmits(['open'])

const STAGE = {
  启动: { cls: 'good', icon: '🚀' },
  发酵: { cls: 'hot', icon: '🔥' },
  高潮: { cls: 'warn', icon: '⚠️' },
  平稳: { cls: 'gray', icon: '·' },
  走弱: { cls: 'warn', icon: '↘' },
  退潮: { cls: 'bad', icon: '🛑' },
  无涨停: { cls: 'gray', icon: '—' },
}

const items = computed(() => props.lc?.items || [])
const maxSeq = computed(() => {
  let m = 1
  items.value.forEach((x) => (x.seq || []).forEach((v) => { if (v > m) m = v }))
  return m
})

const groups = computed(() => {
  const g = { 上涨: [], 衰退: [] }
  items.value.forEach((x) => {
    if (x.stage === '启动' || x.stage === '发酵') g.上涨.push(x)
    else if (x.stage === '退潮' || x.stage === '走弱') g.衰退.push(x)
    else g[x.stage] = g[x.stage] || []
    if (x.stage === '高潮' || x.stage === '平稳') (g[x.stage] = g[x.stage] || []).push(x)
  })
  return g
})
</script>

<template>
  <div class="card">
    <div class="card-hd">
      📈 概念生命周期
      <span class="tag">哪些在涨 / 哪些在退</span>
      <span class="spacer" />
      <span v-if="lc?.span" class="tag">{{ lc.span }}</span>
    </div>

    <div class="card-bd">
      <div v-if="!lc?.available" class="empty" style="padding:16px 0">
        <div class="ico">⏳</div>
        <div class="t">生命周期数据积累中</div>
        <div class="s">{{ lc?.note || '每日收盘后自动记录概念强度快照' }}</div>
      </div>

      <template v-else>
        <div v-for="x in items" :key="x.name" class="lcrow">
          <div class="l">
            <div class="l1">
              <span class="ico">{{ (STAGE[x.stage] || {}).icon || '·' }}</span>
              <span class="nm">{{ x.name }}</span>
              <span class="stg" :class="(STAGE[x.stage] || {}).cls || 'gray'">{{ x.stage }}</span>
            </div>
            <div class="l2">{{ x.why }}</div>
          </div>
          <div class="r">
            <div class="n num">{{ x.n_zt }}</div>
            <div class="delta num" :class="x.delta >= 0 ? 'up' : 'dn'">
              {{ x.delta > 0 ? '+' : '' }}{{ x.delta }}
            </div>
            <!-- 迷你走势 -->
            <div class="spark">
              <i
                v-for="(v, i) in x.seq"
                :key="i"
                :style="{ height: Math.max(2, (v / maxSeq) * 16) + 'px' }"
                :class="{ last: i === x.seq.length - 1 }"
              />
            </div>
          </div>
        </div>

        <div class="hint">
          启动/发酵 = 值得关注；高潮 = 一致性耗尽风险；退潮/走弱 = 不碰<br>
          数据每天收盘后自动记录，需要连续 3~5 个交易日才有意义
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.lcrow {
  display: flex; align-items: center; gap: 10px;
  padding: 9px 0; border-bottom: 1px solid rgba(35, 45, 58, .5);
}
.lcrow:last-of-type { border-bottom: none; }
.l { flex: 1; min-width: 0; }
.l1 { display: flex; align-items: baseline; gap: 6px; }
.l1 .ico { font-size: 11px; width: 14px; }
.l1 .nm { font-size: 14px; font-weight: 650; }
.stg { font-size: 10px; padding: 1px 6px; border-radius: 4px; font-weight: 700; }
.stg.good { background: rgba(47, 184, 122, .16); color: var(--down); }
.stg.hot { background: rgba(240, 82, 74, .16); color: var(--up); }
.stg.warn { background: rgba(224, 163, 58, .16); color: var(--warn); }
.stg.bad { background: rgba(240, 82, 74, .2); color: var(--up); }
.stg.gray { background: var(--surface2); color: var(--txt3); }
.l2 { font-size: 11px; color: var(--txt3); margin-top: 3px; line-height: 1.5; }
.r { text-align: right; flex-shrink: 0; display: flex; flex-direction: column; align-items: flex-end; gap: 2px; }
.r .n { font-size: 15px; font-weight: 700; color: var(--txt); }
.r .delta { font-size: 10.5px; font-weight: 600; }
.r .delta.up { color: var(--up); }
.r .delta.dn { color: var(--down); }
.spark { display: flex; align-items: flex-end; gap: 2px; height: 16px; }
.spark i { width: 3px; background: var(--line2); border-radius: 1px; }
.spark i.last { background: var(--info); }
.hint {
  margin-top: 11px; padding-top: 9px; border-top: 1px dashed var(--line2);
  font-size: 10.5px; color: var(--txt3); line-height: 1.7;
}
</style>
