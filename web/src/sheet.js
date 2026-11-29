/**
 * 全局「个股诊断」抽屉状态
 *
 * 任意页面点某只股票都能打开同一个抽屉 —— 用模块级 ref，不引入状态库。
 */
import { ref } from 'vue'

export const sheetOpen = ref(false)
export const sheetCode = ref('')

export function openStock(code) {
  if (!code) return
  sheetCode.value = String(code)
  sheetOpen.value = true
  document.body.style.overflow = 'hidden'
}

export function closeStock() {
  sheetOpen.value = false
  document.body.style.overflow = ''
}
