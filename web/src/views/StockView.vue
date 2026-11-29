<script setup>
import { ref } from 'vue'
import { getStock, fmtPct, fmtNum } from '../api'
import { openStock } from '../sheet'

const q = ref('')
const loading = ref(false)
const err = ref('')
const d = ref(null)
const history = ref([])   // 本次会话查过的

async function search() {
  const code = q.value.trim()
  if (!code) return
  loading.value = true
  err.value = ''
  try {
    const r = await getStock(code)
    if (r.ok === false) {
      err.value = r.error || '未找到'
      d.value = null
    } else {
      d.value = r
      if (!history.value.find(h => h.code === r.code)) {
        history.value.unshift({ code: r.code, name: r.name, role: r.role, pnl: r.change_pct })
        if (history.value.length > 12) history.value.pop()
      }
    }
  } catch (e) {
    err.value = e.message
  } finally {
    loading.value = false
  }
}

function pick(code) {
  q.value = code
  search()
}

function blur() {
  if (document.activeElement) document.activeElement.blur()
}
</script>

<template>
  <div class="page">
    <div class="search">
      <input
        v-model="q"
        placeholder="输入代码或名称，如 600519 / 茅台"
        autocomplete="off"
        autocorrect="off"
        spellcheck="false"
        @keydown.enter.prevent="search(); blur()"
      />
      <button :disabled="loading || !q.trim()" @click="search(); blur()">
        {{ loading ? '…' : '诊断' }}
      </button>
    </div>

    <!-- 空态 -->
    <div v-if="!d && !err && !loading" class="empty">
      <div class="ico">🔍</div>
      <div class="t">查任意一只股票</div>
      <div class="s">
        看它在四层漏斗里是什么位置：<br />
        龙头 / 前排 / 跟风 / 杂毛 / 炸板 / 未涨停
      </div>
    </div>

    <div v-if="err" class="empty">
      <div class="ico">⚠</div>
      <div class="t">{{ err }}</div>
    </div>

    <div v-if="loading" class="card">
      <div class="card-bd"><div class="skeleton" style="height:110px" /></div>
    </div>

    <!-- 结果 -->
    <template v-if="d && !loading">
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
          <div style="margin-top:9px;font-size:14px;font-weight:600;color:var(--info)">{{ d.role }}</div>
          <div class="verdict-box" :class="d.role_level">{{ d.verdict }}</div>
        </div>
      </div>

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

      <div v-if="d.technical && Object.keys(d.technical).length" class="card">
        <div class="card-hd">技术面</div>
        <div class="card-bd">
          <div class="kv"><span class="k">今日换手 / 量比</span><span class="v num">{{ d.turnover ?? '—' }}% / {{ d.vol_ratio ?? '—' }}</span></div>
          <div class="kv"><span class="k">成交额</span><span class="v num">{{ d.amount ?? '—' }} 亿</span></div>
          <div class="kv"><span class="k">近5日 / 20日</span><span class="v num">{{ fmtPct(d.technical.chg_5d) }} / {{ fmtPct(d.technical.chg_20d) }}</span></div>
          <div class="kv">
            <span class="k">均线上方</span>
            <span class="v">
              <template v-if="['ma5','ma10','ma20','ma60'].filter(k => d.technical['above_' + k]).length">
                {{ ['ma5','ma10','ma20','ma60'].filter(k => d.technical['above_' + k]).join(' ').toUpperCase() }}
              </template>
              <template v-else>全部在下方</template>
            </span>
          </div>
          <div class="kv"><span class="k">量能（今/20日均）</span><span class="v num">{{ fmtNum(d.technical.vol_ratio_20, 2) }}</span></div>
          <div class="kv"><span class="k">近30日涨停</span><span class="v num">{{ d.technical.limit_up_30d }} 次（最长 {{ d.technical.max_streak_30d }} 连板）</span></div>
        </div>
      </div>

      <div v-if="d.entries && d.entries.length" class="card">
        <div class="card-hd">买点条件</div>
        <div class="card-bd">
          <div v-for="(e, i) in d.entries" :key="i">
            <div class="cond"><span class="tag go">{{ e.type }}</span><div class="tx">{{ e.trigger }}</div></div>
            <div class="cond"><span class="tag no">失效</span><div class="tx dim">{{ e.invalid }}</div></div>
          </div>
        </div>
      </div>

      <div v-if="d.veto" class="card">
        <div class="card-hd">否决原因</div>
        <div class="card-bd"><div class="verdict-box bad">{{ d.veto }}</div></div>
      </div>

      <div v-if="d.risks && d.risks.length" class="card">
        <div class="card-hd">风险提示</div>
        <div class="card-bd">
          <div v-for="(r, i) in d.risks" :key="i" style="font-size:12.5px;color:var(--up);padding:5px 0;line-height:1.55">⚠ {{ r }}</div>
        </div>
      </div>

      <button class="btn primary" @click="pick(d.code); openStock(d.code)">在诊断页打开（可加入持仓）</button>
    </template>

    <!-- 历史 -->
    <div v-if="history.length && !d" class="card">
      <div class="card-hd">最近查过</div>
      <div class="card-bd">
        <div v-for="h in history" :key="h.code" class="row tappable" @click="pick(h.code)">
          <div class="main">
            <div class="t1">{{ h.name }}<span class="code num">{{ h.code }}</span></div>
            <div class="t2">{{ h.role }}</div>
          </div>
          <div class="side">
            <div class="big num" :style="{ color: (h.pnl || 0) >= 0 ? 'var(--up)' : 'var(--down)' }">{{ fmtPct(h.pnl, 2) }}</div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.verdict-box {
  margin-top: 10px; padding: 10px 12px; border-radius: 9px;
  font-size: 13px; line-height: 1.6;
}
.verdict-box.good { background: rgba(47,184,122,.12); color: var(--down) }
.verdict-box.bad { background: rgba(240,82,74,.12); color: var(--up) }
.verdict-box.warn { background: rgba(224,163,58,.12); color: var(--warn) }
.verdict-box.info { background: rgba(95,107,122,.14); color: var(--txt2) }
</style>
