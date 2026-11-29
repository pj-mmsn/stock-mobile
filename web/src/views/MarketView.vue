<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { getZtPool, getZbPool, getLhb, fmtPct, fmtAmt, fmtNum } from '../api'
import { openStock } from '../sheet'

const tab = ref('zt')
const sortBy = ref('lian')   // lian=连板 | time=封板时间 | seal=封单 | amt=成交额
const PAGE = 30
const ztLimit = ref(PAGE)
const zbLimit = ref(PAGE)
const lhbLimit = ref(PAGE)
watch(sortBy, () => { ztLimit.value = PAGE })
const SORTS = [
  { k: 'lian', label: '连板' },
  { k: 'time', label: '封板时间' },
  { k: 'seal', label: '封单' },
  { k: 'chg', label: '涨幅' },
]
const loading = ref(true)
const err = ref('')
const zt = ref([])
const zb = ref([])
const lhb = ref([])
const ztDate = ref('')

async function load() {
  loading.value = true
  err.value = ''
  try {
    const [a, b, c] = await Promise.allSettled([getZtPool(), getZbPool(), getLhb()])
    if (a.status === 'fulfilled') {
      zt.value = a.value.items || []
      ztDate.value = a.value.date || ''
    }
    if (b.status === 'fulfilled') zb.value = b.value.items || []
    if (c.status === 'fulfilled') lhb.value = c.value.items || []
    if (a.status === 'rejected' && b.status === 'rejected' && c.status === 'rejected') {
      err.value = a.reason?.message || '全部失败'
    }
  } catch (e) {
    err.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)

/* 涨停池按连板降序 */
const ztSorted = computed(() => {
  const arr = [...zt.value]
  const k = sortBy.value
  if (k === 'time') {
    // 封板时间越早越强（firstTime 是 HHMMSS 数值，0/空最弱）
    arr.sort((a, b) => {
      const ta = Number(a.firstTime) || 999999
      const tb = Number(b.firstTime) || 999999
      return ta - tb
    })
  } else if (k === 'seal') {
    arr.sort((a, b) => (b.seal || 0) - (a.seal || 0))
  } else if (k === 'chg') {
    arr.sort((a, b) => (b.change_pct || 0) - (a.change_pct || 0))
  } else {
    arr.sort((a, b) => (b.limitCount || 1) - (a.limitCount || 1) || (b.seal || 0) - (a.seal || 0))
  }
  return arr
})
const zbSorted = computed(() =>
  [...zb.value].sort((a, b) => (b.breakCount || 0) - (a.breakCount || 0))
)
const lhbSorted = computed(() =>
  [...lhb.value].sort((a, b) => (b.netBuy || 0) - (a.netBuy || 0))
)

const TABS = [
  { k: 'zt', label: '涨停池', n: () => zt.value.length },
  { k: 'zb', label: '炸板池', n: () => zb.value.length },
  { k: 'lhb', label: '龙虎榜', n: () => lhb.value.length },
]

function firstTimeText(t) {
  const v = Number(t || 0)
  if (!v) return '—'
  const hh = Math.floor(v / 10000)
  const mm = Math.floor((v % 10000) / 100)
  return String(hh).padStart(2, '0') + ':' + String(mm).padStart(2, '0')
}
</script>

<template>
  <div class="page">
    <div class="seg">
      <button
        v-for="t in TABS"
        :key="t.k"
        :class="{ on: tab === t.k }"
        @click="tab = t.k"
      >
        {{ t.label }}<span v-if="t.n()" class="cnt">{{ t.n() }}</span>
      </button>
    </div>

    <div v-if="loading" class="card"><div class="card-bd"><div class="skeleton" style="height:120px" /></div></div>
    <div v-else-if="err" class="empty"><div class="ico">⚠</div><div class="t">{{ err }}</div>
      <button class="btn" style="margin-top:14px;max-width:180px;margin-left:auto;margin-right:auto" @click="load">重试</button>
    </div>

    <template v-else>
      <!-- 涨停池 -->
      <div v-if="tab === 'zt'" class="card">
        <div class="card-hd">
          涨停池
          <span class="spacer" />
          <span class="tag">{{ ztDate }}</span>
        </div>
        <div class="sortbar">
          <span class="sl">排序</span>
          <button
            v-for="o in SORTS" :key="o.k"
            :class="{ on: sortBy === o.k }"
            @click="sortBy = o.k"
          >{{ o.label }}</button>
        </div>
        <div class="card-bd">
          <div v-if="!ztSorted.length" class="empty"><div class="ico">—</div><div class="t">无数据</div></div>
          <div v-for="x in ztSorted.slice(0, ztLimit)" :key="x.code" class="row tappable" @click="openStock(x.code)">
            <div class="main">
              <div class="t1">
                {{ x.name }}
                <span class="code num">{{ x.code }}</span>
                <span class="badge" :class="(x.limitCount || 1) >= 3 ? 'hot' : 'gray'">{{ x.limitCount || 1 }}板</span>
              </div>
              <div class="t2">
                <span>{{ x.industry }}</span>
                <span>封单 <b>{{ fmtAmt(x.seal) }}</b></span>
                <span>封板 <b>{{ firstTimeText(x.firstTime) }}</b></span>
                <span v-if="x.breakCount">开板 <b>{{ x.breakCount }}</b></span>
              </div>
            </div>
            <div class="side">
              <div class="big num" style="color:var(--up)">{{ fmtPct(x.change_pct, 2) }}</div>
            </div>
          </div>
          <button
            v-if="ztSorted.length > ztLimit"
            class="loadmore"
            @click="ztLimit += PAGE * 2"
          >
            加载更多（{{ ztSorted.length - ztLimit }} 只未显示）
          </button>
          <div v-else-if="ztSorted.length > PAGE" class="loadend">已显示全部 {{ ztSorted.length }} 只</div>
        </div>
      </div>

      <!-- 炸板池 -->
      <div v-if="tab === 'zb'" class="card">
        <div class="card-hd">炸板池<span class="spacer" /><span class="tag">{{ zbSorted.length }} 只</span></div>
        <div class="card-bd">
          <div v-if="!zbSorted.length" class="empty"><div class="ico">—</div><div class="t">无数据</div></div>
          <div v-for="x in zbSorted.slice(0, zbLimit)" :key="x.code" class="row tappable" @click="openStock(x.code)">
            <div class="main">
              <div class="t1">{{ x.name }}<span class="code num">{{ x.code }}</span></div>
              <div class="t2"><span>炸板 <b style="color:var(--warn)">{{ x.breakCount }}</b> 次</span></div>
            </div>
            <div class="side">
              <div class="big num" :style="{ color: (x.change_pct || 0) >= 0 ? 'var(--up)' : 'var(--down)' }">
                {{ fmtPct(x.change_pct, 2) }}
              </div>
            </div>
          </div>
          <button v-if="zbSorted.length > zbLimit" class="loadmore" @click="zbLimit += PAGE * 2">
            加载更多（{{ zbSorted.length - zbLimit }} 只未显示）
          </button>
        </div>
      </div>

      <!-- 龙虎榜 -->
      <div v-if="tab === 'lhb'" class="card">
        <div class="card-hd">龙虎榜<span class="spacer" /><span class="tag">{{ lhbSorted.length }} 只</span></div>
        <div class="card-bd">
          <div v-if="!lhbSorted.length" class="empty"><div class="ico">—</div><div class="t">无数据</div></div>
          <div v-for="x in lhbSorted" :key="x.code" class="row tappable" @click="openStock(x.code)">
            <div class="main">
              <div class="t1">{{ x.name }}<span class="code num">{{ x.code }}</span></div>
              <div class="t2">
                <span>净买 <b :style="{ color: (x.netBuy || 0) >= 0 ? 'var(--up)' : 'var(--down)' }">{{ fmtAmt(x.netBuy) }}</b></span>
                <span v-if="x.jgBuy">机构 <b>{{ fmtAmt(x.jgBuy) }}</b></span>
              </div>
              <div v-if="x.reason" style="font-size:11px;color:var(--txt3);margin-top:3px">{{ x.reason }}</div>
            </div>
            <div class="side">
              <div class="big num" :style="{ color: (x.change_pct || 0) >= 0 ? 'var(--up)' : 'var(--down)' }">
                {{ fmtPct(x.change_pct, 2) }}
              </div>
            </div>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.seg {
  display: flex; gap: 6px; margin-bottom: 12px;
  background: var(--surface); border: 1px solid var(--line);
  border-radius: 11px; padding: 4px;
  /* 滚动时保持可见，否则长列表里无法切换 tab */
  position: sticky; top: var(--topbar-h, 64px); z-index: 15;
}
.seg button {
  flex: 1; min-height: 44px; padding: 10px 6px; border: none; border-radius: 8px;
  background: none; color: var(--txt2); font-size: 13px; font-weight: 600;
  cursor: pointer; font-family: inherit;
  display: flex; align-items: center; justify-content: center; gap: 5px;
}
.seg button.on { background: var(--surface2); color: var(--txt) }
.seg .cnt {
  font-size: 10.5px; padding: 0 5px; border-radius: 8px;
  background: var(--line2); color: var(--txt2); font-weight: 700;
}
.sortbar {
  display: flex; gap: 5px; align-items: center;
  padding: 8px 14px; border-bottom: 1px solid var(--line);
}
.sortbar .sl { font-size: 10.5px; color: var(--txt3); margin-right: 3px; }
.sortbar button {
  font-size: 12px; padding: 8px 12px; border-radius: 8px;
  min-height: 38px;
  background: var(--surface2); border: 1px solid transparent;
  color: var(--txt3); cursor: pointer; font-family: inherit;
  display: inline-flex; align-items: center;
}
.sortbar button:active { opacity: .7; }
.sortbar button.on { background: rgba(74, 158, 255, .15); border-color: rgba(74, 158, 255, .4); color: var(--info); font-weight: 600; }
.loadmore {
  display: block; width: 100%; margin-top: 12px;
  padding: 13px; min-height: 44px;
  background: var(--surface2); border: 1px solid var(--line2);
  border-radius: 10px; color: var(--info);
  font-size: 13px; font-weight: 600; font-family: inherit;
  cursor: pointer;
}
.loadmore:active { opacity: .7; }
.loadend {
  text-align: center; font-size: 11.5px; color: var(--txt3);
  padding: 14px 0 4px;
}
</style>
