<script setup>
import { fmtNum } from '../api'

defineProps({
  concepts: { type: Array, default: () => [] },
  limit: { type: Number, default: 12 },
})
</script>

<template>
  <div class="card">
    <div class="card-hd">
      🏷️ 所属概念
      <span class="spacer" />
      <span class="tag">{{ concepts.length }} 个</span>
    </div>
    <div class="card-bd">
      <div v-if="!concepts.length" class="empty" style="padding:16px 0">
        <div class="t">无概念归属</div>
        <div class="s">概念数据每日 08:00 刷新</div>
      </div>

      <div
        v-for="c in concepts.slice(0, limit)"
        :key="c.name"
        class="crow"
        :class="{ hot: c.is_hot }"
      >
        <span class="fire">{{ c.is_hot ? '🔥' : '' }}</span>
        <span class="nm">{{ c.name }}</span>
        <span class="meta">
          <span v-if="c.n_zt">涨停 <b>{{ c.n_zt }}</b> 家</span>
          <span v-if="c.n_zt" class="rt" :class="{ strong: c.ratio >= 20 }">{{ fmtNum(c.ratio) }}%</span>
          <span v-if="c.rank" class="rk" :class="{ top: c.rank <= 10 }">#{{ c.rank }}</span>
          <span v-if="!c.n_zt" class="cold">今日无涨停</span>
        </span>
      </div>

      <div v-if="concepts.some(c => c.is_hot)" class="hint">
        🔥 = 当日涨停强度前 15 名或涨停率 ≥20%，是资金正在炒的方向
      </div>
    </div>
  </div>
</template>

<style scoped>
.crow {
  display: flex; align-items: center; gap: 8px;
  padding: 8px 0; border-bottom: 1px solid rgba(35, 45, 58, .5);
  font-size: 13px;
}
.crow:last-of-type { border-bottom: none; }
.crow .fire { width: 15px; font-size: 11px; flex-shrink: 0; }
.crow .nm { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.crow.hot .nm { font-weight: 650; color: var(--txt); }
.crow:not(.hot) .nm { color: var(--txt2); }
.crow .meta {
  display: flex; gap: 8px; align-items: baseline;
  font-size: 11px; color: var(--txt3); flex-shrink: 0;
}
.crow .meta b { color: var(--txt); font-weight: 600; }
.crow .rt { font-variant-numeric: tabular-nums; }
.crow .rt.strong { color: var(--warn); font-weight: 600; }
.crow .rk {
  font-variant-numeric: tabular-nums; padding: 0 4px;
  border-radius: 3px; background: var(--surface2);
}
.crow .rk.top { background: rgba(240, 82, 74, .16); color: var(--up); }
.crow .cold { color: var(--txt3); }
.hint {
  margin-top: 10px; font-size: 11px; color: var(--txt3); line-height: 1.6;
  padding-top: 9px; border-top: 1px dashed var(--line2);
}
</style>
