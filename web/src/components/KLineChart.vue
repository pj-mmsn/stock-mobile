<script setup>
/**
 * K 线图（lightweight-charts v5）
 *
 * 为什么用这个库：项目里已有依赖（lightweight-charts ^5.2.1），34KB gzip，
 * 比 ECharts 轻一个数量级，刷 K 线渲染 10ms 内。
 *
 * A 股配色：涨=红 跌=绿（和国际相反，别搞混）
 */
import { ref, onMounted, onUnmounted, watch } from 'vue'
import {
  createChart,
  CandlestickSeries,
  LineSeries,
  HistogramSeries,
} from 'lightweight-charts'
import { getKline } from '../api'

const props = defineProps({
  code: { type: String, required: true },
  days: { type: Number, default: 120 },
  height: { type: Number, default: 300 },
})

/* 周期选择：60 / 120 / 250 / 500 天 */
const RANGES = [
  { d: 60, label: '60日' },
  { d: 120, label: '120日' },
  { d: 250, label: '1年' },
  { d: 500, label: '2年' },
]
const curDays = ref(props.days)

async function switchRange(d) {
  if (d === curDays.value) return
  curDays.value = d
  await load()
}

const box = ref(null)
const tip = ref(null)          // 悬浮/点按显示的那根K线
const loading = ref(true)
const err = ref('')
const info = ref(null)         // {name, bars, mas, zt_days}

let chart = null
let candle = null
let volSeries = null
let maSeries = {}
let ro = null

const UP = '#f0524a'
const DOWN = '#2fb87a'

function buildChart() {
  if (!box.value) return
  const w = box.value.clientWidth || 340
  chart = createChart(box.value, {
    width: w,
    height: props.height,
    layout: {
      background: { color: 'transparent' },
      textColor: '#8b98a8',
      fontSize: 10,
      attributionLogo: false,   // 去掉左下角 TradingView 水印
    },
    grid: {
      vertLines: { color: 'rgba(35,45,58,.55)' },
      horzLines: { color: 'rgba(35,45,58,.55)' },
    },
    crosshair: {
      mode: 1,
      vertLine: { color: 'rgba(74,158,255,.45)', width: 1, labelBackgroundColor: '#1a222c' },
      horzLine: { color: 'rgba(74,158,255,.45)', width: 1, labelBackgroundColor: '#1a222c' },
    },
    rightPriceScale: {
      borderColor: 'rgba(35,45,58,.8)',
      scaleMargins: { top: 0.08, bottom: 0.26 },
    },
    timeScale: {
      borderColor: 'rgba(35,45,58,.8)',
      timeVisible: false,
      barSpacing: 5,
      rightOffset: 2,
    },
    handleScale: { axisPressedMouseMove: false },
    localization: {
      locale: 'zh-CN',
    },
  })

  candle = chart.addSeries(CandlestickSeries, {
    upColor: UP,
    downColor: DOWN,
    borderUpColor: UP,
    borderDownColor: DOWN,
    wickUpColor: UP,
    wickDownColor: DOWN,
    priceLineVisible: false,
  })

  // 成交量（底部 22%）
  volSeries = chart.addSeries(HistogramSeries, {
    priceFormat: { type: 'volume' },
    priceScaleId: 'vol',
    priceLineVisible: false,
    lastValueVisible: false,
  })
  chart.priceScale('vol').applyOptions({
    scaleMargins: { top: 0.8, bottom: 0 },
  })

  // 均线
  const MA_STYLE = {
    ma5: { color: '#e0a33a', title: 'MA5' },
    ma10: { color: '#4a9eff', title: 'MA10' },
    ma20: { color: '#c678dd', title: 'MA20' },
    ma60: { color: '#5f6b7a', title: 'MA60' },
  }
  for (const [k, s] of Object.entries(MA_STYLE)) {
    maSeries[k] = chart.addSeries(LineSeries, {
      color: s.color,
      lineWidth: 1,
      title: s.title,
      priceLineVisible: false,
      lastValueVisible: false,
      crosshairMarkerVisible: false,
    })
  }

  // 十字线读数 → 顶部提示条
  chart.subscribeCrosshairMove((param) => {
    if (!param?.time || !info.value) return
    const bar = info.value.bars.find((b) => b.t === param.time)
    if (!bar) return
    const prev = info.value.bars[info.value.bars.indexOf(bar) - 1]
    const chg = prev && prev.c > 0 ? ((bar.c / prev.c - 1) * 100) : null
    tip.value = {
      t: bar.t, o: bar.o, h: bar.h, l: bar.l, c: bar.c, v: bar.v,
      chg,
      zt: info.value.zt_days.includes(bar.t),
    }
  })

  ro = new ResizeObserver(() => {
    if (chart && box.value) chart.applyOptions({ width: box.value.clientWidth })
  })
  ro.observe(box.value)
}

