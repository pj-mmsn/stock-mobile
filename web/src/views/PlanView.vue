<script setup>
/**
 * 计划页 —— 3 个左右滑动分区
 *
 * 设计依据（我作为用户的实际体验）：
 *   折叠卡每次要重新点开 → 换成滑动 tab，位置记住
 *   首屏 1082px 超过一屏 → 热门股改横向卡片，压缩到 1 屏内
 *
 * 分区逻辑按「决策顺序」：
 *   ① 今日   ：能不能做 + 做什么 + 哪些票在涨      ← 90% 的时间只在这一页
 *   ② 资金   ：异动风险 + 龙虎榜 + 概念周期        ← 盘中/盘后验证用
 *   ③ 细节   ：买点条件 + 龙头强度 + 情绪指标 + 行业 ← 要做决定时深挖
 */
import { ref, onMounted, onUnmounted } from 'vue'
import { getPlan, getFreshness, fmtNum } from '../api'
import { openStock } from '../sheet'
import StageCard from '../components/StageCard.vue'
import SwipeTabs from '../components/SwipeTabs.vue'
import HotScroll from '../components/HotScroll.vue'
import AbnormalWatch from '../components/AbnormalWatch.vue'
import LhbFlow from '../components/LhbFlow.vue'
import ConceptLifecycle from '../components/ConceptLifecycle.vue'
import ConceptBoard from '../components/ConceptBoard.vue'
import Ladder from '../components/Ladder.vue'
import SectorList from '../components/SectorList.vue'
import EntryCard from '../components/EntryCard.vue'
import LeaderRow from '../components/LeaderRow.vue'

const loading = ref(true)
const err = ref('')
const plan = ref(null)
const fresh = ref(null)
const curTab = ref('today')
let timer = null

const TABS = [
  { key: 'today', label: '今日' },
  { key: 'fund', label: '资金' },
  { key: 'detail', label: '细节' },
]

async function load(silent = false) {
  if (!silent) loading.value = true
  err.value = ''
  try {
    const [p, f] = await Promise.allSettled([getPlan(), getFreshness()])
    if (p.status === 'fulfilled') {
      plan.value = p.value
      if (plan.value && plan.value.ok === false) err.value = plan.value.error || '读取失败'
    } else {
      err.value = p.reason?.message || '读取失败'
    }
    if (f.status === 'fulfilled') fresh.value = f.value
  } catch (e) {
    err.value = e.message
  } finally {
    loading.value = false
  }
}

function isTradingTime() {
  const n = new Date()
  if (n.getDay() === 0 || n.getDay() === 6) return false
  const m = n.getHours() * 60 + n.getMinutes()
  return m >= 555 && m <= 905
}

function schedule() {
  clearTimeout(timer)
  const iv = isTradingTime() ? 30000 : 300000
  timer = setTimeout(async () => {
    await load(true)
    schedule()
  }, iv)
}

function onVis() {
  if (!document.hidden) {
    load(true)
    schedule()
  }
}

onMounted(async () => {
  await load()
  schedule()
  document.addEventListener('visibilitychange', onVis)
})
onUnmounted(() => {
  clearTimeout(timer)
  document.removeEventListener('visibilitychange', onVis)
})

function metricCls(n, hi, lo) {
  if (hi != null && n >= hi) return 'up'
  if (lo != null && n <= lo) return 'down'
  return ''
}

function tabBadge(k) {
  if (!plan.value) return ''
  if (k === 'fund') {
    const n = plan.value.momentum?.counts?.super || 0
    return n ? String(n) : ''
  }
  return ''
}
</script>

