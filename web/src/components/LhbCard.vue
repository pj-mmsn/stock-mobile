<script setup>
/**
 * 龙虎榜席位卡（单日 + 多日分析）
 *
 * 龙虎榜唯一价值：告诉你「谁在买这只票」。
 *   机构连续 N 日净买 → 真建仓，不是一日游
 *   游资连续 N 日净买 → 短线接力中
 *   散户净买 / 机构净卖 → 筹码分散，危险
 * T+1 数据，只对「明天怎么处理」有用。
 */
import { computed } from 'vue'

const props = defineProps({
  lhb: { type: Object, default: null },
  analysis: { type: Object, default: null },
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
    .map(([k, v]) => ({ name: k, net: v, ...(TYPE_STYLE[k] || { cls: 'gray', desc: '' }) }))
    .filter((r) => Math.abs(r.net) > 0)
    .sort((a, b) => Math.abs(b.net) - Math.abs(a.net))
})

const a = computed(() => props.analysis || null)

const judge = computed(() => {
  const x = a.value
  if (!x) return null
  if (x.inst_streak >= 3) return { txt: `机构连续 ${x.inst_streak} 日净买入，真建仓`, cls: 'ok' }
  if (x.hot_streak >= 2) return { txt: `游资连续 ${x.hot_streak} 日净买，短线接力中`, cls: 'hot' }
  if (x.inst_net > 0 && x.retail_net < 0) return { txt: '机构买 + 散户卖，筹码在集中', cls: 'ok' }
  if (x.inst_net < 0 && x.retail_net > 0) return { txt: '机构卖 + 散户接，危险信号', cls: 'warn' }
  return null
})

const wan = (v) => {
  const n = Number(v || 0) / 1e4
  return (n > 0 ? '+' : '') + Math.round(n) + '万'
}
</script>

