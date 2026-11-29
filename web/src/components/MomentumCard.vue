<script setup>
/**
 * 趋势强度 + 异动风险卡
 *
 * ⚠️ 2026-11-30 重要修正：
 *   旧版把「今日窗口还剩多少空间」当成「明日涨多少触发」——错得离谱。
 *   3日异动窗口是滚动的：
 *     今日窗口 = close_T / close_{T-3}
 *     明日窗口 = close_{T+1} / close_{T-2}    ← 基准变了
 *   正确做法：明确分开「今日事实」和「明日条件」。
 */
import { computed } from 'vue'
import { fmtPct, fmtNum } from '../api'

const props = defineProps({
  m: { type: Object, default: null },
  abn: { type: Object, default: null },
})

const LEVEL = {
  safe: { txt: '安全', cls: 'ok' },
  near: { txt: '临近异动', cls: 'warn' },
  triggered: { txt: '已触发', cls: 'hot' },
  super: { txt: '停牌风险', cls: 'danger' },
}

const lv = computed(() => LEVEL[props.abn?.level] || { txt: '—', cls: 'gray' })

const today = computed(() => props.abn?.today || {})
const nd3 = computed(() => (props.abn?.next || {}).d3 || null)

/* 今日窗口进度（事实）*/
const bar = computed(() => {
  const t = today.value
  if (t.cum3 == null || !props.abn?.threshold_3d) return null
  const pct = Math.min(100, Math.max(0, (t.cum3 / props.abn.threshold_3d) * 100))
  return { pct, th: props.abn.threshold_3d, cum3: t.cum3 }
})

/* 明日条件（预测）的展示 */
const nextLine = computed(() => {
  const n = nd3.value
  if (!n) return null
  const st = n.state
  const nc = n.need_chg
  if (st === 'inevitable') return { cls: 'danger', txt: '明日无论涨跌都会触发异动（跌停也超）' }
  if (st === 'likely') return {
    cls: 'warn',
    txt: `明日需跌超 ${Math.abs(nc).toFixed(2)}% 才能避开异动；否则继续累计（大概率触发）`,
  }
  if (st === 'close') return { cls: 'warn', txt: `明日涨 ${nc.toFixed(2)}% 即触发异动（收盘需达 ${n.need_close}）` }
  return { cls: 'ok', txt: `明日需涨 ${nc.toFixed(2)}% 才触发异动（压力已解除）` }
})
</script>

<template>
  <div class="card" :class="{ risk: abn && abn.level !== 'safe' }">
    <div class="card-hd">
      🚀 趋势与异动
      <span class="spacer" />
      <span class="badge" :class="lv.cls">{{ lv.txt }}</span>
    </div>

    <div class="card-bd">
      <div v-if="!m" class="empty" style="padding:14px 0">
        <div class="t">无趋势数据</div>
      </div>

      <template v-else>
        <!-- 多周期涨幅 -->
        <div class="grid">
          <div class="cell">
            <div class="v num" :class="(m.chg5 || 0) >= 0 ? 'up' : 'dn'">{{ fmtPct(m.chg5) }}</div>
            <div class="k">近5日</div>
          </div>
          <div class="cell">
            <div class="v num" :class="(m.chg10 || 0) >= 0 ? 'up' : 'dn'">{{ fmtPct(m.chg10) }}</div>
            <div class="k">近10日</div>
          </div>
          <div class="cell">
            <div class="v num" :class="(m.chg20 || 0) >= 0 ? 'up' : 'dn'">{{ fmtPct(m.chg20) }}</div>
            <div class="k">近20日</div>
          </div>
        </div>

        <div class="kv" style="margin-top:10px">
          <span class="k">成交额 / 换手</span>
          <span class="v num">{{ fmtNum(m.amt, 1) }} 亿 / {{ fmtNum(m.turnover, 1) }}%</span>
        </div>
        <div class="kv">
          <span class="k">趋势强度</span>
          <span class="v num">{{ fmtNum(m.score, 1) }}
            <span v-if="m.market_rank" class="rk">全市场第 {{ m.market_rank }}</span>
          </span>
        </div>

        <!-- ── 今日窗口（已发生的事实）── -->
        <div v-if="bar" class="sect">
          <div class="sec-hd fact"><span class="dot" />今日窗口（已发生）</div>
          <div class="abn-hd">
            <span>3日累计 <b class="num">{{ fmtPct(bar.cum3, 2) }}</b></span>
            <span class="th num">异动线 {{ bar.th }}%</span>
          </div>
          <div class="track">
            <div class="fill" :class="abn.level" :style="{ width: bar.pct + '%' }" />
            <div class="mark" style="left:100%" />
          </div>
          <div class="head">
            <template v-if="today.triggered">
              <span class="danger">今日已触发普通异动</span>
            </template>
            <template v-else>
              今日差 <b class="num">{{ fmtNum(today.gap, 2) }}</b> 个点未触发
            </template>
          </div>
        </div>

        <!-- ── 明日窗口（滚动后的条件）── -->
        <div v-if="nextLine" class="sect">
          <div class="sec-hd forward"><span class="dot" />明日窗口（滚动后）</div>
          <div class="next" :class="nextLine.cls">{{ nextLine.txt }}</div>
          <div class="basis">
            明日窗口基准 = 前一基准日收盘 <b>{{ nd3.base_close }}</b>，
            触发需收盘 ≥ <b>{{ nd3.need_close }}</b>
            （基准 × {{ 1 + abn.threshold_3d / 100 }}）
          </div>
        </div>

        <!-- 异动次数（监管）-->
        <div v-if="abn.event_count" class="evline">
          近 {{ abn.event_window }} 个交易日已 <b>{{ abn.event_count }}</b> 次同向异动
          <span class="dim">/ 门槛 {{ abn.event_limit }} 次</span>
        </div>

        <div v-for="(r, i) in (abn?.facts || [])" :key="'f' + i" class="fline">{{ r }}</div>
        <div v-for="(r, i) in (abn?.forward || [])" :key="'w' + i" class="wline">→ {{ r }}</div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.card.risk { border-color: rgba(224, 163, 58, .4); }
.grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
.cell { background: var(--surface2); border-radius: 9px; padding: 9px 4px; text-align: center; }
.cell .v { font-size: 16px; font-weight: 700; }
.cell .v.up { color: var(--up); }
.cell .v.dn { color: var(--down); }
.cell .k { font-size: 10.5px; color: var(--txt3); margin-top: 2px; }
.rk { font-size: 10.5px; color: var(--warn); font-weight: 600; margin-left: 6px; padding: 0 5px; background: rgba(224,163,58,.14); border-radius: 4px; }

.sect { margin-top: 12px; padding-top: 11px; border-top: 1px dashed var(--line2); }
.sec-hd { display: flex; align-items: center; gap: 6px; font-size: 11.5px; font-weight: 650; margin-bottom: 7px; }
.sec-hd .dot { width: 6px; height: 6px; border-radius: 50%; }
.sec-hd.fact { color: var(--txt2); }
.sec-hd.fact .dot { background: var(--info); }
.sec-hd.forward { color: var(--warn); }
.sec-hd.forward .dot { background: var(--warn); }

.abn-hd { display: flex; justify-content: space-between; align-items: baseline; font-size: 12px; color: var(--txt2); margin-bottom: 7px; }
.abn-hd b { color: var(--txt); font-size: 13.5px; }
.abn-hd .th { color: var(--txt3); font-size: 11px; }
.track { position: relative; height: 8px; border-radius: 4px; background: var(--surface2); }
.track .fill { height: 100%; border-radius: 4px; transition: width .4s; }
.track .fill.safe { background: linear-gradient(90deg, #1f6feb, #4a9eff); }
.track .fill.near { background: linear-gradient(90deg, #b8860b, #e0a33a); }
.track .fill.triggered, .track .fill.super { background: linear-gradient(90deg, #a8322c, #f0524a); }
.track .mark { position: absolute; top: -3px; width: 2px; height: 14px; background: rgba(240,82,74,.7); border-radius: 1px; }
.head { font-size: 11.5px; color: var(--txt2); margin-top: 8px; }
.head b { color: var(--txt); font-size: 13px; }
.danger { color: var(--up); font-weight: 600; }

.next { padding: 8px 11px; border-radius: 8px; font-size: 12.5px; line-height: 1.55; font-weight: 600; }
.next.ok { background: rgba(47, 184, 122, .1); color: var(--down); }
.next.warn { background: rgba(224, 163, 58, .1); color: var(--warn); }
.next.danger { background: rgba(240, 82, 74, .1); color: var(--up); }
.basis { font-size: 10.5px; color: var(--txt3); margin-top: 6px; line-height: 1.6; }

.evline { margin-top: 11px; font-size: 11.5px; color: var(--txt2); }
.evline b { color: var(--up); font-size: 13px; }
.evline .dim { color: var(--txt3); font-size: 10.5px; }
.fline { font-size: 12px; color: var(--txt2); padding: 4px 0 0; line-height: 1.55; }
.wline { font-size: 12px; color: var(--warn); padding: 4px 0 0; line-height: 1.55; }
</style>
