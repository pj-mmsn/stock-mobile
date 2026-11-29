<script setup>
/**
 * 龙虎榜资金动向 —— 当日机构/游资净买排行
 *
 * 回答：今天大资金在买什么？
 * 机构净买多 = 有基本面锚的资金在进场
 * 游资净买多 = 短线资金在接力
 */
import { ref } from 'vue'

defineProps({
  flow: { type: Object, default: null },
  bare: { type: Boolean, default: false },   // 被折叠卡包裹时不画外壳
})

const emit = defineEmits(['open'])
const tab = ref('inst')

const wan = (v) => {
  const n = Number(v || 0) / 1e4
  return (n > 0 ? '+' : '') + Math.round(n) + '万'
}
</script>

<template>
  <div :class="bare ? 'bare-wrap' : 'card'">
    <div v-if="!bare" class="card-hd">
      💰 龙虎榜资金
      <span class="spacer" />
      <span class="tag">{{ flow?.total || 0 }} 只上榜</span>
    </div>

    <div class="card-bd">
      <div v-if="!flow?.available" class="empty" style="padding:16px 0">
        <div class="t">今日无龙虎榜数据</div>
        <div class="s">每日 20:00 更新</div>
      </div>

      <template v-else>
        <div class="seg">
          <button :class="{ on: tab === 'inst' }" @click="tab = 'inst'">机构净买</button>
          <button :class="{ on: tab === 'hot' }" @click="tab = 'hot'">游资净买</button>
        </div>

        <div
          v-for="r in (tab === 'inst' ? flow.by_inst : flow.by_hot).slice(0, 6)"
          :key="r.code"
          class="frow"
          @click="emit('open', r.code)"
        >
          <div class="mid">
            <div class="l1">{{ r.name }}<span class="cd num">{{ r.code }}</span></div>
            <div class="l2">
              <span v-if="tab === 'inst'">
                机构 <b class="up">{{ wan(r.inst_net) }}</b>
              </span>
              <span v-else>
                游资 <b class="up">{{ wan(r.hot_net) }}</b>
              </span>
              <span v-if="tab === 'inst' && r.hot_net">游资 <b>{{ wan(r.hot_net) }}</b></span>
              <span v-if="tab === 'hot' && r.inst_net">机构 <b>{{ wan(r.inst_net) }}</b></span>
            </div>
          </div>
          <span class="go">›</span>
        </div>

        <div class="hint">
          机构买 = 有基本面锚的资金进场；游资买 = 短线接力资金。<br>
          两者同时买最强，只有散户买最危险。
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.seg { display: flex; gap: 6px; background: var(--surface2); border-radius: 9px; padding: 3px; margin-bottom: 10px; }
.seg button {
  flex: 1; padding: 7px; border: none; border-radius: 7px; background: none;
  color: var(--txt2); font-size: 12px; font-weight: 600; cursor: pointer; font-family: inherit;
}
.seg button.on { background: var(--surface); color: var(--txt); }
.frow { display: flex; align-items: center; gap: 8px; padding: 9px 0; border-bottom: 1px solid rgba(35,45,58,.5); cursor: pointer; }
.frow:last-of-type { border-bottom: none; }
.frow:active { opacity: .75; }
.mid { flex: 1; min-width: 0; }
.l1 { font-size: 13.5px; font-weight: 600; }
.l1 .cd { font-size: 10.5px; color: var(--txt3); font-weight: 400; margin-left: 6px; }
.l2 { font-size: 11.5px; color: var(--txt3); margin-top: 3px; display: flex; gap: 10px; flex-wrap: wrap; }
.l2 b { color: var(--txt); font-weight: 600; }
.l2 b.up { color: var(--up); }
.go { color: var(--txt3); font-size: 16px; }
.hint { margin-top: 11px; padding-top: 9px; border-top: 1px dashed var(--line2); font-size: 10.5px; color: var(--txt3); line-height: 1.7; }
.bare-wrap { padding: 0; }
</style>