<template>
  <div class="page">
    <div v-if="loading" class="card">
      <div class="card-bd">
        <div class="skeleton" style="height:88px" />
        <div class="skeleton" style="height:60px;margin-top:12px" />
      </div>
    </div>

    <div v-else-if="err" class="empty">
      <div class="ico">⚠</div>
      <div class="t">{{ err }}</div>
      <button class="btn" style="margin-top:14px;max-width:180px;margin-left:auto;margin-right:auto" @click="load()">重试</button>
    </div>

    <SwipeTabs v-else-if="plan" v-model="curTab" :tabs="TABS" storage-key="plan-tab-v2">
      <!-- ═══════════ ① 今日 ═══════════ -->
      <template #today>
        <StageCard :s="plan.sentiment" :verdict="plan.verdict" :ds="plan.data_status" />

        <!-- 今日可做 -->
        <div class="card todo">
          <div class="card-hd">
            ⚔️ 今日可做
            <span class="spacer" />
            <span class="tag">{{ plan.actionable.length }} 只</span>
          </div>
          <div class="card-bd">
            <div v-if="!plan.actionable.length" class="empty" style="padding:16px 0">
              <div class="ico">🛑</div>
              <div class="t">今日不出手</div>
              <div class="s">宁缺勿滥。等信号，不追。</div>
            </div>
            <div v-for="x in plan.actionable" :key="x.code" class="trow" @click="openStock(x.code)">
              <div class="l">
                <div class="nm">{{ x.name }} <span class="cd num">{{ x.code }}</span></div>
                <div class="tags">
                  <span class="tagx go">{{ (x.entries[0] || {}).type }}</span>
                  <span class="badge hot">{{ x.limit_count }}板</span>
                </div>
              </div>
              <div class="r">
                <div class="pos num">≤{{ Math.round((x.position || 0) * 100) }}%</div>
                <div class="sl num">止损 {{ x.stop_loss ?? '—' }}</div>
              </div>
            </div>
            <div v-if="plan.rejected.length" class="rejmin">
              另有 {{ plan.rejected.length }} 只被否决 ·
              <a @click.prevent="curTab = 'detail'">看原因</a>
            </div>
          </div>
        </div>

        <!-- 热门股（横向滑动）-->
        <HotScroll :mx="plan.momentum" @open="openStock" />

        <!-- 数据新鲜度（一行）-->
        <div v-if="fresh && fresh.ok" class="freshline">
          <span class="dot" :class="fresh.stale ? 'bad' : 'ok'" />
          <span>{{ (fresh.items.find(i => i.key === 'quotes') || {}).age || '—' }} 行情</span>
          <span class="sep">·</span>
          <span>{{ (fresh.items.find(i => i.key === 'trend') || fresh.items.find(i => i.key === 'momentum') || {}).age || '—' }} 趋势</span>
          <span class="sep">·</span>
          <span>{{ (fresh.items.find(i => i.key === 'ztpool') || {}).age || '—' }} 涨停池</span>
          <span class="sp" />
          <span class="sv">← 左右滑动看更多</span>
        </div>
      </template>

      <!-- ═══════════ ② 资金 ═══════════ -->
      <template #fund>
        <div class="pane-title">异动与资金</div>
        <AbnormalWatch :mx="plan.momentum" @open="openStock" />
        <LhbFlow :flow="plan.lhb_flow" @open="openStock" />
        <ConceptLifecycle :lc="plan.lifecycle" @open="openStock" />
      </template>

      <!-- ═══════════ ③ 细节 ═══════════ -->
      <template #detail>
        <div class="pane-title">买点与强度</div>

        <div v-if="plan.actionable.length" class="card">
          <div class="card-hd">📋 买点条件<span class="spacer" /><span class="tag">回测校准</span></div>
          <div class="card-bd">
            <EntryCard v-for="x in plan.actionable" :key="x.code" :x="x" @open="openStock" />
          </div>
        </div>

        <div v-if="plan.leaders.length" class="card">
          <div class="card-hd">👑 龙头强度<span class="spacer" /><span class="tag">{{ plan.leaders.length }} 只</span></div>
          <div class="card-bd">
            <LeaderRow
              v-for="(l, i) in plan.leaders.slice(0, 10)"
              :key="l.code" :l="l" :rank="i + 1" @open="openStock"
            />
          </div>
        </div>

        <div class="card">
          <div class="card-hd">🏷️ 主线概念<span class="spacer" /><span class="tag">{{ plan.concepts?.total || 0 }} 个在涨</span></div>
          <div class="card-bd">
            <ConceptBoard
              :concepts="plan.concepts ? plan.concepts.main : []"
              :total="plan.concepts ? plan.concepts.total : 0"
              :available="plan.concepts ? plan.concepts.available : false"
              @open="openStock"
            />
          </div>
        </div>

        <div v-if="plan.rejected.length" class="card">
          <div class="card-hd">🚫 已否决<span class="spacer" /><span class="tag">{{ plan.rejected.length }} 只</span></div>
          <div class="card-bd">
            <div v-for="x in plan.rejected" :key="x.code" class="rejrow" @click="openStock(x.code)">
              <div class="rn">{{ x.name }} <span class="rc num">{{ x.code }}</span></div>
              <div class="rv">{{ x.veto }}</div>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-hd">📊 情绪指标<span class="spacer" /><span class="tag">{{ plan.date }}</span></div>
          <div class="card-bd">
            <div class="metrics">
              <div class="metric">
                <div class="v num" :class="metricCls(plan.sentiment.n_zt, 100, 40)">{{ plan.sentiment.n_zt }}</div>
                <div class="k">涨停家数</div>
              </div>
              <div class="metric">
                <div class="v num" :class="plan.sentiment.break_rate > 30 ? 'down' : plan.sentiment.break_rate < 15 ? 'up' : ''">
                  {{ fmtNum(plan.sentiment.break_rate) }}%
                </div>
                <div class="k">炸板率</div>
              </div>
              <div class="metric">
                <div class="v num" :class="plan.sentiment.max_board >= 5 ? 'up' : ''">{{ plan.sentiment.max_board }}板</div>
                <div class="k">连板高度</div>
              </div>
              <div class="metric">
                <div class="v num">{{ plan.sentiment.n_lian }}</div>
                <div class="k">连板家数</div>
              </div>
              <div class="metric">
                <div class="v num" :class="plan.sentiment.promotion >= 30 ? 'up' : ''">
                  {{ plan.sentiment.promotion == null ? '—' : fmtNum(plan.sentiment.promotion) + '%' }}
                </div>
                <div class="k">首板晋级率</div>
              </div>
              <div class="metric">
                <div class="v num" :class="plan.sentiment.premium > 0 ? 'up' : plan.sentiment.premium < -2 ? 'down' : ''">
                  {{ plan.sentiment.premium == null ? '—' : (plan.sentiment.premium > 0 ? '+' : '') + fmtNum(plan.sentiment.premium) + '%' }}
                </div>
                <div class="k">昨涨停溢价</div>
              </div>
            </div>
            <div v-if="plan.sentiment.prev_gap_note" style="margin-top:10px;font-size:11px;color:var(--txt3);line-height:1.6">
              ℹ {{ plan.sentiment.prev_gap_note }}
            </div>
            <Ladder :ladder="plan.sentiment.ladder" />
          </div>
        </div>

        <div class="card">
          <div class="card-hd">🏭 行业板块<span class="spacer" /><span class="tag">辅助</span></div>
          <div class="card-bd">
            <SectorList
              :main="plan.mainlines.main"
              :excluded-count="plan.mainlines.excluded_count"
              :excluded-top="plan.mainlines.excluded_top"
              bare
            />
          </div>
        </div>

        <div v-if="fresh && fresh.ok" class="card">
          <div class="card-hd">🕐 数据新鲜度<span class="spacer" /><span class="tag">{{ fresh.stale ? '⚠ 有数据过期' : '全部正常' }}</span></div>
          <div class="card-bd">
            <div class="frow" v-for="it in fresh.items" :key="it.key">
              <span class="fn">{{ it.name }}</span>
              <span class="fd">{{ it.detail }}</span>
              <span class="fa" :class="{ old: (it.age_s || 0) > 86400 * 2 }">{{ it.age }}</span>
            </div>
          </div>
        </div>
      </template>
    </SwipeTabs>
  </div>
