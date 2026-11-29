<script setup>
/**
 * 主线概念榜 —— 作战计划的核心
 *
 * A 股炒的是概念不是行业。按「涨停家数 × 涨停率 × 连板高度」排序。
 * 默认只显示前 4 个（一张卡占两屏没人看），可展开全部。
 */
import { ref, computed } from 'vue'
import { fmtNum } from '../api'

const props = defineProps({
  concepts: { type: Array, default: () => [] },
  total: { type: Number, default: 0 },
  available: { type: Boolean, default: true },
})

const emit = defineEmits(['open'])

const expanded = ref(false)
const shown = computed(() =>
  expanded.value ? props.concepts : props.concepts.slice(0, 4)
)
</script>

<template>
  <div class="card">
    <div class="card-hd">
      🏷️ 主线概念
      <span class="tag">Gate 1</span>
      <span class="spacer" />
      <span class="tag">{{ total }} 个在涨</span>
    </div>

    <div class="card-bd">
      <div v-if="!available" class="empty">
        <div class="ico">—</div>
        <div class="t">概念数据未就绪</div>
        <div class="s">需先跑 concepts.py --refresh</div>
      </div>

      <div v-else-if="!concepts.length" class="empty">
        <div class="ico">—</div>
        <div class="t">今日无集中爆发的概念</div>
        <div class="s">涨停 ≥5 家的概念为零，说明没有主线</div>
      </div>

      <template v-else>
        <div v-for="c in shown" :key="c.name" class="cbox">
          <div class="line1">
            <span class="rk" :class="{ top: c.rank <= 3 }">{{ c.rank }}</span>
            <span class="nm">{{ c.name }}</span>
            <span class="sc num">{{ fmtNum(c.score, 1) }}</span>
          </div>
          <div class="line2">
            <span class="pill hot">涨停 {{ c.n_zt }} 家</span>
            <span class="pill" :class="c.ratio >= 20 ? 'hot' : 'gray'">涨停率 {{ fmtNum(c.ratio) }}%</span>
            <span v-if="c.n_lian" class="pill gray">连板 {{ c.n_lian }}</span>
            <span v-if="c.max_board >= 2" class="pill warn">最高 {{ c.max_board }} 板</span>
          </div>
          <div v-if="c.top && c.top.length" class="line3">
            <button
              v-for="t in c.top.slice(0, 4)"
              :key="t.code"
              class="chip"
              @click="emit('open', t.code)"
            >
              {{ t.name }}
              <b v-if="t.lc >= 2" class="lc">{{ t.lc }}板</b>
            </button>
          </div>
        </div>

        <button v-if="concepts.length > 4" class="more" @click="expanded = !expanded">
          {{ expanded ? '收起' : '展开全部 ' + concepts.length + ' 个 ›' }}
        </button>
      </template>
    </div>
  </div>
</template>

<style scoped>
.cbox { padding: 10px 0; border-bottom: 1px solid rgba(35, 45, 58, .55); }
.cbox:last-of-type { border-bottom: none; }
.line1 { display: flex; align-items: baseline; gap: 8px; }
.line1 .rk {
  width: 19px; height: 19px; flex-shrink: 0; border-radius: 5px;
  display: inline-flex; align-items: center; justify-content: center;
  font-size: 10.5px; font-weight: 700;
  background: var(--surface2); color: var(--txt3);
}
.line1 .rk.top { background: rgba(240, 82, 74, .18); color: var(--up); }
.line1 .nm {
  font-size: 15px; font-weight: 650; flex: 1; min-width: 0;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.line1 .sc { font-size: 14px; font-weight: 700; color: var(--info); }
.line2 {
  display: flex; flex-wrap: wrap; gap: 6px; align-items: center;
  margin-top: 6px; padding-left: 27px;
}
.pill { font-size: 10.5px; padding: 1px 6px; border-radius: 4px; font-weight: 600; }
.pill.hot { background: rgba(240, 82, 74, .16); color: var(--up); }
.pill.warn { background: rgba(224, 163, 58, .16); color: var(--warn); }
.pill.gray { background: var(--surface2); color: var(--txt3); }
.line3 {
  display: flex; flex-wrap: wrap; gap: 6px; align-items: center;
  margin-top: 7px; padding-left: 27px;
}
.chip {
  display: inline-flex; align-items: center; gap: 4px;
  font-size: 11.5px; padding: 2px 8px; border-radius: 10px;
  background: var(--surface2); border: 1px solid var(--line2);
  color: var(--txt2); cursor: pointer; font-family: inherit;
}
.chip:active { opacity: .7; }
.chip .lc { color: var(--up); font-weight: 700; font-size: 10.5px; }
.more {
  display: block; width: 100%; margin-top: 10px; padding: 9px;
  background: var(--surface2); border: 1px solid var(--line2);
  border-radius: 9px; color: var(--txt2); font-size: 12px;
  font-family: inherit; cursor: pointer;
}
.more:active { opacity: .7; }
</style>
