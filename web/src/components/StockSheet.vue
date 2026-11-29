<script setup>
/**
 * 个股诊断抽屉
 *
 * ⚠️ 2026-11-30 重写：修复「手机上关不掉」的严重 bug
 *
 * 原来有 4 个问题：
 *   1. × 按钮只有 23×26px，手机上点不准（iOS 建议 44×44）
 *   2. 不支持右划关闭（iOS 用户本能会右划）
 *   3. 点空白处关不掉 —— .sheet 是 inset:0 全屏，把 .sheet-mask 完全盖住了
 *   4. 安卓返回键 / 浏览器返回都关不掉
 *
 * 现在提供 5 种关闭方式：
 *   ① 右上角大号 × 按钮（44×44 可点区）
 *   ② 右划关闭
 *   ③ 下滑关闭（露出顶部遮罩时可点）
 *   ④ 点顶部遮罩
 *   ⑤ 安卓返回键 / ESC
 */
import { ref, watch, onMounted, onUnmounted } from 'vue'
import { getStock, addHolding } from '../api'
import { sheetCode, closeStock } from '../sheet'
import StockDetail from './StockDetail.vue'

const loading = ref(true)
const err = ref('')
const d = ref(null)
const adding = ref(false)

/* ── 快速跳转：抽屉内容有 5~6 屏，没有导航很难找东西 ── */
const sections = ref([])
const bdEl = ref(null)

function buildSections() {
  sections.value = []
  const bd = bdEl.value
  if (!bd) return
  // 等 DOM 渲染完
  requestAnimationFrame(() => {
    const cards = [...bd.querySelectorAll('.card')].filter((c) => c.querySelector('.card-hd'));
    sections.value = cards.map((c, i) => {
      c.setAttribute('data-sec', String(i));
      const hd = c.querySelector('.card-hd');
      let title = (hd.innerText || '').split(String.fromCharCode(10))[0].trim();
      title = title
        .replace(/[\u{1F000}-\u{1FAFF}\u{2190}-\u{23FF}\u{2600}-\u{27BF}\u{FE00}-\u{FE0F}\u{2B00}-\u{2BFF}\u{25A0}-\u{25FF}]/gu, '')
        .replace(/\s+/g, ' ')
        .trim()
        .replace(/\s*[0-9]+\s*[\u4e2a\u6761\u53ea\u5bb6]?$/, '')
        .trim();
      return { i, title: title.slice(0, 6) };
    });
  })
}

function jumpTo(i) {
  const bd = bdEl.value
  if (!bd) return
  const el = bd.querySelector(`[data-sec="${i}"]`)
  if (!el) return
  const top = el.offsetTop - bd.offsetTop - 54
  bd.scrollTo({ top: Math.max(0, top), behavior: 'smooth' })
}

/* ── 手势状态 ── */
const dx = ref(0)
const dy = ref(0)
const dragging = ref(false)
let sx = 0, sy = 0, locked = ''    // locked: '' | 'x' | 'y'

const MASK_H = 64       // 顶部露出的遮罩高度（可点关闭）

/**
 * 判断触摸起点是否落在「自己处理横滑」的区域：
 *   - canvas / svg（K线图、分时图）
 *   - 横向可滚动的容器（跳转 chips 栏等）
 * 这些地方不能接管右划关闭，否则看图表时会误关抽屉。
 */
function isInteractive(el) {
  let n = el
  let depth = 0
  while (n && n !== document.body && depth < 10) {
    const tag = (n.tagName || '').toLowerCase()
    if (tag === 'canvas' || tag === 'svg') return true
    try {
      const st = window.getComputedStyle(n)
      if ((st.overflowX === 'auto' || st.overflowX === 'scroll') &&
          n.scrollWidth > n.clientWidth + 4) return true
    } catch {}
    n = n.parentElement
    depth++
  }
  return false
}

function onStart(e) {
  if (e.touches.length > 1) return
  const t = e.touches[0]
  // 图表/横向滚动区自己处理手势，不接管
  if (isInteractive(e.target)) {
    dragging.value = false
    return
  }
  sx = t.clientX
  sy = t.clientY
  dragging.value = true
  locked = ''
  dx.value = 0
  dy.value = 0
}

function onMove(e) {
  if (!dragging.value) return
  const t = e.touches[0]
  const mx = t.clientX - sx
  const my = t.clientY - sy
  if (!locked) {
    if (Math.abs(mx) < 10 && Math.abs(my) < 10) return
    locked = Math.abs(mx) > Math.abs(my) ? 'x' : 'y'
  }
  if (locked === 'x') {
    // 右划关闭（只允许向右）
    dx.value = Math.max(0, mx)
  } else {
    // 下滑关闭（只允许向下）
    dy.value = Math.max(0, my)
  }
}

function onEnd() {
  if (!dragging.value) return
  dragging.value = false
  const w = window.innerWidth
  if (locked === 'x' && dx.value > w * 0.28) {
    closeStock()
    return
  }
  if (locked === 'y' && dy.value > 110) {
    closeStock()
    return
  }
  dx.value = 0
  dy.value = 0
  locked = ''
}

const sheetStyle = () => ({
  transform: `translate(${dx.value}px, ${dy.value}px)`,
  transition: dragging.value ? 'none' : 'transform .26s cubic-bezier(.25,.8,.25,1)',
})

/* ── 安卓返回键 / ESC ── */
function onKey(e) {
  if (e.key === 'Escape') closeStock()
}
let pushedState = false

function pushHistory() {
  if (pushedState) return
  try {
    history.pushState({ sheet: 1 }, '')
    pushedState = true
  } catch {}
}

function onPop() {
  if (pushedState) {
    pushedState = false
    closeStock()
  }
}

