<script setup>
/**
 * 情绪阶段主卡
 *
 * 顶部必须显示「数据截至哪天」——否则用户周一打开会以为看到的是今天的市场。
 */
import { computed } from 'vue'
import { fmtNum } from '../api'

const props = defineProps({
  s: { type: Object, required: true },
  verdict: { type: String, default: '' },
  ds: { type: Object, default: null },
})

const scoreClass = computed(() => {
  const v = props.s.score || 0
  return v > 0 ? 'pos' : v < 0 ? 'neg' : 'zero'
})

const staleCls = computed(() => {
  const lv = props.ds?.level
  return lv === 'bad' ? 'bad' : lv === 'warn' ? 'warn' : lv === 'unknown' ? 'warn' : 'ok'
})
</script>

<template>
  <div class="stage">
    <!-- 数据日期条（最关键：防止把上周五当今天）-->
    <div v-if="ds" class="dbar" :class="staleCls">
      <span class="dot" />
      <span class="txt">数据截至 <b>{{ ds.date_str || ds.date || '—' }}</b></span>
      <span v-if="ds.is_stale" class="stale">滞后 {{ ds.stale_days }} 天</span>
      <span class="sp" />
      <span class="sv">服务 {{ ds.server_time?.slice(11) || '' }}</span>
    </div>
    <div v-if="ds && ds.is_stale" class="dnote">{{ ds.note }}</div>

    <div class="row1">
      <span class="name">{{ s.stage }}</span>
      <span class="score" :class="scoreClass">
        情绪分 {{ s.score > 0 ? '+' : '' }}{{ s.score }}
      </span>
    </div>

    <div class="posline">
      <span>仓位上限</span>
      <b>{{ Math.round((s.position_max || 0) * 100) }}%</b>
      <span>·</span>
      <span>涨停 {{ s.n_zt }} 家</span>
      <span>·</span>
      <span>炸板率 {{ fmtNum(s.break_rate) }}%</span>
      <span>·</span>
      <span>最高 {{ s.max_board }} 板</span>
    </div>

    <div class="verdict">{{ verdict }}</div>
    <div class="mode">战法：{{ s.mode }}</div>
  </div>
</template>

<style scoped>
.stage {
  background: linear-gradient(150deg, #182231, #111820);
  border: 1px solid var(--line2);
  border-radius: var(--r);
  padding: 14px 16px 16px;
  margin-bottom: 12px;
}

.dbar {
  display: flex; align-items: center; gap: 6px;
  font-size: 11px; margin-bottom: 10px;
  padding-bottom: 9px; border-bottom: 1px dashed var(--line2);
}
.dbar .dot { width: 6px; height: 6px; border-radius: 50%; flex-shrink: 0; }
.dbar.ok { color: var(--txt3); }
.dbar.ok .dot { background: var(--down); }
.dbar.warn { color: var(--warn); }
.dbar.warn .dot { background: var(--warn); }
.dbar.bad { color: var(--up); }
.dbar.bad .dot { background: var(--up); }
.dbar .txt b { color: var(--txt); font-weight: 650; }
.dbar .stale {
  background: rgba(224, 163, 58, .18); color: var(--warn);
  padding: 0 5px; border-radius: 4px; font-weight: 700; font-size: 10px;
}
.dbar .sp { flex: 1; }
.dbar .sv { opacity: .65; }

.dnote {
  font-size: 10.5px; color: var(--warn); line-height: 1.6;
  padding: 7px 9px; background: rgba(224, 163, 58, .09);
  border-radius: 7px; margin-bottom: 11px;
}

.row1 { display: flex; align-items: center; gap: 9px; margin-bottom: 6px; flex-wrap: wrap; }
.row1 .name { font-size: 24px; font-weight: 700; letter-spacing: .3px; }
.row1 .score { font-size: 11.5px; font-weight: 700; padding: 2px 8px; border-radius: 6px; }
.score.pos { background: rgba(240, 82, 74, .16); color: var(--up); }
.score.neg { background: rgba(47, 184, 122, .16); color: var(--down); }
.score.zero { background: var(--surface2); color: var(--txt3); }

.posline {
  display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap;
  font-size: 13px; color: var(--txt2); margin-bottom: 12px;
}
.posline b { font-size: 20px; font-weight: 750; color: var(--warn); }

.verdict {
  font-size: 13.5px; line-height: 1.65; color: var(--txt);
  padding-top: 12px; border-top: 1px dashed var(--line2);
}
.mode { font-size: 12px; color: var(--txt3); margin-top: 6px; }
</style>
