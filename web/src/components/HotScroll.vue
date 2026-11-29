<script setup>
/**
 * 热门股 —— 横向滑动卡片
 *
 * 为什么横向：竖向列表 8 只占 639px，需要滚半屏才能看完。
 * 横向卡片一屏能露出 3.5 张，手指一划就看完了，首屏可以压缩到 1 屏内。
 */
import { computed, ref } from 'vue'
import { fmtPct, fmtNum } from '../api'

const props = defineProps({
  mx: { type: Object, default: null },
  limit: { type: Number, default: 12 },
})

const emit = defineEmits(['open'])

const LV = {
  safe: null,
  near: { txt: '卡异动', cls: 'warn' },
  triggered: { txt: '异动', cls: 'hot' },
  super: { txt: '停牌风险', cls: 'danger' },
}

const list = computed(() => (props.mx?.hot || []).slice(0, props.limit))

/* 标题栏/卡片边缘上横滑 → 也滚动内部卡片，消除"死区" */
const scrollEl = ref(null)
let sx = 0, sy = 0, sl = 0, active = false

function onCardTouchStart(e) {
  const el = scrollEl.value
  if (!el || e.touches.length !== 1) return
  const t = e.touches[0]
  // 手指已经在滚动区里 → 让滚动区自己处理
  if (e.target.closest && e.target.closest('.scroll')) { active = false; return }
  sx = t.clientX
  sy = t.clientY
  sl = el.scrollLeft
  active = true
}

function onCardTouchMove(e) {
  if (!active) return
  const el = scrollEl.value
  if (!el || e.touches.length !== 1) return
  const t = e.touches[0]
  const dx = t.clientX - sx
  const dy = t.clientY - sy
  if (Math.abs(dy) > Math.abs(dx) && Math.abs(dy) > 10) { active = false; return }
  el.scrollLeft = sl - dx
}

function onCardTouchEnd() {
  active = false
}
</script>

<template>
  <div
    class="card"
    data-noswipe
    @touchstart.passive="onCardTouchStart"
    @touchmove="onCardTouchMove"
    @touchend="onCardTouchEnd"
    @touchcancel="onCardTouchEnd"
  >
    <div class="card-hd">
      🔥 热门股
      <span class="tag">趋势排序</span>
      <span class="spacer" />
      <span class="tag">{{ mx?.counts?.hot || 0 }} 只 · 左右滑动</span>
    </div>

    <div ref="scrollEl" class="scroll">
      <div
        v-for="(r, i) in list"
        :key="r.code"
        class="hcard"
        @click="emit('open', r.code)"
      >
        <div class="top">
          <span class="rk" :class="{ top: i < 3 }">{{ i + 1 }}</span>
          <span class="nm">{{ r.name }}</span>
        </div>
        <div class="tags">
          <span v-if="r.in_zt" class="b hot">涨停</span>
          <span v-if="LV[r.level]" class="b" :class="LV[r.level].cls">{{ LV[r.level].txt }}</span>
        </div>
        <div class="chg num" :class="(r.chg || 0) >= 0 ? 'up' : 'dn'">{{ fmtPct(r.chg) }}</div>
        <div class="row">
          <span class="k">20日</span>
          <span class="v num" :class="(r.chg20 || 0) >= 0 ? 'up' : 'dn'">{{ fmtPct(r.chg20) }}</span>
        </div>
        <div class="row">
          <span class="k">成交</span>
          <span class="v num">{{ fmtNum(r.amt, 0) }}亿</span>
        </div>
        <div class="sc num">{{ fmtNum(r.score, 0) }}</div>
      </div>

      <div v-if="!list.length" class="empty" style="padding:20px 14px">
        <div class="t">趋势数据未就绪</div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.scroll {
  display: flex; gap: 10px; overflow-x: auto;
  padding: 12px 14px 14px;
  scroll-snap-type: x proximity;
  -webkit-overflow-scrolling: touch;
}
.scroll::-webkit-scrollbar { display: none; }

.hcard {
  flex: 0 0 118px; scroll-snap-align: start;
  background: var(--surface2);
  border: 1px solid var(--line2);
  border-radius: 11px;
  padding: 10px;
  cursor: pointer;
  position: relative;
}
.hcard:active { opacity: .75; }
.hcard .top { display: flex; align-items: baseline; gap: 5px; }
.hcard .rk {
  width: 17px; height: 17px; border-radius: 5px; flex-shrink: 0;
  display: inline-flex; align-items: center; justify-content: center;
  font-size: 10.5px; font-weight: 700;
  background: var(--line2); color: var(--txt3);
}
.hcard .rk.top { background: rgba(240, 82, 74, .2); color: var(--up); }
.hcard .nm {
  font-size: 12.5px; font-weight: 650; white-space: nowrap;
  overflow: hidden; text-overflow: ellipsis;
}
.hcard .tags { display: flex; gap: 4px; margin-top: 5px; min-height: 15px; flex-wrap: wrap; }
.b { font-size: 10px; padding: 1px 5px; border-radius: 4px; font-weight: 700; line-height: 15px; }
.b.hot { background: rgba(240, 82, 74, .18); color: var(--up); }
.b.warn { background: rgba(224, 163, 58, .18); color: var(--warn); }
.b.danger { background: rgba(240, 82, 74, .26); color: var(--up); }
.hcard .chg { font-size: 17px; font-weight: 700; margin: 6px 0 4px; }
.hcard .chg.up { color: var(--up); }
.hcard .chg.dn { color: var(--down); }
.hcard .row {
  display: flex; justify-content: space-between; align-items: baseline;
  font-size: 10.5px; margin-top: 2px;
}
.hcard .row .k { color: var(--txt3); }
.hcard .row .v { font-weight: 600; }
.hcard .row .v.up { color: var(--up); }
.hcard .row .v.dn { color: var(--down); }
.hcard .sc {
  position: absolute; top: 8px; right: 9px;
  font-size: 10px; font-weight: 700; color: var(--info); opacity: .8;
}
</style>
