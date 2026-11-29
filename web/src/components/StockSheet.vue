<script setup>
import { ref, watch, onMounted } from 'vue'
import { getStock, addHolding, fmtPct, fmtNum } from '../api'
import { sheetCode, closeStock } from '../sheet'

const loading = ref(true)
const err = ref('')
const d = ref(null)
const adding = ref(false)

async function load() {
  if (!sheetCode.value) return
  loading.value = true
  err.value = ''
  d.value = null
  try {
    d.value = await getStock(sheetCode.value)
    if (d.value && d.value.ok === false) {
      err.value = d.value.error || '查询失败'
      d.value = null
    }
  } catch (e) {
    err.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)
watch(sheetCode, load)

async function doAdd() {
  if (!d.value) return
  const cost = prompt(`「${d.value.name}」买入成本价：`, d.value.price ?? '')
  if (!cost) return
  const sh = prompt('股数（可留空，只跟踪不记金额）：', '')
  adding.value = true
  try {
    const r = await addHolding({
      code: d.value.code,
      cost: parseFloat(cost),
      shares: sh ? parseInt(sh, 10) : 0,
    })
    if (r.ok) {
      alert('已加入持仓')
      closeStock()
    } else {
      alert('失败：' + (r.error || ''))
    }
  } catch (e) {
    alert('失败：' + e.message)
  } finally {
    adding.value = false
  }
}

const LEVEL_CLASS = { good: 'ok', bad: 'hot', warn: 'warn', info: 'gray' }
</script>

<template>
  <div class="sheet-wrap">
    <div class="sheet-mask" @click="closeStock" />
    <div class="sheet">
      <div class="sheet-hd">
        <span class="t">{{ d ? `${d.name} ${d.code}` : '个股诊断' }}</span>
        <button class="x" @click="closeStock">×</button>
      </div>

      <div class="sheet-bd">
        <div v-if="loading" class="empty">
          <div class="spin" />
          <div class="t" style="margin-top:10px">正在分析…</div>
        </div>

        <div v-else-if="err" class="empty">
          <div class="ico">⚠</div>
          <div class="t">{{ err }}</div>
        </div>

        <template v-else-if="d">
          <!-- 概览 -->
          <div class="card">
            <div class="card-bd">
              <div style="display:flex;align-items:baseline;gap:9px;flex-wrap:wrap">
                <span style="font-size:20px;font-weight:700">{{ d.name }}</span>
                <span class="num" style="font-size:12px;color:var(--txt3)">{{ d.code }}</span>
                <span
                  class="num"
                  style="margin-left:auto;font-size:19px;font-weight:700"
                  :style="{ color: (d.change_pct || 0) >= 0 ? 'var(--up)' : 'var(--down)' }"
                >{{ d.price ?? '—' }}</span>
              </div>
              <div style="margin-top:8px;font-size:14px;font-weight:600;color:var(--info)">
                {{ d.role }}
              </div>
              <div
                class="verdict-box"
                :class="d.role_level"
              >{{ d.verdict }}</div>
            </div>
          </div>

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
            <div class="card-hd">板块地位</div>
            <div class="card-bd">
              <div class="kv">
                <span class="k">所属板块</span>
                <span class="v">
                  {{ d.sector.industry }}
                  <span class="badge" :class="d.sector.is_main ? 'ok' : 'warn'">{{ d.sector.is_main ? '主线' : '非主线' }}</span>
                </span>
              </div>
              <div class="kv"><span class="k">板块涨停数</span><span class="v num">{{ d.sector.n_zt }} 家</span></div>
              <div class="kv"><span class="k">板块最高板</span><span class="v num">{{ d.sector.max_board }} 板</span></div>
              <div class="kv"><span class="k">板块内连板</span><span class="v num">{{ d.sector.n_lian }} 家</span></div>
              <div v-if="d.sector.rank_in_sector" class="kv">
                <span class="k">板块内排名</span><span class="v num">第 {{ d.sector.rank_in_sector }} 位</span>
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
              <div class="kv"><span class="k">均线上方</span><span class="v">
                <template v-if="['ma5','ma10','ma20','ma60'].filter(k => d.technical['above_' + k]).length">
                  {{ ['ma5','ma10','ma20','ma60'].filter(k => d.technical['above_' + k]).join(' ').toUpperCase() }}
                </template>
                <template v-else>全部在下方</template>
              </span></div>
              <div class="kv"><span class="k">量能（今/20日均）</span><span class="v num">{{ fmtNum(d.technical.vol_ratio_20, 2) }}</span></div>
              <div class="kv"><span class="k">近30日涨停</span><span class="v num">{{ d.technical.limit_up_30d }} 次（最长 {{ d.technical.max_streak_30d }} 连板）</span></div>
            </div>
          </div>

          <!-- 买点 -->
          <div v-if="d.entries && d.entries.length" class="card">
            <div class="card-hd">买点条件</div>
            <div class="card-bd">
              <div v-for="(e, i) in d.entries" :key="i">
                <div class="cond">
                  <span class="tag go">{{ e.type }}</span>
                  <div class="tx">{{ e.trigger }}</div>
                </div>
                <div class="cond">
                  <span class="tag no">失效</span>
                  <div class="tx dim">{{ e.invalid }}</div>
                </div>
                <div v-if="e.note" class="cond">
                  <span class="tag why">依据</span>
                  <div class="tx dim">{{ e.note }}</div>
                </div>
              </div>
            </div>
          </div>

          <!-- 否决 -->
          <div v-if="d.veto" class="card">
            <div class="card-hd">否决原因</div>
            <div class="card-bd">
              <div class="verdict-box bad">{{ d.veto }}</div>
            </div>
          </div>

          <!-- 风险 -->
          <div v-if="d.risks && d.risks.length" class="card">
            <div class="card-hd">风险提示</div>
            <div class="card-bd">
              <div v-for="(r, i) in d.risks" :key="i" style="font-size:12.5px;color:var(--up);padding:5px 0;line-height:1.55">
                ⚠ {{ r }}
              </div>
            </div>
          </div>

          <div style="font-size:11.5px;color:var(--txt3);padding:6px 2px 14px;line-height:1.7">
            数据日 {{ d.date }} · 当前情绪 {{ d.sentiment?.stage }} · 仓位上限
            {{ Math.round((d.sentiment?.position_max || 0) * 100) }}%
          </div>

          <button class="btn primary" :disabled="adding" @click="doAdd">
            {{ adding ? '处理中…' : '＋ 加入持仓，开始跟踪' }}
          </button>
        </template>
      </div>
    </div>
  </div>
</template>

<style scoped>
.sheet-mask {
  position: fixed; inset: 0; z-index: 90;
  background: rgba(0, 0, 0, .55);
}
.sheet {
  position: fixed; inset: 0; z-index: 91;
  max-width: 680px; margin: 0 auto;
  background: var(--bg);
  display: flex; flex-direction: column;
  animation: up .24s cubic-bezier(.4, 0, .2, 1);
}
@keyframes up { from { transform: translateY(3%); opacity: .6 } to { transform: none; opacity: 1 } }
.sheet-hd {
  display: flex; align-items: center; gap: 10px;
  padding: 12px 16px; border-bottom: 1px solid var(--line);
  background: rgba(11, 15, 20, .98);
  backdrop-filter: blur(14px);
}
.sheet-hd .t {
  flex: 1; min-width: 0; font-size: 15px; font-weight: 650;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.sheet-hd .x {
  background: none; border: none; color: var(--txt2);
  font-size: 26px; line-height: 1; padding: 0 4px; cursor: pointer;
}
.sheet-bd {
  flex: 1; overflow-y: auto; -webkit-overflow-scrolling: touch;
  padding: 14px 16px calc(30px + var(--safe-b));
}
.verdict-box {
  margin-top: 10px; padding: 10px 12px; border-radius: 9px;
  font-size: 13px; line-height: 1.6;
}
.verdict-box.good { background: rgba(47,184,122,.12); color: var(--down) }
.verdict-box.bad { background: rgba(240,82,74,.12); color: var(--up) }
.verdict-box.warn { background: rgba(224,163,58,.12); color: var(--warn) }
.verdict-box.info { background: rgba(95,107,122,.14); color: var(--txt2) }
</style>
