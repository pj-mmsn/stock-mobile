/**
 * 极简 hash 路由（不装 vue-router，30 行够用）
 *
 * 为什么不用 vue-router：
 *   4 个页面、无嵌套、无守卫。为这点需求装 30KB 的库不值当。
 *   路由用 hash（#/plan），nginx 不用配 try_files，任何静态服务都能跑。
 */
import { ref, computed } from 'vue'

export const TABS = [
  { key: 'plan',     icon: '🎯', label: '计划' },
  { key: 'holdings', icon: '📋', label: '持仓' },
  { key: 'stock',    icon: '🔍', label: '个股' },
  { key: 'market',   icon: '📊', label: '市场' },
]

const valid = new Set(TABS.map(t => t.key))

function parse() {
  const h = (location.hash || '').replace(/^#\/?/, '').split('?')[0]
  return valid.has(h) ? h : 'plan'
}

export const route = ref(parse())

window.addEventListener('hashchange', () => {
  route.value = parse()
  window.scrollTo({ top: 0, behavior: 'instant' })
})

export function go(key) {
  if (!valid.has(key)) key = 'plan'
  if (route.value === key) return
  location.hash = '#/' + key
  route.value = key
}

export const currentTab = computed(() => TABS.find(t => t.key === route.value) || TABS[0])
