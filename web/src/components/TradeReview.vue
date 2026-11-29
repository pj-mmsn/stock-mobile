<script setup>
/**
 * 交易记录 + 复盘统计
 *
 * 为什么重要：卖出后如果只把记录删掉，用户永远不知道自己赚了多少、胜率多少。
 * 没有复盘就没有改进。
 */
import { ref, onMounted, computed } from 'vue'
import { getTrades, fmtPct, fmtNum } from '../api'

const props = defineProps({
  refreshKey: { type: Number, default: 0 },
})

const loading = ref(true)
const err = ref('')
const trades = ref([])
const stats = ref(null)

async function load() {
  loading.value = true
  err.value = ''
  try {
    const r = await getTrades(100)
    if (r.ok) {
      trades.value = r.trades || []
      stats.value = r.stats || null
    } else {
      err.value = r.error || '读取失败'
    }
  } catch (e) {
    err.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)
defineExpose({ load })

const hasData = computed(() => (stats.value?.count || 0) > 0)

const winCls = computed(() => {
  const w = stats.value?.win_rate
  if (w == null) return ''
  return w >= 55 ? 'good' : w >= 45 ? 'mid' : 'bad'
})

/* 盈亏比：没有亏损时视为「无上限」（_ 表示未亏损） */
const pfText = computed(() => {
  const n = stats.value ?? {}
  if (n.loss_count === 0 && (n.win_count || 0) > 0) return '∞'
  return n.profit_factor ?? '—'
})

/* 评价：样本要够才有意义，样本 < 5 笔只提示「继续积累」 */
const verdict = computed(() => {
  const s = stats.value ?? {}
  const n = s.count || 0
  const wr = s.win_rate
  const losses = s.loss_count || 0
  const pf = s.profit_factor
  const infinite = losses === 0 && (s.win_count || 0) > 0

  if (n < 5) {
    return { cls: 'info', txt: `样本只有 ${n} 笔，还看不出方法好坏。继续记录到 5 笔以上再看结论。` }
  }
  if (wr >= 55 && (infinite || (pf || 0) >= 1.5)) {
    return { cls: 'good', txt: '✅ 当前打法在统计上有效：胜率过半、盈亏比健康。继续保持。' }
  }
  if (infinite) {
    return { cls: 'good', txt: `✅ 目前没有亏损单（盈亏比 ∞）。注意：样本 ${n} 笔仍偏少，别过度自信。` }
  }
  if (wr >= 45) {
    return { cls: 'warn', txt: '⚠️ 胜率一般。要么提高选股标准，要么改进卖出纪律（少亏、拿住盈）。' }
  }
  return { cls: 'bad', txt: '❌ 胜率偏低。建议先降低仓位，只用最高置信度的机会，等统计数据转好再加。' }
})

/* 只有 ≥2 笔才显示「最差」，否则最好最差是同一只，看着像 bug */
const showWorst = computed(() => (stats.value?.count || 0) >= 2)
</script>

<template>
  <div class="card rev">
    <div class="card-hd">
      📊 复盘统计
      <span class="spacer" />
      <span class="tag">{{ trades.length }} 笔已平仓</span>
    </div>

    <div class="card-bd">
      <div v-if="loading" class="skeleton" style="height:80px" />

      <div v-else-if="!hasData" class="empty" style="padding:16px 0">
        <div class="ico">📭</div>
        <div class="t">还没有平仓记录</div>
        <div class="s">卖出持仓后，这里会统计你的胜率、盈亏比、平均持有天数</div>
      </div>

      <template v-else>
        <div class="grid">
          <div class="cell">
            <div class="v num" :class="winCls">{{ stats.win_rate }}%</div>
            <div class="k">胜率</div>
            <div class="sub">{{ stats.win_count }}胜 {{ stats.loss_count }}负</div>
          </div>
          <div class="cell">
            <div class="v num" :class="(stats.total_pnl || 0) >= 0 ? 'up' : 'dn'">
              {{ stats.total_pnl == null ? '—' : (stats.total_pnl > 0 ? '+' : '') + fmtNum(stats.total_pnl, 0) }}
            </div>
            <div class="k">总盈亏</div>
            <div class="sub">元</div>
          </div>
          <div class="cell">
            <div class="v num" :class="(stats.avg_pnl || 0) >= 0 ? 'up' : 'dn'">
              {{ stats.avg_pnl > 0 ? '+' : '' }}{{ fmtNum(stats.avg_pnl, 2) }}%
            </div>
            <div class="k">单笔均值</div>
            <div class="sub">中位口径</div>
          </div>
          <div class="cell">
            <div class="v num">{{ pfText }}</div>
            <div class="k">盈亏比</div>
            <div class="sub">&gt;1.5 才健康</div>
          </div>
        </div>

        <div class="kv" style="margin-top:12px">
          <span class="k">平均持有</span>
          <span class="v num">{{ stats.avg_days ?? '—' }} 天</span>
        </div>
        <div class="kv">
          <span class="k">均盈 / 均亏</span>
          <span class="v num">
            <span class="up">{{ stats.avg_win == null ? '—' : '+' + fmtNum(stats.avg_win, 2) + '%' }}</span>
            /
            <span class="dn">{{ stats.avg_loss == null ? '—' : fmtNum(stats.avg_loss, 2) + '%' }}</span>
          </span>
        </div>
        <div v-if="stats.max_loss_streak >= 2" class="kv">
          <span class="k">最长连亏</span>
          <span class="v num warn">{{ stats.max_loss_streak }} 笔</span>
        </div>

        <div v-if="stats.best" class="best">
          <span>🏆 最好 <b>{{ stats.best.name }}</b> <span class="up">{{ fmtPct(stats.best.pnl_pct, 2) }}</span></span>
          <span v-if="showWorst && stats.worst">💀 最差 <b>{{ stats.worst.name }}</b> <span class="dn">{{ fmtPct(stats.worst.pnl_pct, 2) }}</span></span>
        </div>

        <div class="verdict" :class="verdict.cls">{{ verdict.txt }}</div>
      </template>
    </div>
  </div>

  <!-- 交易记录明细 -->
  <div v-if="trades.length" class="card">
    <div class="card-hd">📜 历史交易<span class="spacer" /><span class="tag">最近 {{ trades.length }} 笔</span></div>
    <div class="card-bd">
      <div v-for="t in trades" :key="t.id" class="trow">
        <div class="l">
          <div class="nm">{{ t.name }} <span class="cd num">{{ t.code }}</span></div>
          <div class="meta num">
            {{ t.buy_date }} → {{ t.sell_date }}
            <span v-if="t.days_held != null"> · 持 {{ t.days_held }} 天</span>
          </div>
        </div>
        <div class="r">
          <div class="pc num" :class="(t.pnl_pct || 0) >= 0 ? 'up' : 'dn'">
            {{ t.pnl_pct == null ? '—' : (t.pnl_pct > 0 ? '+' : '') + fmtNum(t.pnl_pct, 2) + '%' }}
          </div>
          <div class="amt num" :class="(t.pnl_amount || 0) >= 0 ? 'up' : 'dn'">
            {{ t.pnl_amount == null ? '—' : (t.pnl_amount > 0 ? '+' : '') + fmtNum(t.pnl_amount, 0) }}
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.card.rev { border-color: rgba(74, 158, 255, .26); }
.grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; }
.cell { background: var(--surface2); border-radius: 10px; padding: 10px; }
.cell .v { font-size: 19px; font-weight: 750; }
.cell .v.up { color: var(--up); }
.cell .v.dn { color: var(--down); }
.cell .v.good { color: var(--down); }
.cell .v.mid { color: var(--warn); }
.cell .v.bad { color: var(--up); }
.cell .v.warn { color: var(--warn); }
.cell .k { font-size: 11px; color: var(--txt2); margin-top: 2px; }
.cell .sub { font-size: 10px; color: var(--txt3); margin-top: 1px; }
.kv { display: flex; justify-content: space-between; align-items: baseline; font-size: 12px; padding: 5px 0; }
.kv .k { color: var(--txt3); }
.kv .v { font-weight: 600; }
.kv .v .up { color: var(--up); }
.kv .v .dn { color: var(--down); }
.kv .v.warn { color: var(--warn); }

