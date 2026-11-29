<script setup>
/**
 * 个股详情（诊断 + K线 + 概念）
 * 被 StockView（搜索页）和 StockSheet（全局抽屉）共用，避免重复实现。
 */
import { defineAsyncComponent } from 'vue'
import { fmtPct, fmtNum } from '../api'
import ConceptList from './ConceptList.vue'
import LhbCard from './LhbCard.vue'

// K 线库（lightweight-charts ~170KB）只在打开个股详情时才加载，
// 避免拖慢首屏（计划页/持仓页完全用不到图表）。
const KLineChart = defineAsyncComponent({
  loader: () => import('./KLineChart.vue'),
  delay: 60,
  timeout: 20000,
})

const props = defineProps({
  d: { type: Object, required: true },
  showChart: { type: Boolean, default: true },
})

const MAs = ['ma5', 'ma10', 'ma20', 'ma60']
function aboveList(t) {
  return MAs.filter((k) => t['above_' + k]).map((k) => k.toUpperCase())
}
</script>

<template>
  <div>
    <!-- 概览 -->
    <div class="card">
      <div class="card-bd">
        <div class="head">
          <span class="nm">{{ d.name }}</span>
          <span class="cd num">{{ d.code }}</span>
          <span
            class="px num"
            :style="{ color: (d.change_pct || 0) >= 0 ? 'var(--up)' : 'var(--down)' }"
          >{{ d.price ?? '—' }}</span>
          <span
            v-if="d.change_pct != null"
            class="chg num"
            :style="{ color: d.change_pct >= 0 ? 'var(--up)' : 'var(--down)' }"
          >{{ fmtPct(d.change_pct, 2) }}</span>
        </div>
        <div class="role">{{ d.role }}</div>
        <div class="verdict-box" :class="d.role_level">{{ d.verdict }}</div>
      </div>
    </div>

    <!-- K 线 -->
    <div v-if="showChart" class="card">
      <div class="card-hd">
        📈 K 线
        <span class="spacer" />
        <span class="tag">日线 · 含均线</span>
      </div>
      <div class="card-bd" style="padding-top:10px">
        <KLineChart :code="d.code" :days="120" :height="290" />
      </div>
    </div>

    <!-- 概念 -->
    <ConceptList :concepts="d.concepts || []" />

    <!-- 龙虎榜席位（T+1）-->
    <LhbCard :lhb="d.lhb" />

    <!-- 梯队地位 -->
    <div class="card">
      <div class="card-hd">梯队地位</div>
      <div class="card-bd">
        <template v-if="d.limits.is_zt">
          <div class="kv"><span class="k">连板数</span><span class="v num" style="color:var(--up)">{{ d.limits.limit_count }} 板</span></div>
          <div class="kv"><span class="k">封单 / 占流通</span><span class="v num">{{ d.limits.seal }} 亿 / {{ d.limits.seal_ratio }}%</span></div>
          <div class="kv"><span class="k">首次封板</span><span class="v">{{ d.limits.first_time_text }}</span></div>
          <div class="kv"><span class="k">开板次数</span><span class="v num">{{ d.limits.break_count }} 次</span></div>
          <div class="kv"><span class="k">龙头强度</span><span class="v num">{{ d.strength }}</span></div>
          <div class="kv"><span class="k">可买性</span><span class="v num">{{ d.tradeable }} {{ d.trade_note ? '· ' + d.trade_note : '' }}</span></div>
        </template>
        <template v-else-if="d.limits.is_zb">
          <div class="kv"><span class="k">状态</span><span class="v" style="color:var(--warn)">炸板（开板 {{ d.limits.zb_break_count }} 次）</span></div>
        </template>
        <template v-else>
          <div class="kv"><span class="k">状态</span><span class="v">今日未涨停</span></div>
        </template>
      </div>
    </div>

    <!-- 板块地位 -->
    <div class="card">
      <div class="card-hd">行业地位</div>
      <div class="card-bd">
        <div class="kv">
          <span class="k">所属行业</span>
          <span class="v">
            {{ d.sector.industry }}
            <span class="badge" :class="d.sector.is_main ? 'ok' : 'warn'">{{ d.sector.is_main ? '主线' : '非主线' }}</span>
          </span>
        </div>
        <div class="kv"><span class="k">行业涨停数</span><span class="v num">{{ d.sector.n_zt }} 家</span></div>
        <div class="kv"><span class="k">行业最高板</span><span class="v num">{{ d.sector.max_board }} 板</span></div>
        <div class="kv"><span class="k">行业内连板</span><span class="v num">{{ d.sector.n_lian }} 家</span></div>
        <div v-if="d.sector.rank_in_sector" class="kv">
          <span class="k">行业内排名</span><span class="v num">第 {{ d.sector.rank_in_sector }} 位</span>
        </div>
      </div>
    </div>

    <!-- 技术面 -->
    <div v-if="d.technical && Object.keys(d.technical).length" class="card">
      <div class="card-hd">技术面</div>
      <div class="card-bd">
        <div class="kv"><span class="k">今日换手 / 量比</span><span class="v num">{{ d.turnover ?? '—' }}% / {{ d.vol_ratio ?? '—' }}</span></div>
        <div class="kv"><span class="k">成交额</span><span class="v num">{{ d.amount ?? '—' }} 亿</span></div>
        <div class="kv"><span class="k">近5日 / 20日</span><span class="v num">{{ fmtPct(d.technical.chg_5d) }} / {{ fmtPct(d.technical.chg_20d) }}</span></div>
        <div class="kv">
          <span class="k">均线上方</span>
          <span class="v">
            <template v-if="aboveList(d.technical).length">{{ aboveList(d.technical).join(' ') }}</template>
            <template v-else>全部在下方</template>
          </span>
        </div>
        <div class="kv"><span class="k">量能（今/20日均）</span><span class="v num">{{ fmtNum(d.technical.vol_ratio_20, 2) }}</span></div>
        <div class="kv"><span class="k">近30日涨停</span><span class="v num">{{ d.technical.limit_up_30d }} 次（最长 {{ d.technical.max_streak_30d }} 连板）</span></div>
      </div>
    </div>

    <!-- 买点 -->
    <div v-if="d.entries && d.entries.length" class="card">
      <div class="card-hd">买点条件</div>
      <div class="card-bd">
        <div v-for="(e, i) in d.entries" :key="i">
          <div class="cond"><span class="tag go">{{ e.type }}</span><div class="tx">{{ e.trigger }}</div></div>
          <div class="cond"><span class="tag no">失效</span><div class="tx dim">{{ e.invalid }}</div></div>
          <div v-if="e.note" class="cond"><span class="tag why">依据</span><div class="tx dim">{{ e.note }}</div></div>
        </div>
      </div>
    </div>

    <!-- 否决 -->
    <div v-if="d.veto" class="card">
      <div class="card-hd">否决原因</div>
      <div class="card-bd"><div class="verdict-box bad">{{ d.veto }}</div></div>
    </div>

    <!-- 风险 -->
    <div v-if="d.risks && d.risks.length" class="card">
      <div class="card-hd">风险提示</div>
      <div class="card-bd">
        <div v-for="(r, i) in d.risks" :key="i" class="risk">⚠ {{ r }}</div>
      </div>
    </div>

    <div class="foot">
      数据日 {{ d.date }} · 当前情绪 {{ d.sentiment?.stage }} · 仓位上限
      {{ Math.round((d.sentiment?.position_max || 0) * 100) }}%
    </div>
  </div>
</template>

<style scoped>
.head { display: flex; align-items: baseline; gap: 9px; flex-wrap: wrap; }
.head .nm { font-size: 20px; font-weight: 700; }
.head .cd { font-size: 12px; color: var(--txt3); }
.head .px { margin-left: auto; font-size: 19px; font-weight: 700; }
.head .chg { font-size: 12.5px; font-weight: 600; }
.role { margin-top: 9px; font-size: 14px; font-weight: 600; color: var(--info); }
.verdict-box { margin-top: 10px; padding: 10px 12px; border-radius: 9px; font-size: 13px; line-height: 1.6; }
.verdict-box.good { background: rgba(47, 184, 122, .12); color: var(--down); }
.verdict-box.bad { background: rgba(240, 82, 74, .12); color: var(--up); }
.verdict-box.warn { background: rgba(224, 163, 58, .12); color: var(--warn); }
.verdict-box.info { background: rgba(95, 107, 122, .14); color: var(--txt2); }
.risk { font-size: 12.5px; color: var(--up); padding: 5px 0; line-height: 1.6; }
.foot { font-size: 11.5px; color: var(--txt3); padding: 6px 2px 12px; line-height: 1.7; }
</style>
