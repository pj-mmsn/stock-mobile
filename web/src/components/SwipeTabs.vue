<script setup>
/**
 * 左右滑动的分区容器（替代折叠卡）
 *
 * 为什么不用折叠卡：
 *   1. 每次进页面都要重新点开
 *   2. 点开后页面又变很长
 *   3. 折叠卡之间有信息断层，想对比着看很麻烦
 *
 * 这个组件提供：
 *   - 顶部 segment 切换 + 左右滑动切换
 *   - 记住上次的位置（localStorage）
 *   - 只渲染当前页（省性能）
 */
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'

const props = defineProps({
  tabs: { type: Array, required: true },   // [{key, label, badge?}]
  storageKey: { type: String, default: 'plan-tab' },
  modelValue: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue'])

const cur = ref(0)
const wrap = ref(null)
const dragX = ref(0)
const dragging = ref(false)
let startX = 0
let startY = 0
let locked = false     // 已确定是横向滑动

function initIdx() {
  if (props.modelValue) {
    const i = props.tabs.findIndex((t) => t.key === props.modelValue)
    if (i >= 0) { cur.value = i; return }
  }
  try {
    const saved = localStorage.getItem(props.storageKey)
    const i = props.tabs.findIndex((t) => t.key === saved)
    if (i >= 0) cur.value = i
  } catch {}
}

function go(i) {
  if (i < 0 || i >= props.tabs.length) return
  cur.value = i
  try {
    localStorage.setItem(props.storageKey, props.tabs[i].key)
  } catch {}
  emit('update:modelValue', props.tabs[i].key)
}

watch(cur, () => {
  try { localStorage.setItem(props.storageKey, props.tabs[cur.value].key) } catch {}
  emit('update:modelValue', props.tabs[cur.value].key)
})

/**
 * 判断触摸起点所属的区域是否「自己处理横向手势」，是则该次手势不切换分区。
 *
 * 三重保险（第一版只查了①，导致在热门股卡片标题栏横滑会误切 tab）：
 *   ① 显式标记 [data-noswipe]
 *   ② 祖先链条里有「横向可滚动容器」
 *   ③ 祖先链条里有「包含横向滚动器的卡片」—— 整张卡都算该区域
 */
function insideHScroll(el) {
  if (!el) return false

  // ① 显式标记（热门股整张卡片会打上）
  try {
    if (el.closest && el.closest('[data-noswipe]')) return true
  } catch {}

  let n = el
  let depth = 0
  while (n && n !== document.body && depth < 10) {
    try {
      const st = window.getComputedStyle(n)
      // ② 自己就是横向滚动容器
      if (st.overflowX === 'auto' || st.overflowX === 'scroll') {
        if (n.scrollWidth > n.clientWidth + 4) return true
      }
      // ③ 自己是卡片且内部有横向滚动器 → 整张卡都让给子容器
      if (n.classList && n.classList.contains('card')) {
        const inner = n.querySelector('*')
        if (inner) {
          const kids = n.querySelectorAll('*')
          for (let i = 0; i < kids.length && i < 60; i++) {
            const k = kids[i]
            try {
              const ks = window.getComputedStyle(k)
              if ((ks.overflowX === 'auto' || ks.overflowX === 'scroll') &&
                  k.scrollWidth > k.clientWidth + 4) return true
            } catch {}
          }
        }
      }
    } catch {}
    n = n.parentElement
    depth++
  }
  return false
}

function onStart(e) {
  if (e.touches.length > 1) return
  const t = e.touches[0]
  // ⭐ 手指落在横向滚动容器上时，不接管手势
  if (insideHScroll(e.target)) {
    dragging.value = false
    return
  }
  startX = t.clientX
  startY = t.clientY
  dragging.value = true
  locked = false
  dragX.value = 0
}

function onMove(e) {
  if (!dragging.value) return
  const t = e.touches[0]
  const dx = t.clientX - startX
  const dy = t.clientY - startY
  if (!locked) {
    if (Math.abs(dx) < 8 && Math.abs(dy) < 8) return
    // 纵向滑动优先 → 放弃横向（让页面正常滚动）
    if (Math.abs(dy) > Math.abs(dx)) {
      dragging.value = false
      return
    }
    locked = true
  }
  // 边界阻尼
  const atStart = cur.value === 0 && dx > 0
  const atEnd = cur.value === props.tabs.length - 1 && dx < 0
  dragX.value = atStart || atEnd ? dx * 0.28 : dx
}

function onEnd() {
  if (!dragging.value) return
  dragging.value = false
  const w = wrap.value ? wrap.value.clientWidth : 360
  const th = w * 0.22
  if (dragX.value < -th) go(cur.value + 1)
  else if (dragX.value > th) go(cur.value - 1)
  dragX.value = 0
}

const trackStyle = computed(() => ({
  transform: `translateX(calc(${-cur.value * 100}% + ${dragX.value}px))`,
  transition: dragging.value ? 'none' : 'transform .26s cubic-bezier(.25,.8,.25,1)',
}))

onMounted(() => initIdx())
</script>

<template>
  <div class="st">
    <!-- 顶部 segment -->
    <div class="seg">
      <button
        v-for="(t, i) in tabs" :key="t.key"
        :class="{ on: cur === i }"
        @click="go(i)"
      >
        {{ t.label }}
        <span v-if="t.badge" class="bd">{{ t.badge }}</span>
      </button>
      <span class="ink" :style="{ transform: `translateX(${cur * 100}%)` }" />
    </div>

    <!-- 滑动区 -->
    <div
      ref="wrap"
      class="vp"
      @touchstart.passive="onStart"
      @touchmove="onMove"
      @touchend="onEnd"
      @touchcancel="onEnd"
    >
      <div class="track" :style="trackStyle">
        <div v-for="(t, i) in tabs" :key="t.key" class="pane">
          <slot :name="t.key" v-if="cur === i" />
        </div>
      </div>
    </div>

    <!-- 位置指示 -->
    <div class="dots">
      <i v-for="(t, i) in tabs" :key="t.key" :class="{ on: cur === i }" @click="go(i)" />
    </div>
  </div>
</template>

<style scoped>
.st { position: relative; }

.seg {
  position: sticky; top: var(--topbar-h, 52px); z-index: 15;
  display: flex; gap: 4px; align-items: center;
  background: var(--surface); border: 1px solid var(--line);
  border-radius: 11px; padding: 4px; margin-bottom: 12px;
}
.seg button {
  flex: 1; position: relative; z-index: 1;
  min-height: 44px; padding: 10px 6px; border: none; border-radius: 8px;
  background: none; color: var(--txt2);
  font-size: 13px; font-weight: 600; cursor: pointer; font-family: inherit;
  display: flex; align-items: center; justify-content: center; gap: 5px;
  transition: color .18s;
}
.seg button.on { color: var(--txt); }
.seg .bd {
  font-size: 10px; padding: 0 5px; border-radius: 8px;
  background: var(--line2); color: var(--txt2); font-weight: 700;
}
.seg button.on .bd { background: rgba(74, 158, 255, .2); color: var(--info); }
.seg .ink {
  position: absolute; top: 4px; left: 4px; z-index: 0;
  width: calc((100% - 8px) / 3);
  height: calc(100% - 8px);
  background: var(--surface2); border-radius: 8px;
  transition: transform .26s cubic-bezier(.25, .8, .25, 1);
}

.vp { overflow: hidden; }
.track { display: flex; align-items: flex-start; }
.pane { flex: 0 0 100%; min-width: 0; }

.dots {
  display: flex; justify-content: center; gap: 6px;
  padding: 10px 0 2px;
}
.dots i {
  width: 6px; height: 6px; border-radius: 50%;
  background: var(--line2); cursor: pointer;
  transition: all .2s;
}
.dots i.on { width: 16px; border-radius: 3px; background: var(--info); }
</style>
