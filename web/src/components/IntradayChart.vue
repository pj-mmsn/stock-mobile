<script setup>
/**
 * 分时图（纯 SVG，无第三方库）
 *
 * 为什么不用 lightweight-charts：分时图需要「时间轴是 09:30~15:00 的连续分钟」，
 * 而 lightweight-charts 的 time 必须是有序时间戳，处理午休/集合竞价很别扭。
 * 纯 SVG 手绘 240 行代码，完全可控，还省 178KB。
 *
 * 画三样东西：
 *   1. 价格线（相对昨收的涨跌，红上绿下）
 *   2. 分时均价线 VWAP（主力成本线，跌破通常转弱）
 *   3. 成交量柱（按分钟增量）
 */
import { ref, computed, onMounted, watch } from 'vue'
import { getIntraday, fmtPct, fmtNum } from '../api'

const props = defineProps({
  code: { type: String, required: true },
  height: { type: Number, default: 180 },
})

const loading = ref(true)
const err = ref('')
const d = ref(null)
const hover = ref(null)

const PAD = { l: 6, r: 44, t: 8, b: 18 }
const VB_W = 400

async function load() {
  loading.value = true
  err.value = ''
  d.value = null
  try {
    const r = await getIntraday(props.code)
    if (r.ok === false) {
      err.value = r.error || '无分时数据'
    } else {
      d.value = r
    }
  } catch (e) {
    err.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)
watch(() => props.code, load)

/* ── 几何计算 ── */
const geo = computed(() => {
  const x = d.value
  if (!x || !x.bars || !x.bars.length) return null
  const bars = x.bars
  const n = bars.length
  const W = VB_W - PAD.l - PAD.r
  const H = props.height - PAD.t - PAD.b
  const volH = 34
  const priceH = H - volH - 6

  const pre = x.pre_close || bars[0].p
  const prices = bars.map((b) => b.p)
  // 以昨收为中心对称，涨跌视觉比例一致
  let hi = Math.max(...prices, x.vwap || pre)
  let lo = Math.min(...prices, x.vwap || pre)
  const span = Math.max(Math.abs(hi - pre), Math.abs(pre - lo))
  hi = pre + span
  lo = pre - span
  if (hi === lo) { hi = pre * 1.01; lo = pre * 0.99 }
  const maxVol = Math.max(...bars.map((b) => b.v), 1)

  const xf = (i) => PAD.l + (n === 1 ? 0 : (i / (n - 1)) * W)
  const yf = (p) => PAD.t + priceH - ((p - lo) / (hi - lo)) * priceH
  const vf = (v) => PAD.t + priceH + 6 + volH - (v / maxVol) * volH

  const pricePts = bars.map((b, i) => `${xf(i).toFixed(1)},${yf(b.p).toFixed(1)}`).join(' ')
  const areaPts = `${PAD.l},${(PAD.t + priceH).toFixed(1)} ${pricePts} ${(PAD.l + W).toFixed(1)},${(PAD.t + priceH).toFixed(1)}`

  // 均价线（水平即可，因为是全天均价；但为了好看用渐变近似）
  const vwapY = yf(x.vwap)

  const vols = bars.map((b, i) => ({
    x: xf(i),
    y: vf(b.v),
    w: Math.max(0.7, W / n - 0.4),
    h: Math.max(0.5, PAD.t + priceH + 6 + volH - vf(b.v)),
    up: b.p >= (pre || b.p),
  }))

  // 时间刻度
  const ticks = []
  for (let i = 0; i < n; i += Math.max(1, Math.floor(n / 5))) {
    ticks.push({ x: xf(i), t: bars[i].t })
  }

  return {
    bars, n, W, priceH, volH,
    xf, yf, pricePts, areaPts, vwapY, vols, ticks,
    pre, hi, lo,
    gridY: [0, 0.25, 0.5, 0.75, 1].map((r) => ({
      y: PAD.t + priceH * r,
      p: hi - (hi - lo) * r,
    })),
  }
})

let lastTouchTs = 0

function onMove(ev) {
  const g = geo.value
  if (!g) return
  // 触摸时记录时间戳：之后浏览器会派发合成 mouseleave，不能让它清空读数
  if ((ev.touches && ev.touches.length) || (ev.changedTouches && ev.changedTouches.length)) {
    lastTouchTs = Date.now()
  }
  // ⚠️ 触摸事件没有 clientX，坐标在 touches[0].clientX
  // 之前没处理这个 → 手机上 cx=NaN → 十字光标完全不动
  let clientX
  if (ev.touches && ev.touches.length) clientX = ev.touches[0].clientX
  else if (ev.changedTouches && ev.changedTouches.length) clientX = ev.changedTouches[0].clientX
  else clientX = ev.clientX
  if (clientX == null || isNaN(clientX)) return

  const svg = ev.currentTarget
  const rect = svg.getBoundingClientRect()
  const cx = ((clientX - rect.left) / rect.width) * VB_W
  const ratio = (cx - PAD.l) / g.W
  const i = Math.round(ratio * (g.n - 1))
  if (i < 0 || i >= g.n) return
  hover.value = { i, ...g.bars[i] }
}

function onLeave() {
  // 触摸后 1 秒内的 mouseleave 是浏览器合成的，忽略（否则松手读数就没了）
  if (Date.now() - lastTouchTs < 1000) return
  hover.value = null
}

const showBar = computed(() => (hover.value ? hover.value : (d.value?.bars || []).slice(-1)[0]))
const showChg = computed(() => {
  const b = showBar.value
  const pre = d.value?.pre_close
  if (!b || !pre) return null
  return (b.p / pre - 1) * 100
})
</script>

<template>
  <div class="intraday">
    <div v-if="loading" class="ph"><span class="spin" /></div>
    <div v-else-if="err" class="ph err">{{ err }}</div>
    <template v-else-if="d && geo">
      <!-- 读数条 -->
      <div class="tip">
        <span class="d">{{ d.date ? d.date.slice(0,4) + '-' + d.date.slice(4,6) + '-' + d.date.slice(6,8) : '' }}</span>
        <span class="t">{{ showBar ? showBar.t.replace(/^(\d{2})(\d{2})$/, '$1:$2') : '' }}</span>
        <span>价 <b :class="(showChg || 0) >= 0 ? 'up' : 'dn'">{{ showBar ? showBar.p.toFixed(2) : '—' }}</b></span>
        <span :class="(showChg || 0) >= 0 ? 'up' : 'dn'">{{ showChg == null ? '' : fmtPct(showChg, 2) }}</span>
        <span class="dim">均价 {{ d.vwap.toFixed(2) }}</span>
      </div>

      <svg
        :viewBox="`0 0 ${VB_W} ${height}`"
        class="svg"
        @mousemove="onMove"
        @mouseleave="onLeave"
        @touchstart.passive="onMove"
        @touchmove.passive="onMove"
      >
        <!-- 横向网格 + 昨收基准线 -->
        <line
          v-for="(g, i) in geo.gridY"
          :key="'g' + i"
          :x1="PAD.l" :y1="g.y" :x2="PAD.l + geo.W" :y2="g.y"
          stroke="rgba(35,45,58,.7)" stroke-width="0.5"
        />
        <!-- 昨收虚线 -->
        <line
          :x1="PAD.l" :y1="geo.yf(geo.pre)" :x2="PAD.l + geo.W" :y2="geo.yf(geo.pre)"
          stroke="rgba(139,148,158,.55)" stroke-width="0.7" stroke-dasharray="3 3"
        />

        <!-- 价格面积 -->
        <polygon :points="geo.areaPts" :fill="geo.bars[geo.n - 1].p >= geo.pre ? 'rgba(240,82,74,.10)' : 'rgba(47,184,122,.10)'" />
        <!-- 价格线 -->
        <polyline
          :points="geo.pricePts"
          fill="none"
          :stroke="geo.bars[geo.n - 1].p >= geo.pre ? '#f0524a' : '#2fb87a'"
          stroke-width="1.3"
          stroke-linejoin="round"
        />
        <!-- 均价线 -->
        <line
          :x1="PAD.l" :y1="geo.vwapY" :x2="PAD.l + geo.W" :y2="geo.vwapY"
          stroke="#e0a33a" stroke-width="0.9" opacity=".85"
        />

        <!-- 成交量 -->
        <rect
          v-for="(v, i) in geo.vols"
          :key="'v' + i"
          :x="v.x - v.w / 2" :y="v.y" :width="v.w" :height="v.h"
          :fill="v.up ? 'rgba(240,82,74,.45)' : 'rgba(47,184,122,.45)'"
        />

        <!-- 时间刻度 -->
        <text
          v-for="(t, i) in geo.ticks"
          :key="'t' + i"
          :x="t.x" :y="height - 5"
          fill="#5f6b7a" font-size="7.5" text-anchor="middle"
        >{{ t.t.replace(/^(\d{2})(\d{2})$/, '$1:$2') }}</text>

        <!-- 右侧价格刻度 -->
        <text
          v-for="(g, i) in geo.gridY"
          :key="'p' + i"
          :x="PAD.l + geo.W + 4" :y="g.y + 3"
          fill="#5f6b7a" font-size="7.5"
        >{{ g.p.toFixed(2) }}</text>

        <!-- 悬停竖线 -->
        <line
          v-if="hover"
          :x1="geo.xf(hover.i)" :y1="PAD.t"
          :x2="geo.xf(hover.i)" :y2="PAD.t + geo.priceH + 6 + geo.volH"
          stroke="rgba(74,158,255,.6)" stroke-width="0.7"
        />
      </svg>

      <!-- 行为结论 -->
      <div v-if="d.behavior" class="beh" :class="d.level">
        <span class="lb">主力行为</span>
        <span class="tx">{{ d.behavior }}</span>
        <span v-if="d.patterns && d.patterns.length" class="pat">· {{ d.patterns.join(' · ') }}</span>
      </div>
      <div class="stat">
        开 <b :class="(d.open_chg || 0) >= 0 ? 'up' : 'dn'">{{ d.open_chg > 0 ? '+' : '' }}{{ d.open_chg }}%</b>
        · 高 <b class="up">{{ d.high_chg > 0 ? '+' : '' }}{{ d.high_chg }}%</b>
        · 低 <b class="dn">{{ d.low_chg }}%</b>
        · 最高点 {{ d.high_time.replace(/^(\d{2})(\d{2})$/, '$1:$2') }}
        · 收盘位置 <b>{{ d.close_position }}%</b>
      </div>
    </template>
  </div>
</template>

<style scoped>
.intraday { position: relative; }
.ph {
  height: 60px; display: flex; align-items: center; justify-content: center;
  color: var(--txt3); font-size: 12px;
}
.ph.err { color: var(--txt3); }
.svg {
  touch-action: pan-y;   /* 竖滑翻滚页面，横滑给读数 */
  width: 100%; display: block; }
.tip {
  display: flex; gap: 10px; align-items: baseline; flex-wrap: wrap;
  font-size: 11px; color: var(--txt3); padding: 0 2px 6px; min-height: 20px;
}
.tip .d { color: var(--txt3); font-size: 10px; }\n.tip .t { color: var(--txt2); font-variant-numeric: tabular-nums; }
.tip b { color: var(--txt); font-weight: 600; font-variant-numeric: tabular-nums; }
.tip .up { color: var(--up); }
.tip .dn { color: var(--down); }
.tip .dim { color: var(--txt3); }
.beh {
  display: flex; align-items: baseline; gap: 7px; flex-wrap: wrap;
  margin-top: 8px; padding: 7px 10px; border-radius: 7px;
  font-size: 12px; line-height: 1.5;
}
.beh.good { background: rgba(47, 184, 122, .1); color: var(--down); }
.beh.bad { background: rgba(240, 82, 74, .1); color: var(--up); }
.beh.info { background: var(--surface2); color: var(--txt2); }
.beh .lb { font-size: 10.5px; color: var(--txt3); }
.beh .tx { font-weight: 650; }
.beh .pat { font-size: 10.5px; color: var(--txt3); }
.stat {
  margin-top: 7px; font-size: 11px; color: var(--txt3); line-height: 1.7;
}
.stat b { color: var(--txt2); font-weight: 600; }
.stat b.up { color: var(--up); }
.stat b.dn { color: var(--down); }
</style>
