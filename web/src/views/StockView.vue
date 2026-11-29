<script setup>
/**
 * 个股诊断页
 *
 * 2026-11-30 改进（用户视角）：
 *   1. 「最近查过」持久化到 localStorage，刷新/重进都还在（原来只存内存，一刷就没）
 *   2. 加「热门股」快捷入口 —— 用户进来不知道该搜什么，直接点热点票
 *   3. 搜索框加大加显眼
 */
import { ref, onMounted } from 'vue'
import { getStock, getPlan, fmtPct, fmtNum } from '../api'
import { openStock } from '../sheet'
import StockDetail from '../components/StockDetail.vue'

const HK = 'sm-stock-history'

const q = ref('')
const loading = ref(false)
const err = ref('')
const d = ref(null)
const history = ref([])
const hot = ref([])

function loadHistory() {
  try {
    const s = JSON.parse(localStorage.getItem(HK) || '[]')
    if (Array.isArray(s)) history.value = s.slice(0, 12)
  } catch {}
}

function saveHistory() {
  try {
    localStorage.setItem(HK, JSON.stringify(history.value.slice(0, 12)))
  } catch {}
}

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
      const i = history.value.findIndex((h) => h.code === r.code)
      if (i >= 0) history.value.splice(i, 1)
      history.value.unshift({
        code: r.code, name: r.name, role: r.role, chg: r.change_pct,
      })
      if (history.value.length > 12) history.value.pop()
      saveHistory()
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

function clearHistory() {
  history.value = []
  saveHistory()
}

onMounted(async () => {
  loadHistory()
  // 热门股快捷入口：用户进来不知道该搜什么
  try {
    const p = await getPlan()
    hot.value = (p?.momentum?.hot || []).slice(0, 8).map((x) => ({
      code: x.code, name: x.name, chg: x.chg, chg20: x.chg20,
      in_zt: x.in_zt, level: x.level,
    }))
  } catch {}
})
</script>

<template>
  <div class="page">
    <!-- 搜索框（加大加显眼）-->
    <div class="bigsearch">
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

    <div v-if="!d && !err && !loading" class="hint">
      看它在四层漏斗里是什么位置：龙头 / 前排 / 跟风 / 杂毛 / 炸板 / 未涨停
    </div>

    <div v-if="err" class="empty">
      <div class="ico">⚠</div>
      <div class="t">{{ err }}</div>
    </div>

    <div v-if="loading" class="card">
      <div class="card-bd"><div class="skeleton" style="height:110px" /></div>
    </div>

    <template v-if="d && !loading">
      <StockDetail :d="d" />
      <button class="btn primary" @click="openStock(d.code)">在抽屉中打开（可加入持仓）</button>
    </template>

    <!-- 最近查过（持久化）-->
    <div v-if="history.length && !d && !loading" class="card">
      <div class="card-hd">
        🕘 最近查过
        <span class="spacer" />
        <button class="mini" @click="clearHistory">清空</button>
      </div>
      <div class="card-bd">
        <div v-for="h in history" :key="h.code" class="row tappable" @click="pick(h.code)">
          <div class="main">
            <div class="t1">{{ h.name }}<span class="code num">{{ h.code }}</span></div>
            <div class="t2">{{ h.role }}</div>
          </div>
          <div class="side">
            <div class="big num" :style="{ color: (h.chg || 0) >= 0 ? 'var(--up)' : 'var(--down)' }">
              {{ fmtPct(h.chg, 2) }}
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 热门股快捷入口 -->
    <div v-if="hot.length && !d && !loading" class="card">
      <div class="card-hd">
        🔥 现在最热
        <span class="spacer" />
        <span class="tag">点一下直接诊断</span>
      </div>
      <div class="card-bd">
        <div class="hotgrid">
          <div v-for="x in hot" :key="x.code" class="hotc" @click="pick(x.code)">
            <div class="hn">
              {{ x.name }}
              <span v-if="x.in_zt" class="ht">涨停</span>
            </div>
            <div class="hc num" :class="(x.chg || 0) >= 0 ? 'up' : 'dn'">{{ fmtPct(x.chg) }}</div>
            <div class="h20 num">20日 {{ fmtPct(x.chg20) }}</div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.bigsearch {
  display: flex; gap: 8px; margin-bottom: 12px;
}
.bigsearch input {
  flex: 1; min-width: 0; height: 46px;
  background: var(--surface); border: 1px solid var(--line2);
  border-radius: 12px; padding: 0 15px;
  color: var(--txt); font-size: 15px; outline: none;
  font-family: inherit;
}
.bigsearch input:focus { border-color: var(--info); }
.bigsearch input::placeholder { color: var(--txt3); font-size: 13.5px; }
.bigsearch button {
  flex-shrink: 0; min-width: 74px; height: 46px;
  background: var(--info); border: none; border-radius: 12px;
  color: #fff; font-size: 14px; font-weight: 650;
  cursor: pointer; font-family: inherit;
}
.bigsearch button:disabled { background: var(--surface2); color: var(--txt3); }
.bigsearch button:active:not(:disabled) { opacity: .8; }

.hint {
  font-size: 12px; color: var(--txt3); line-height: 1.7;
  padding: 2px 4px 14px;
}
.mini {
  font-size: 11px; color: var(--txt3); background: none;
  border: none; padding: 6px 4px; cursor: pointer; font-family: inherit;
}
.mini:active { color: var(--txt2); }

.hotgrid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; }
.hotc {
  background: var(--surface2); border: 1px solid var(--line2);
  border-radius: 10px; padding: 10px 11px; cursor: pointer;
  min-height: 44px;
}
.hotc:active { opacity: .7; }
.hotc .hn { font-size: 13px; font-weight: 600; display: flex; align-items: center; gap: 5px; }
.hotc .ht {
  font-size: 9.5px; background: rgba(240, 82, 74, .2); color: var(--up);
  padding: 0 4px; border-radius: 3px; font-weight: 700;
}
.hotc .hc { font-size: 15px; font-weight: 700; margin-top: 4px; }
.hotc .hc.up { color: var(--up); }
.hotc .hc.dn { color: var(--down); }
.hotc .h20 { font-size: 10.5px; color: var(--txt3); margin-top: 2px; }
</style>
