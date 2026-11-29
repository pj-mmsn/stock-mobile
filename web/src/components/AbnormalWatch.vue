<script setup>
/**
 * 异动监控 —— A股监管规则可视化
 *
 * 两条监管线：
 *   ① 普通异常波动：3日偏离值累计达阈值（主板20% / 双创30%）→ 发公告
 *   ② 严重异常波动：10个交易日内同向异动次数达门槛（主板4次 / 双创3次）
 *                    或 10日累计±100% / 30日累计±200% → 停牌核查
 *
 * 「卡异动」= 主力故意把股价压在阈值下方，避免触发。
 * 这类票次日高开走强概率大，但一旦触发就会回调/停牌。
 */
import { fmtPct, fmtNum } from '../api'

defineProps({
  mx: { type: Object, default: null },
  bare: { type: Boolean, default: false },   // 被折叠卡包裹时不画外壳
})

const emit = defineEmits(['open'])
</script>

<template>
  <div :class="bare ? 'bare-wrap' : 'card abn-card'">
    <div v-if="!bare" class="card-hd">
      ⚡ 异动监控
      <span class="spacer" />
      <span class="tag danger">{{ mx?.counts?.super || 0 }} 只停牌风险</span>
    </div>

    <div class="card-bd">
      <!-- 严重异常波动 -->
      <div v-if="(mx?.super || []).length" class="sec">
        <div class="sec-hd danger">
          <span>🚨 已触发严重异常波动</span>
          <span class="cnt">{{ mx.super.length }} 只</span>
        </div>
        <div class="tip">10日内同向异动次数达门槛，随时可能被要求停牌核查 —— 不碰</div>
        <div v-for="r in mx.super" :key="r.code" class="arow" @click="emit('open', r.code)">
          <div class="mid">
            <div class="l1">
              <span class="nm">{{ r.name }}</span>
              <span class="cd num">{{ r.code }}</span>
            </div>
            <div class="l2">
              <span class="ev danger">异动 {{ r.event_count }}/{{ r.event_limit }} 次</span>
              <span>20日 <b :class="(r.chg20 || 0) >= 0 ? 'up' : 'dn'">{{ fmtPct(r.chg20) }}</b></span>
              <span>成交 <b>{{ fmtNum(r.amt, 0) }}</b>亿</span>
            </div>
          </div>
          <span class="go">›</span>
        </div>
      </div>

      <!-- 卡异动 / 临近 -->
      <div v-if="(mx?.near || []).length" class="sec">
        <div class="sec-hd warn">
          <span>🎯 正在卡异动</span>
          <span class="cnt">{{ mx.near.length }} 只</span>
        </div>
        <div class="tip">距3日异动阈值很近，主力在压制股价。次日高开走强可跟，触发异动则减</div>
        <div v-for="r in mx.near" :key="r.code" class="arow" @click="emit('open', r.code)">
          <div class="mid">
            <div class="l1">
              <span class="nm">{{ r.name }}</span>
              <span class="cd num">{{ r.code }}</span>
            </div>
            <div class="l2">
              <span class="ev warn">距线 <b>{{ fmtNum(r.headroom_3d, 2) }}</b> 点</span>
              <span v-if="r.event_count">异动 {{ r.event_count }} 次</span>
              <span>20日 <b :class="(r.chg20 || 0) >= 0 ? 'up' : 'dn'">{{ fmtPct(r.chg20) }}</b></span>
              <span>成交 <b>{{ fmtNum(r.amt, 0) }}</b>亿</span>
            </div>
          </div>
          <span class="go">›</span>
        </div>
      </div>

      <div v-if="!(mx?.super || []).length && !(mx?.near || []).length" class="empty" style="padding:16px 0">
        <div class="t">今日无异动监控标的</div>
        <div class="s">没有票临近或触发异动阈值</div>
      </div>

      <div class="rule">
        规则：主板 3日±20% / 10日内4次异动 · 双创 3日±30% / 10日内3次异动<br>
        10日累计±100% 或 30日±200% → 严重异常波动（停牌核查）
      </div>
    </div>
  </div>
</template>

<style scoped>
.abn-card { border-color: rgba(224, 163, 58, .28); }
.sec { margin-bottom: 14px; }
.sec:last-of-type { margin-bottom: 0; }
.sec-hd {
  display: flex; align-items: center; justify-content: space-between;
  font-size: 13px; font-weight: 650; margin-bottom: 4px;
}
.sec-hd.danger { color: var(--up); }
.sec-hd.warn { color: var(--warn); }
.sec-hd .cnt { font-size: 10.5px; font-weight: 600; opacity: .8; }
.tip { font-size: 10.5px; color: var(--txt3); line-height: 1.6; margin-bottom: 7px; }
.arow {
  display: flex; align-items: center; gap: 8px;
  padding: 8px 0; border-bottom: 1px solid rgba(35, 45, 58, .5);
  cursor: pointer;
}
.arow:last-of-type { border-bottom: none; }
.arow:active { opacity: .75; }
.mid { flex: 1; min-width: 0; }
.l1 { display: flex; align-items: baseline; gap: 6px; }
.l1 .nm { font-size: 13.5px; font-weight: 600; }
.l1 .cd { font-size: 10.5px; color: var(--txt3); }
.l2 {
  display: flex; gap: 9px; flex-wrap: wrap;
  font-size: 11px; color: var(--txt3); margin-top: 3px;
}
.l2 b { color: var(--txt); font-weight: 600; }
.l2 b.up { color: var(--up); }
.l2 b.dn { color: var(--down); }
.l2 .ev { font-weight: 700; padding: 0 5px; border-radius: 4px; }
.l2 .ev.danger { background: rgba(240, 82, 74, .18); color: var(--up); }
.l2 .ev.warn { background: rgba(224, 163, 58, .18); color: var(--warn); }
.go { color: var(--txt3); font-size: 16px; flex-shrink: 0; }
.rule {
  margin-top: 12px; padding-top: 10px; border-top: 1px dashed var(--line2);
  font-size: 10px; color: var(--txt3); line-height: 1.7;
}
.bare-wrap { padding: 0; }
</style>