.best {
  display: flex; flex-direction: column; gap: 4px;
  margin-top: 10px; padding-top: 9px; border-top: 1px dashed var(--line2);
  font-size: 11.5px; color: var(--txt3);
}
.best b { color: var(--txt2); font-weight: 600; }
.best .up { color: var(--up); }
.best .dn { color: var(--down); }

.verdict {
  margin-top: 11px; padding: 10px 12px; border-radius: 9px;
  font-size: 11.5px; line-height: 1.65; color: var(--txt2);
  border-left: 2px solid var(--line2);
}
.verdict.info { background: var(--surface2); }
.verdict.good { background: rgba(47, 184, 122, .1); color: var(--down); border-left-color: var(--down); }
.verdict.warn { background: rgba(224, 163, 58, .1); color: var(--warn); border-left-color: var(--warn); }
.verdict.bad { background: rgba(240, 82, 74, .1); color: var(--up); border-left-color: var(--up); }

.trow {
  display: flex; align-items: center; gap: 10px;
  padding: 10px 0; border-bottom: 1px solid rgba(35, 45, 58, .5);
}
.trow:last-of-type { border-bottom: none; }
.trow .l { flex: 1; min-width: 0; }
.trow .nm { font-size: 13.5px; font-weight: 600; }
.trow .cd { font-size: 10.5px; color: var(--txt3); font-weight: 400; }
.trow .meta { font-size: 10.5px; color: var(--txt3); margin-top: 3px; }
.trow .r { text-align: right; flex-shrink: 0; }
.trow .pc { font-size: 14px; font-weight: 700; }
.trow .pc.up, .trow .amt.up { color: var(--up); }
.trow .pc.dn, .trow .amt.dn { color: var(--down); }
.trow .amt { font-size: 10.5px; margin-top: 2px; }
</style>