<template>
  <div class="card">
    <div class="card-hd">
      🐉 龙虎榜
      <span class="spacer" />
      <span class="tag">T+1 · {{ lhb?.date || '—' }}</span>
    </div>

    <div class="card-bd">
      <div v-if="!lhb && !a" class="empty" style="padding:16px 0">
        <div class="t">近期未上龙虎榜</div>
        <div class="s">只有异动股票才有龙虎榜披露</div>
      </div>

      <template v-else>
        <!-- 多日资金流向 -->
        <div v-if="a" class="multi">
          <div class="mhd">
            <span>近 6 日上榜 <b class="num">{{ a.days }}</b> 天</span>
          </div>
          <div class="mgrid">
            <div class="mc" :class="a.inst_net >= 0 ? 'up' : 'dn'">
              <div class="v num">{{ wan(a.inst_net) }}</div>
              <div class="k">机构<span v-if="a.inst_streak >= 2" class="stk">连续{{ a.inst_streak }}日</span></div>
            </div>
            <div class="mc" :class="a.hot_net >= 0 ? 'up' : 'dn'">
              <div class="v num">{{ wan(a.hot_net) }}</div>
              <div class="k">游资<span v-if="a.hot_streak >= 2" class="stk">连续{{ a.hot_streak }}日</span></div>
            </div>
            <div class="mc" :class="a.retail_net >= 0 ? 'up' : 'dn'">
              <div class="v num">{{ wan(a.retail_net) }}</div>
              <div class="k">散户/量化</div>
            </div>
          </div>
          <div v-if="judge" class="judge" :class="judge.cls">{{ judge.txt }}</div>
          <div v-if="a.verdict" class="vd">{{ a.verdict }}</div>
        </div>

        <!-- 当日明细 -->
        <template v-if="lhb">
          <div v-if="a" class="sep" />
          <div class="total">
            <span>当日净买入</span>
            <b :style="{ color: (lhb.net_total || 0) >= 0 ? 'var(--up)' : 'var(--down)' }">
              {{ wan(lhb.net_total) }}
            </b>
            <span class="n">{{ lhb.n_seats || 0 }} 席位</span>
          </div>

          <div v-for="r in rows" :key="r.name" class="trow">
            <span class="tagx" :class="r.cls">{{ r.name }}</span>
            <span class="desc">{{ r.desc }}</span>
            <span class="net num" :style="{ color: r.net >= 0 ? 'var(--up)' : 'var(--down)' }">{{ wan(r.net) }}</span>
          </div>

          <details class="seats">
            <summary>展开前 10 个营业部明细</summary>
            <div v-for="(s, i) in (lhb.seats || [])" :key="i" class="srow">
              <span class="st" :class="(TYPE_STYLE[s.type] || {}).cls || 'gray'">{{ s.type }}</span>
              <span class="sn">{{ s.seat }}</span>
              <span class="snet num" :style="{ color: s.net >= 0 ? 'var(--up)' : 'var(--down)' }">{{ wan(s.net) }}</span>
            </div>
          </details>
        </template>

        <div class="hint">
          龙虎榜是 T+1 数据，只说明「昨天买的是谁」，不代表明天会涨。
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.multi { margin-bottom: 4px; }
.mhd { font-size: 12px; color: var(--txt2); margin-bottom: 9px; }
.mhd b { color: var(--txt); font-size: 14px; }
.mgrid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
.mc { background: var(--surface2); border-radius: 9px; padding: 9px 4px; text-align: center; }
.mc .v { font-size: 13.5px; font-weight: 700; }
.mc.up .v { color: var(--up); }
.mc.dn .v { color: var(--down); }
.mc .k { font-size: 10.5px; color: var(--txt3); margin-top: 3px; }
.mc .stk {
  display: block; font-size: 9.5px; color: var(--warn);
  margin-top: 1px;
}
.judge { padding: 8px 11px; border-radius: 8px; font-size: 12.5px; margin-top: 10px; font-weight: 600; }
.judge.ok { background: rgba(47, 184, 122, .12); color: var(--down); }
.judge.hot { background: rgba(240, 82, 74, .12); color: var(--up); }
.judge.warn { background: rgba(224, 163, 58, .12); color: var(--warn); }
.vd { font-size: 11.5px; color: var(--txt2); margin-top: 8px; line-height: 1.6; }
.sep { height: 1px; background: var(--line2); margin: 12px 0; }
.total { display: flex; align-items: baseline; gap: 9px; font-size: 12.5px; color: var(--txt2); padding-bottom: 10px; }
.total b { font-size: 17px; font-weight: 700; font-variant-numeric: tabular-nums; }
.total .n { margin-left: auto; font-size: 11px; color: var(--txt3); }
.trow { display: flex; align-items: center; gap: 8px; padding: 7px 0; border-bottom: 1px solid rgba(35, 45, 58, .5); font-size: 12.5px; }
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
.seats summary { font-size: 11.5px; color: var(--txt3); cursor: pointer; padding: 6px 0; list-style: none; }
.seats summary::-webkit-details-marker { display: none; }
.seats summary:before { content: '▸ '; }
.seats[open] summary:before { content: '▾ '; }
.srow { display: flex; gap: 6px; align-items: baseline; padding: 5px 0; font-size: 11px; }
.srow .st { font-size: 9.5px; padding: 0 5px; border-radius: 4px; flex-shrink: 0; }
.srow .st.info { background: rgba(74, 158, 255, .14); color: var(--info); }
.srow .st.ok { background: rgba(47, 184, 122, .16); color: var(--down); }
.srow .st.hot { background: rgba(240, 82, 74, .16); color: var(--up); }
.srow .st.warn { background: rgba(224, 163, 58, .16); color: var(--warn); }
.srow .st.gray { background: var(--surface2); color: var(--txt3); }
.srow .sn { flex: 1; color: var(--txt2); line-height: 1.5; word-break: break-all; }
.srow .snet { font-weight: 600; flex-shrink: 0; }
.hint {
  margin-top: 11px; padding-top: 9px; border-top: 1px dashed var(--line2);
  font-size: 10.5px; color: var(--txt3); line-height: 1.6;
}
</style>
