<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { getPlan, fmtNum } from '../api'
import { openStock } from '../sheet'
import StageCard from '../components/StageCard.vue'
import ConceptBoard from '../components/ConceptBoard.vue'
import Ladder from '../components/Ladder.vue'
import SectorList from '../components/SectorList.vue'
import EntryCard from '../components/EntryCard.vue'
import LeaderRow from '../components/LeaderRow.vue'

const loading = ref(true)
const err = ref('')
const plan = ref(null)
let timer = null

async function load(silent = false) {
  if (!silent) loading.value = true
  err.value = ''
  try {
    plan.value = await getPlan()
    if (plan.value && plan.value.ok === false) err.value = plan.value.error || '读取失败'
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

    <template v-else-if="plan">
      <!-- ① 情绪阶段：今天能不能做 -->
      <StageCard :s="plan.sentiment" :verdict="plan.verdict" />

      <!-- ② 主线概念：做什么方向（A股炒概念不炒行业）-->
      <ConceptBoard
        :concepts="plan.concepts ? plan.concepts.main : []"
        :total="plan.concepts ? plan.concepts.total : 0"
        :available="plan.concepts ? plan.concepts.available : false"
        @open="openStock"
      />

      <!-- ③ 可执行标的：具体哪只 -->
      <div class="card">
        <div class="card-hd">
          ⚔️ 可执行标的
          <span class="tag">Gate 3+4</span>
          <span class="spacer" />
          <span class="tag">{{ plan.actionable.length }} 只</span>
        </div>
        <div class="card-bd">
          <div v-if="!plan.actionable.length" class="empty">
            <div class="ico">🛑</div>
            <div class="t">今日不出手</div>
            <div class="s">宁缺勿滥。等信号，不追。</div>
          </div>
          <template v-else>
            <EntryCard v-for="x in plan.actionable" :key="x.code" :x="x" @open="openStock" />
          </template>

          <div v-if="plan.rejected.length" style="margin-top:13px;padding-top:11px;border-top:1px dashed var(--line)">
            <div style="font-size:11.5px;color:var(--txt3);margin-bottom:7px">已否决</div>
            <div
              v-for="x in plan.rejected"
              :key="x.code"
              style="font-size:12.5px;color:var(--txt2);padding:7px 0;border-bottom:1px solid rgba(35,45,58,.5)"
            >
              <span style="color:var(--up);font-weight:700;margin-right:6px">✗</span>
              {{ x.name }}
              <span class="num" style="color:var(--txt3);font-size:11px">{{ x.code }}</span>
              — {{ x.veto }}
            </div>
          </div>
        </div>
      </div>

      <!-- ④ 情绪指标（佐证：为什么是这个阶段）-->
      <div class="card">
        <div class="card-hd">
          📊 情绪指标
          <span class="tag">Gate 0</span>
          <span class="spacer" />
          <span class="tag">{{ plan.date }}</span>
        </div>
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

          <div v-if="plan.sentiment.prev_gap_note" style="margin-top:11px;font-size:11.5px;color:var(--txt3);line-height:1.6">
            ℹ {{ plan.sentiment.prev_gap_note }}
          </div>

          <Ladder :ladder="plan.sentiment.ladder" />
        </div>
      </div>

      <!-- ⑤ 龙头强度：观察名单 -->
      <div v-if="plan.leaders.length" class="card">
        <div class="card-hd">
          👑 龙头强度
          <span class="tag">Gate 2</span>
          <span class="spacer" />
          <span class="tag">点击看诊断</span>
        </div>
        <div class="card-bd">
          <LeaderRow
            v-for="(l, i) in plan.leaders.slice(0, 10)"
            :key="l.code"
            :l="l"
            :rank="i + 1"
            @open="openStock"
          />
        </div>
      </div>

      <!-- ⑥ 行业（辅助视角）-->
      <SectorList
        :main="plan.mainlines.main"
        :excluded-count="plan.mainlines.excluded_count"
        :excluded-top="plan.mainlines.excluded_top"
      />
    </template>
  </div>
</template>