async function load() {
  if (!sheetCode.value) return
  loading.value = true
  err.value = ''
  d.value = null
  try {
    const r = await getStock(sheetCode.value)
    if (r.ok === false) err.value = r.error || '查询失败'
    else d.value = r
  } catch (e) {
    err.value = e.message
  } finally {
    loading.value = false
    buildSections()
  }
}

onMounted(() => {
  load()
  document.addEventListener('keydown', onKey)
  window.addEventListener('popstate', onPop)
  pushHistory()
  dx.value = 0
  dy.value = 0
})

onUnmounted(() => {
  document.removeEventListener('keydown', onKey)
  window.removeEventListener('popstate', onPop)
})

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
</script>

<template>
  <!-- 顶部遮罩：可点击关闭 -->
  <div class="top-mask" :style="{ height: MASK_H + 'px' }" @click="closeStock">
    <span class="mask-hint">点击空白处关闭</span>
  </div>

  <!-- 抽屉本体 -->
  <div
    class="sheet"
    :style="sheetStyle()"
    @touchstart.passive="onStart"
    @touchmove="onMove"
    @touchend="onEnd"
    @touchcancel="onEnd"
  >
    <div class="sheet-hd">
      <span class="grab" />
      <span class="t">{{ d ? `${d.name} ${d.code}` : '个股诊断' }}</span>
      <button class="x" @click="closeStock" aria-label="关闭">
        <span>×</span>
      </button>
    </div>

    <!-- 快速跳转 chips -->
    <div v-if="sections.length > 2" class="jumpbar">
      <button v-for="x in sections" :key="x.i" @click="jumpTo(x.i)">{{ x.title }}</button>
    </div>

    <div ref="bdEl" class="sheet-bd">
      <div v-if="loading" class="empty">
        <div class="spin" />
        <div class="t" style="margin-top:10px">正在分析…</div>
      </div>

      <div v-else-if="err" class="empty">
        <div class="ico">⚠</div>
        <div class="t">{{ err }}</div>
        <button class="btn" style="margin-top:14px;max-width:160px;margin-left:auto;margin-right:auto" @click="closeStock">关闭</button>
      </div>

      <template v-else-if="d">
        <StockDetail :d="d" />
        <button class="btn primary" :disabled="adding" @click="doAdd">
          {{ adding ? '处理中…' : '＋ 加入持仓，开始跟踪' }}
        </button>
        <button class="btn" style="margin-top:10px" @click="closeStock">关闭</button>
      </template>
    </div>
  </div>
</template>

<style scoped>
/* 顶部遮罩：露出 64px，点击关闭。这是原来最大的 bug —— 全屏面板把遮罩盖住了 */
.top-mask {
  position: fixed; top: 0; left: 0; right: 0; z-index: 89;
  background: rgba(0, 0, 0, .55);
  display: flex; align-items: flex-end; justify-content: center;
  padding-bottom: 6px;
}
.top-mask .mask-hint {
  font-size: 10px; color: rgba(255, 255, 255, .5);
  letter-spacing: .5px;
}

.sheet {
  position: fixed; left: 0; right: 0; bottom: 0;
  top: 64px;
  z-index: 90;
  max-width: 680px; margin: 0 auto;
  background: var(--bg);
  border-radius: 16px 16px 0 0;
  box-shadow: 0 -8px 30px rgba(0, 0, 0, .5);
  display: flex; flex-direction: column;
  animation: up .26s cubic-bezier(.25, .8, .25, 1);
  touch-action: pan-y;
}
@keyframes up {
  from { transform: translateY(6%); opacity: .7 }
  to { transform: none; opacity: 1 }
}

.sheet-hd {
  display: flex; align-items: center; gap: 10px;
  padding: 10px 12px 10px 16px;
  border-bottom: 1px solid var(--line);
  position: relative;
  flex-shrink: 0;
}
.sheet-hd .grab {
  position: absolute; top: 5px; left: 50%; transform: translateX(-50%);
  width: 34px; height: 3px; border-radius: 2px;
  background: var(--line2);
}
.sheet-hd .t {
  flex: 1; min-width: 0; font-size: 15px; font-weight: 650;
  margin-top: 4px;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}

/* ⭐ 关键修复：× 按钮加大到 44×44（iOS HIG 最小可点区） */
.sheet-hd .x {
  flex-shrink: 0;
  width: 44px; height: 44px;
  margin: -6px -6px -6px 0;
  display: flex; align-items: center; justify-content: center;
  background: transparent; border: none; border-radius: 10px;
  color: var(--txt2); cursor: pointer;
  -webkit-tap-highlight-color: transparent;
}
.sheet-hd .x span { font-size: 28px; line-height: 1; margin-top: -2px; }
.sheet-hd .x:active { background: rgba(255, 255, 255, .08); color: var(--txt); }

.jumpbar {
  display: flex; gap: 6px; overflow-x: auto; flex-shrink: 0;
  padding: 9px 12px; border-bottom: 1px solid var(--line);
  scrollbar-width: none;
}
.jumpbar::-webkit-scrollbar { display: none; }
.jumpbar button {
  flex-shrink: 0; min-height: 30px; padding: 6px 11px;
  background: var(--surface2); border: 1px solid var(--line2);
  border-radius: 8px; color: var(--txt2);
  font-size: 11.5px; font-weight: 600; white-space: nowrap;
  cursor: pointer; font-family: inherit;
}
.jumpbar button:active { background: rgba(74, 158, 255, .16); color: var(--info); }

.sheet-bd {
  flex: 1; overflow-y: auto; -webkit-overflow-scrolling: touch;
  padding: 14px 16px calc(30px + var(--safe-b));
}
</style>