</template>

<style scoped>
.pane-title {
  font-size: 11.5px; color: var(--txt3); padding: 2px 2px 9px;
  letter-spacing: .3px;
}

.card.todo { border-color: rgba(74, 158, 255, .32); }
.card.todo .card-bd { padding-top: 8px; }
.trow {
  display: flex; align-items: center; gap: 10px;
  padding: 10px 0; border-bottom: 1px solid rgba(35, 45, 58, .55);
  cursor: pointer;
}
.trow:last-of-type { border-bottom: none; }
.trow:active { opacity: .75; }
.trow .l { flex: 1; min-width: 0; }
.trow .nm { font-size: 15px; font-weight: 650; }
.trow .cd { font-size: 11px; color: var(--txt3); font-weight: 400; }
.trow .tags { display: flex; gap: 6px; margin-top: 5px; flex-wrap: wrap; }
.tagx { font-size: 10.5px; font-weight: 700; padding: 1px 7px; border-radius: 5px; }
.tagx.go { background: rgba(47, 184, 122, .16); color: var(--down); }
.trow .r { text-align: right; flex-shrink: 0; }
.trow .pos { font-size: 15px; font-weight: 700; color: var(--warn); }
.trow .sl { font-size: 10.5px; color: var(--txt3); margin-top: 3px; }
.rejmin {
  margin-top: 9px; padding-top: 8px; border-top: 1px dashed var(--line2);
  font-size: 11.5px; color: var(--txt3);
  display: flex; align-items: center; gap: 4px;
}
.rejmin a {
  color: var(--info); cursor: pointer; font-weight: 600;
  padding: 4px 2px; text-decoration: none;
}

.rejrow {
  padding: 9px 0; border-bottom: 1px solid rgba(35, 45, 58, .5);
  cursor: pointer;
}
.rejrow:last-of-type { border-bottom: none; }
.rejrow:active { opacity: .7; }
.rejrow .rn { font-size: 13.5px; font-weight: 600; }
.rejrow .rc { font-size: 10.5px; color: var(--txt3); font-weight: 400; }
.rejrow .rv { font-size: 11.5px; color: var(--txt3); margin-top: 3px; line-height: 1.55; }

.freshline {
  display: flex; align-items: center; gap: 6px;
  margin: 2px 2px 10px; padding: 0 2px;
  font-size: 11px; color: var(--txt3);
}
.freshline .dot { width: 6px; height: 6px; border-radius: 50%; flex-shrink: 0; }
.freshline .dot.ok { background: var(--down); }
.freshline .dot.bad { background: var(--up); }
.freshline .sep { opacity: .5; }
.freshline .sp { flex: 1; }
.freshline .sv { opacity: .7; }

.frow { display: flex; align-items: baseline; gap: 8px; padding: 7px 0; border-bottom: 1px solid rgba(35,45,58,.5); font-size: 12px; }
.frow:last-of-type { border-bottom: none; }
.frow .fn { width: 76px; flex-shrink: 0; color: var(--txt2); }
.frow .fd { flex: 1; min-width: 0; color: var(--txt3); font-size: 11px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.frow .fa { color: var(--txt3); font-size: 11px; flex-shrink: 0; }
.frow .fa.old { color: var(--warn); }
</style>
