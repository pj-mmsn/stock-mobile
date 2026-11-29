<script setup>
/**
 * 龙虎榜席位卡
 *
 * 龙虎榜的唯一价值：告诉你「昨天买这只票的是谁」。
 *   - 北向/外资买  → 有基本面锚，次日相对抗跌
 *   - 游资买      → 短线接力资金，次日看情绪
 *   - 拉萨天团买   → 散户+量化大本营，筹码分散，大概率冲高回落
 * T+1 数据，只对「明天怎么处理」有用，对「今天买什么」没用。
 */
import { computed } from 'vue'

const props = defineProps({
  lhb: { type: Object, default: null },
})

const TYPE_STYLE = {
  '北向资金': { cls: 'info', desc: '外资通道' },
  '外资': { cls: 'info', desc: 'QFII/投行' },
  '机构自营': { cls: 'ok', desc: '机构资金' },
  '游资': { cls: 'hot', desc: '短线接力' },
  '量化/散户': { cls: 'warn', desc: '筹码分散' },
  '一般营业部': { cls: 'gray', desc: '普通席位' },
}

const rows = computed(() => {
  const t = props.lhb?.types || {}
  return Object.entries(t)
    .map(([k, v]) => ({
      name: k,
      net: v,
      ...(TYPE_STYLE[k] || { cls: 'gray', desc: '' }),
    }))
    .filter((r) => Math.abs(r.net) > 0)
    .sort((a, b) => Math.abs(b.net) - Math.abs(a.net))
})

const verdict = computed(() => {
  const t = props.lhb?.types || {}
  const big = (k) => Math.abs((t[k] || 0)) / 1e8
  if (big('北向资金') >= 0.5 || big('外资') >= 0.5) return { txt: '外资/北向大额买入，有基本面锚', cls: 'ok' }
  if (big('游资') >= 0.3) return { txt: '游资接力，次日看情绪', cls: 'hot' }
  if (big('量化/散户') >= 0.3 && (t['北向资金'] || 0) <= 0) return { txt: '拉萨天团/量化为主，筹码分散，谨慎追高', cls: 'warn' }
  if (big('机构自营') >= 0.3) return { txt: '机构资金参与', cls: 'ok' }
  return null
})

function wan(v) {
  const n = Number(v || 0) / 1e4
  return (n > 0 ? '+' : '') + n.toFixed(0) + '万'
}
</script>

<template>
  <div class="card">
    <div class="card-hd">
      🐉 龙虎榜席位
      <span class="spacer" />
      <span class="tag">T+1 · {{ lhb?.date || '—' }}</span>
    </div>

    <div class="card-bd">
      <div v-if="!lhb" class="empty" style="padding:16px 0">
        <div class="t">今日未上龙虎榜</div>
        <div class="s">只有异动股票才有龙虎榜披露</div>
      </div>

      <template v-else>
        <div class="total">
          <span>净买入</span>
          <b :style="{ color: (lhb.net_total || 0) >= 0 ? 'var(--up)' : 'var(--down)' }">
            {{ wan(lhb.net_total) }}
          </b>
          <span class="n">{{ lhb.n_seats || 0 }} 个席位</span>
        </div>

        <div v-if="verdict" class="judge" :class="verdict.cls">{{ verdict.txt }}</div>

        <div v-for="r in rows" :key="r.name" class="trow">
          <span class="tagx" :class="r.cls">{{ r.name }}</span>
          <span class="desc">{{ r.desc }}</span>
          <span class="net num" :style="{ color: r.net >= 0 ? 'var(--up)' : 'var(--down)' }">
            {{ wan(r.net) }}
          </span>
        </div>

        <details class="seats">
          <summary>展开前 10 个营业部明细</summary>
          <div v-for="(s, i) in (lhb.seats || [])" :key="i" class="srow">
            <span class="sn">{{ s.seat }}</span>
            <span class="snet num" :style="{ color: s.net >= 0 ? 'var(--up)' : 'var(--down)' }">
              {{ wan(s.net) }}
            </span>
          </div>
        </details>

        <div class="hint">
          龙虎榜是 T+1 数据，只说明「昨天买的是谁」，不代表明天会涨。
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.total {
  display: flex; align-items: baseline; gap: 9px;
  font-size: 12.5px; color: var(--txt2); padding-bottom: 10px;
}
.total b { font-size: 17px; font-weight: 700; font-variant-numeric: tabular-nums; }
.total .n { margin-left: auto; font-size: 11px; color: var(--txt3); }
.judge {
  padding: 8px 11px; border-radius: 8px; font-size: 12.5px;
  margin-bottom: 10px; line-height: 1.5;
}
.judge.ok { background: rgba(47, 184, 122, .12); color: var(--down); }
.judge.hot { background: rgba(240, 82, 74, .12); color: var(--up); }
.judge.warn { background: rgba(224, 163, 58, .12); color: var(--warn); }
.trow {
  display: flex; align-items: center; gap: 8px;
  padding: 7px 0; border-bottom: 1px solid rgba(35, 45, 58, .5);
  font-size: 12.5px;
}
.trow:last-of-type { border-bottom: none; }
.tagx { font-size: 10.5px; padding: 1px 7px; border-radius: 5px; font-weight: 600; flex-shrink: 0; }
.tagx.info { background: rgba(74, 158, 255, .14); color: var(--info); }
.tagx.ok { background: rgba(47, 184, 122, .16); color: var(--down); }
.tagx.hot { background: rgba(240, 82, 74, .16); color: var(--up); }
.tagx.warn { background: rgba(224, 163, 58, .16); color: var(--warn); }
.tagx.gray { background: var(--surface2); color: var(--txt3); }
.trow .desc { flex: 1; font-size: 11px; color: var(--txt3); }
.trow .net { font-weight: 700; }
.seats { margin-top: 11px; }
.seats summary {
  font-size: 11.5px; color: var(--txt3); cursor: pointer;
  padding: 6px 0; list-style: none;
}
.seats summary::-webkit-details-marker { display: none; }
.seats summary:before { content: '▸ '; }
.seats[open] summary:before { content: '▾ '; }
.srow {
  display: flex; gap: 10px; align-items: baseline;
  padding: 5px 0; font-size: 11px;
}
.srow .sn { flex: 1; color: var(--txt2); line-height: 1.5; word-break: break-all; }
.srow .snet { font-weight: 600; flex-shrink: 0; }
.hint {
  margin-top: 11px; padding-top: 9px; border-top: 1px dashed var(--line2);
  font-size: 10.5px; color: var(--txt3); line-height: 1.6;
}
</style>
