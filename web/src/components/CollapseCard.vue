<script setup>
/**
 * 可折叠卡片
 *
 * 为什么需要：页面加了太多功能后变成 7 屏，手机上翻不动。
 * 解决方式不是删功能，而是**分层**：
 *   首屏只留「今天做什么」，其余默认收起，需要时再点开。
 */
import { ref } from 'vue'

const props = defineProps({
  title: { type: String, required: true },
  icon: { type: String, default: '' },
  tag: { type: String, default: '' },
  spoiler: { type: String, default: '' },     // 收起时显示的摘要
  defaultOpen: { type: Boolean, default: false },
  accent: { type: String, default: '' },      // '' | 'todo' | 'risk' | 'warn'
})

const open = ref(props.defaultOpen)
</script>

<template>
  <div class="cc" :class="[accent, { open }]">
    <div class="cc-hd" @click="open = !open">
      <span class="chev">{{ open ? '▾' : '▸' }}</span>
      <span class="ttl">{{ icon }} {{ title }}</span>
      <span v-if="tag" class="tag">{{ tag }}</span>
      <span class="spacer" />
      <span v-if="!open && spoiler" class="sp">{{ spoiler }}</span>
    </div>
    <div v-show="open" class="cc-bd">
      <slot />
    </div>
  </div>
</template>

<style scoped>
.cc {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r);
  margin-bottom: 10px;
  overflow: hidden;
}
.cc.accent { border-color: rgba(74, 158, 255, .32); }
.cc.risk { border-color: rgba(224, 163, 58, .34); }
.cc.warn { border-color: rgba(240, 82, 74, .3); }

.cc-hd {
  display: flex; align-items: center; gap: 7px;
  padding: 12px 14px;
  font-size: 13px; font-weight: 650;
  cursor: pointer;
  -webkit-tap-highlight-color: transparent;
  user-select: none;
}
.cc-hd:active { background: rgba(255, 255, 255, .03); }
.cc-hd .chev {
  color: var(--txt3); font-size: 10px; width: 10px; flex-shrink: 0;
}
.cc-hd .ttl { flex-shrink: 0; }
.cc-hd .spacer { flex: 1; }
.cc-hd .tag {
  font-size: 10.5px; font-weight: 600; padding: 1px 7px; border-radius: 6px;
  background: var(--surface2); color: var(--txt3); flex-shrink: 0;
}
.cc-hd .sp {
  font-size: 11px; font-weight: 400; color: var(--txt3);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  max-width: 52%;
  text-align: right;
}
.cc-bd {
  padding: 0 14px 14px;
  border-top: 1px solid var(--line);
  padding-top: 12px;
}
</style>
