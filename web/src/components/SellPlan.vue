<script setup>
/**
 * 卖点/离场条件
 *
 * 之前只有「-5% 止损」，那是兜底不是策略。
 * 短线交易里卖出决策比买入更重要。
 */
const props = defineProps({
  plan: { type: Array, default: () => [] },
})

const P = {
  high: { cls: 'high', icon: '🔴', txt: '立即' },
  mid: { cls: 'mid', icon: '🟡', txt: '盘中' },
  low: { cls: 'low', icon: '⚪', txt: '观察' },
}
</script>

<template>
  <div class="card sell">
    <div class="card-hd">
      🚪 卖点 / 离场条件
      <span class="spacer" />
      <span class="tag">{{ plan.length }} 条</span>
    </div>
    <div class="card-bd">
      <div v-if="!plan.length" class="empty" style="padding:14px 0">
        <div class="t">暂无明确卖点</div>
        <div class="s">仍按 -5% 铁律止损</div>
      </div>
      <div v-for="(x, i) in plan" :key="i" class="sitem" :class="x.priority">
        <div class="l1">
          <span class="pri">{{ (P[x.priority] || {}).txt }}</span>
          <span class="when">{{ x.when }}</span>
        </div>
        <div class="act">→ {{ x.action }}</div>
        <div class="why">{{ x.why }}</div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.card.sell { border-color: rgba(224, 163, 58, .3); }
.sitem {
  padding: 9px 0 9px 11px;
  border-bottom: 1px solid rgba(35, 45, 58, .5);
  border-left: 2px solid var(--line2);
  margin-left: 2px;
}
.sitem:last-of-type { border-bottom: none; }
.sitem.high { border-left-color: var(--up); }
.sitem.mid { border-left-color: var(--warn); }
.sitem.low { border-left-color: var(--txt3); }
.l1 { display: flex; align-items: baseline; gap: 7px; flex-wrap: wrap; }
.pri {
  font-size: 10px; font-weight: 700; padding: 0 6px; border-radius: 4px;
  background: var(--surface2); color: var(--txt3); flex-shrink: 0;
}
.sitem.high .pri { background: rgba(240, 82, 74, .16); color: var(--up); }
.sitem.mid .pri { background: rgba(224, 163, 58, .16); color: var(--warn); }
.when { font-size: 12.5px; color: var(--txt); line-height: 1.55; }
.act { font-size: 12.5px; font-weight: 650; color: var(--up); margin-top: 3px; }
.why { font-size: 11px; color: var(--txt3); margin-top: 3px; line-height: 1.55; }
</style>