function render() {
  if (!chart || !info.value) return
  const bars = info.value.bars
  candle.setData(bars.map((b) => ({
    time: b.t, open: b.o, high: b.h, low: b.l, close: b.c,
  })))
  volSeries.setData(bars.map((b, i) => {
    const prev = bars[i - 1]
    const up = prev ? b.c >= prev.c : b.c >= b.o
    return {
      time: b.t, value: b.v,
      color: up ? 'rgba(240,82,74,.42)' : 'rgba(47,184,122,.42)',
    }
  }))
  for (const [k, s] of Object.entries(maSeries)) {
    s.setData((info.value.mas[k] || []).map((p) => ({ time: p.t, value: p.v })))
  }
  chart.timeScale().fitContent()
  // 默认显示最后一根
  const last = bars[bars.length - 1]
  const prev = bars[bars.length - 2]
  if (last) {
    tip.value = {
      t: last.t, o: last.o, h: last.h, l: last.l, c: last.c, v: last.v,
      chg: prev && prev.c > 0 ? ((last.c / prev.c - 1) * 100) : null,
      zt: info.value.zt_days.includes(last.t),
    }
  }
}

async function load() {
  loading.value = true
  err.value = ''
  try {
    const d = await getKline(props.code, curDays.value)
    if (d.ok === false) {
      err.value = d.error || '加载失败'
      return
    }
    info.value = d
    render()
  } catch (e) {
    err.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  buildChart()
  await load()
  await new Promise((r) => setTimeout(r, 50))
  if (chart && box.value) chart.applyOptions({ width: box.value.clientWidth })
})

watch(() => props.code, async () => {
  await load()
})

onUnmounted(() => {
  ro?.disconnect()
  chart?.remove()
  chart = null
})
</script>

<template>
  <div class="kline-wrap">
    <div class="kline-tip">
      <template v-if="tip">
        <span class="d">{{ tip.t }}</span>
        <span>开 <b>{{ tip.o.toFixed(2) }}</b></span>
        <span>高 <b class="up">{{ tip.h.toFixed(2) }}</b></span>
        <span>低 <b class="dn">{{ tip.l.toFixed(2) }}</b></span>
        <span>收 <b :class="(tip.chg ?? 0) >= 0 ? 'up' : 'dn'">{{ tip.c.toFixed(2) }}</b></span>
        <span v-if="tip.chg != null" :class="tip.chg >= 0 ? 'up' : 'dn'">
          {{ tip.chg > 0 ? '+' : '' }}{{ tip.chg.toFixed(2) }}%
        </span>
        <span v-if="tip.zt" class="zt">涨停</span>
      </template>
      <span v-else class="ph">K 线</span>
    </div>

    <div v-if="err" class="kline-err">{{ err }}</div>
    <div v-show="!err" ref="box" class="kline-box" :style="{ height: height + 'px' }" />
    <div v-if="loading" class="kline-loading">加载中…</div>

    <div class="kline-ranges">
      <button
        v-for="r in RANGES" :key="r.d"
        :class="{ on: curDays === r.d }"
        @click="switchRange(r.d)"
      >{{ r.label }}</button>
      <span class="sp" />
      <span v-if="info" class="kb">{{ info.bars.length }} 根</span>
    </div>

    <div class="kline-legend">
      <span style="color:#e0a33a">MA5</span>
      <span style="color:#4a9eff">MA10</span>
      <span style="color:#c678dd">MA20</span>
      <span style="color:#5f6b7a">MA60</span>
      <span class="sp" />
      <span v-if="info">{{ info.bars.length }} 根 · 涨停 {{ info.zt_days.length }} 次</span>
    </div>
  </div>
</template>

<style scoped>
.kline-wrap { position: relative; }
.kline-tip {
  display: flex; flex-wrap: wrap; gap: 9px; align-items: baseline;
  font-size: 11px; color: var(--txt2); padding: 0 2px 8px;
  min-height: 22px;
}
.kline-tip .d { color: var(--txt3); font-variant-numeric: tabular-nums; }
.kline-tip b { color: var(--txt); font-weight: 600; font-variant-numeric: tabular-nums; }
.kline-tip .up { color: var(--up); }
.kline-tip .dn { color: var(--down); }
.kline-tip .ph { color: var(--txt3); }
.kline-tip .zt {
  background: rgba(240,82,74,.16); color: var(--up);
  padding: 0 5px; border-radius: 4px; font-weight: 700;
}
.kline-box { width: 100%; }
.kline-err { padding: 28px 0; text-align: center; font-size: 12.5px; color: var(--txt3); }
.kline-loading {
  position: absolute; inset: 30px 0 22px; display: flex;
  align-items: center; justify-content: center; font-size: 12px; color: var(--txt3);
  background: rgba(20,26,33,.55);
}
.kline-legend {
  display: flex; gap: 11px; align-items: center;
  font-size: 10.5px; padding: 7px 2px 0; color: var(--txt3);
}
.kline-legend .sp { flex: 1; }
.kline-ranges {
  display: flex; align-items: center; gap: 5px;
  padding: 2px 2px 9px;
}
.kline-ranges button {
  min-height: 30px; padding: 5px 11px;
  background: var(--surface2); border: 1px solid transparent;
  border-radius: 7px; color: var(--txt3);
  font-size: 11.5px; font-weight: 600;
  cursor: pointer; font-family: inherit;
}
.kline-ranges button.on {
  background: rgba(74, 158, 255, .16);
  border-color: rgba(74, 158, 255, .4);
  color: var(--info);
}
.kline-ranges button:active { opacity: .7; }
.kline-ranges .sp { flex: 1; }
.kline-ranges .kb { font-size: 10.5px; color: var(--txt3); }
</style>
