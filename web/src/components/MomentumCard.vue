<script setup>
/**
 * 趋势强度 + 异动风险卡
 *
 * 这是判断「这只票是什么类型」的核心，必须放在个股详情最上面。
 * 之前把它藏在「技术面」的倒数第二张卡里，用户根本看不到。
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
  triggered: { txt: '已触发异动', cls: 'hot' },
}

const lv = computed(() => LEVEL[props.abn?.level] || { txt: '—', cls: 'gray' })

/* 3日累计相对阈值的进度条 */
const bar = computed(() => {
  const a = props.abn
  if (!a || a.chg3 == null || !a.threshold_3d) return null
  const pct = Math.min(100, Math.max(0, (a.chg3 / a.threshold_3d) * 100))
  return { pct, th: a.threshold_3d }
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
        <div class="s">趋势缓存每日 08:10 更新</div>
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
          <span class="k">今日成交额 / 换手</span>
          <span class="v num">{{ fmtNum(m.amt, 1) }} 亿 / {{ fmtNum(m.turnover, 1) }}%</span>
        </div>
        <div class="kv">
          <span class="k">趋势强度分</span>
          <span class="v num">{{ fmtNum(m.score, 1) }}
            <span v-if="m.market_rank" class="rk">全市场第 {{ m.market_rank }}</span>
          </span>
        </div>

        <!-- 异动进度条 -->
        <div v-if="bar" class="abn">
          <div class="abn-hd">
            <span>3日累计 <b class="num">{{ fmtPct(abn.chg3) }}</b></span>
            <span class="th num">异动线 {{ bar.th }}%</span>
          </div>
          <div class="track">
            <div class="fill" :class="abn.level" :style="{ width: bar.pct + '%' }" />
            <div class="mark" style="left:100%" />
          </div>
          <div v-if="abn.headroom_3d != null" class="head">
            <template v-if="abn.headroom_3d > 0">
              距触发还有 <b class="num">{{ fmtNum(abn.headroom_3d, 2) }}</b> 个点
              <span v-if="abn.headroom_3d < 3" class="danger">← 主力在卡异动</span>
            </template>
            <template v-else>
              <span class="danger">已超阈值 {{ fmtNum(-abn.headroom_3d, 2) }} 个点</span>
            </template>
          </div>
        </div>

        <!-- 异动风险说明 -->
        <div v-for="(r, i) in (abn?.risks || [])" :key="i" class="riskline">⚠ {{ r }}</div>

        <div v-if="abn?.note" class="note">{{ abn.note }}</div>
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
.rk {
  font-size: 10.5px; color: var(--warn); font-weight: 600;
  margin-left: 6px; padding: 0 5px; background: rgba(224, 163, 58, .14);
  border-radius: 4px;
}
.abn { margin-top: 12px; padding-top: 11px; border-top: 1px dashed var(--line2); }
.abn-hd {
  display: flex; justify-content: space-between; align-items: baseline;
  font-size: 12px; color: var(--txt2); margin-bottom: 7px;
}
.abn-hd b { color: var(--txt); font-size: 13.5px; }
.abn-hd .th { color: var(--txt3); font-size: 11px; }
.track {
  position: relative; height: 8px; border-radius: 4px;
  background: var(--surface2); overflow: visible;
}
.track .fill { height: 100%; border-radius: 4px; transition: width .4s; }
.track .fill.safe { background: linear-gradient(90deg, #1f6feb, #4a9eff); }
.track .fill.near { background: linear-gradient(90deg, #b8860b, #e0a33a); }
.track .fill.triggered { background: linear-gradient(90deg, #a8322c, #f0524a); }
.track .mark {
  position: absolute; top: -3px; width: 2px; height: 14px;
  background: rgba(240, 82, 74, .7); border-radius: 1px;
}
.head { font-size: 11.5px; color: var(--txt2); margin-top: 8px; }
.head b { color: var(--txt); font-size: 13px; }
.danger { color: var(--up); font-weight: 600; }
.riskline { font-size: 12px; color: var(--up); padding: 5px 0 0; line-height: 1.55; }
.note {
  margin-top: 9px; padding: 8px 10px; border-radius: 7px;
  background: rgba(224, 163, 58, .1); font-size: 11.5px;
  color: var(--warn); line-height: 1.6;
}
</style>
