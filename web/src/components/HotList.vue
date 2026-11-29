<script setup>
/**
 * 热门股榜 —— 用户打开 App 第一眼想看的「今天哪些票在涨」
 *
 * 关键：这个榜单**不限于涨停股**，按趋势分排序。
 * 九阳股份这种 20 日 +89.8%、一次涨停都没有的票，在这里排第一。
 */
import { ref, computed } from 'vue'
import { fmtPct, fmtNum } from '../api'

const props = defineProps({
  mx: { type: Object, default: null },
  ztLimit: { type: Number, default: 5 },
})

const emit = defineEmits(['open'])
const showAll = ref(false)
const showZt = ref(false)

const hot = computed(() => props.mx?.hot || [])
const shown = computed(() => (showAll.value ? hot.value : hot.value.slice(0, 8)))

const LV = {
  safe: null,
  near: { txt: '卡异动', cls: 'warn' },
  triggered: { txt: '异动', cls: 'hot' },
  super: { txt: '停牌风险', cls: 'danger' },
}
</script>

<template>
  <div class="card">
    <div class="card-hd">
      🔥 热门股
      <span class="tag">趋势排序 · 不限涨停</span>
      <span class="spacer" />
      <span class="tag">{{ mx?.counts?.hot || 0 }} 只</span>
    </div>

    <div class="card-bd">
      <div v-if="!hot.length" class="empty" style="padding:16px 0">
        <div class="t">趋势数据未就绪</div>
        <div class="s">需跑 momentum.py --refresh</div>
      </div>

      <template v-else>
        <div v-for="(r, i) in shown" :key="r.code" class="hrow" @click="emit('open', r.code)">
          <div class="rk" :class="{ top: i < 3 }">{{ i + 1 }}</div>
          <div class="mid">
            <div class="l1">
              <span class="nm">{{ r.name }}</span>
              <span class="cd num">{{ r.code }}</span>
              <span v-if="r.in_zt" class="badge hot">涨停</span>
              <span v-if="LV[r.level]" class="badge" :class="LV[r.level].cls">{{ LV[r.level].txt }}</span>
            </div>
            <div class="l2">
              <span>今 <b :class="(r.chg || 0) >= 0 ? 'up' : 'dn'">{{ fmtPct(r.chg) }}</b></span>
              <span>20日 <b :class="(r.chg20 || 0) >= 0 ? 'up' : 'dn'">{{ fmtPct(r.chg20) }}</b></span>
              <span>成交 <b>{{ fmtNum(r.amt, 0) }}</b>亿</span>
            </div>
          </div>
          <div class="sc num">{{ fmtNum(r.score, 0) }}</div>
        </div>

        <button v-if="hot.length > 8" class="more" @click="showAll = !showAll">
          {{ showAll ? '收起' : `展开全部 ${hot.length} 只 ›` }}
        </button>
      </template>
    </div>
  </div>
</template>

<style scoped>
.hrow {
  display: flex; align-items: center; gap: 10px;
  padding: 10px 0; border-bottom: 1px solid rgba(35, 45, 58, .55);
  cursor: pointer;
}
.hrow:last-of-type { border-bottom: none; }
.hrow:active { opacity: .75; }
.rk {
  width: 20px; height: 20px; flex-shrink: 0; border-radius: 5px;
  display: flex; align-items: center; justify-content: center;
  font-size: 10.5px; font-weight: 700;
  background: var(--surface2); color: var(--txt3);
}
.rk.top { background: rgba(240, 82, 74, .18); color: var(--up); }
.mid { flex: 1; min-width: 0; }
.l1 { display: flex; align-items: baseline; gap: 6px; flex-wrap: wrap; }
.l1 .nm { font-size: 14px; font-weight: 650; }
.l1 .cd { font-size: 10.5px; color: var(--txt3); }
.l2 {
  display: flex; gap: 10px; flex-wrap: wrap;
  font-size: 11.5px; color: var(--txt3); margin-top: 3px;
}
.l2 b { color: var(--txt); font-weight: 600; }
.l2 b.up { color: var(--up); }
.l2 b.dn { color: var(--down); }
.sc { font-size: 14px; font-weight: 700; color: var(--info); flex-shrink: 0; }
.badge.danger { background: rgba(240, 82, 74, .2); color: var(--up); font-weight: 700; }
.more {
  display: block; width: 100%; margin-top: 10px; padding: 9px;
  background: var(--surface2); border: 1px solid var(--line2);
  border-radius: 9px; color: var(--txt2); font-size: 12px;
  font-family: inherit; cursor: pointer;
}
.more:active { opacity: .7; }
</style>
