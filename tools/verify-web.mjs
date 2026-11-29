/**
 * 新前端验收 v2 —— 检查项与实际 DOM 对齐
 */
import { launch, newPage } from './cdp.mjs'

const BASE = 'https://mmsnpj.online'

const { proc } = await launch()
const page = await newPage()
let fail = 0
const report = []

function log(s) { console.log(s) }
function chk(name, cond, extra = '') {
  log(`  ${cond ? '✓' : '✗'} ${name}${extra ? '  ' + extra : ''}`)
  if (!cond) fail++
  report.push({ name, ok: cond })
}

try {
  /* ══ 1) 计划页 ══ */
  log('\n【计划页】')
  page.consoleErrors.length = 0
  page.exceptions.length = 0
  await page.goto(BASE + '/#/plan', 6000)
  const planTxt = await page.text()
  chk('渲染出情绪阶段', /发酵期|启动期|退潮|分歧|冰点|高潮|过渡/.test(planTxt))
  chk('情绪指标卡', planTxt.includes('情绪指标'))
  chk('主线板块卡', planTxt.includes('主线板块'))
  chk('可执行标的卡', planTxt.includes('可执行标的'))
  chk('龙头强度卡', planTxt.includes('龙头强度'))
  chk('梯队渲染（x板 + 数字）', /6板[\s\S]{0,20}1/.test(planTxt), `文本 ${planTxt.length} 字`)
  chk('无 JS 异常', page.exceptions.length === 0, page.exceptions[0]?.slice(0, 120) || '')
  chk('无控制台错误', page.consoleErrors.length === 0, page.consoleErrors[0]?.slice(0, 120) || '')
  await page.evalJs('window.scrollTo(0,0)')
  await new Promise((r) => setTimeout(r, 250))
  await page.shot('v2-plan.png')

  /* ══ 2) 持仓页 ══ */
  log('\n【持仓页】')
  page.consoleErrors.length = 0
  page.exceptions.length = 0
  await page.goto(BASE + '/#/holdings', 4000)
  const holdTxt = await page.text()
  chk('页面渲染', holdTxt.includes('持仓'))
  chk(
    '空态或数据二选一',
    holdTxt.includes('还没有持仓记录') || /\d+\s*笔/.test(holdTxt),
    holdTxt.includes('还没有持仓记录') ? '(空态)' : '(有数据)'
  )
  chk('无 JS 异常', page.exceptions.length === 0)
  await page.shot('v2-holdings.png')

  /* ══ 3) 个股页 ══ */
  log('\n【个股页】')
  page.consoleErrors.length = 0
  page.exceptions.length = 0
  await page.goto(BASE + '/#/stock', 4000)
  const ph = await page.evalJs(
    `document.querySelector('.search input')?.getAttribute('placeholder') || ''`
  )
  chk('搜索框存在', !!ph, ph)
  chk('诊断按钮存在', await page.evalJs(`!!document.querySelector('.search button')`))
  chk('无 JS 异常', page.exceptions.length === 0)
  await page.shot('v2-stock.png')

  /* ══ 4) 市场页 ══ */
  log('\n【市场页】')
  page.consoleErrors.length = 0
  page.exceptions.length = 0
  await page.goto(BASE + '/#/market', 6000)
  const mktTxt = await page.text()
  chk('涨停池 tab', mktTxt.includes('涨停池'))
  chk('炸板池 tab', mktTxt.includes('炸板池'))
  chk('龙虎榜 tab', mktTxt.includes('龙虎榜'))
  const hasStocks = /[036]\d{5}/.test(mktTxt)
  chk('渲染出股票代码', hasStocks, `文本 ${mktTxt.length} 字`)
  chk('无 JS 异常', page.exceptions.length === 0)
  await page.shot('v2-market.png')

  /* ══ 5) 搜索交互 ══ */
  log('\n【交互：搜索个股】')
  page.consoleErrors.length = 0
  page.exceptions.length = 0
  await page.goto(BASE + '/#/stock', 3000)
  await page.evalJs(`
    (() => {
      const i = document.querySelector('.search input');
      i.value = '600520';
      i.dispatchEvent(new Event('input', { bubbles: true }));
      return true;
    })()
  `)
  await new Promise((r) => setTimeout(r, 500))
  await page.evalJs(`document.querySelector('.search button').click(); true`)
  await new Promise((r) => setTimeout(r, 3500))
  const stTxt = await page.text()
  chk('查到股票名称', stTxt.includes('三佳科技'))
  chk('显示角色定位', /板块龙头|首板跟风|杂毛|炸板|未涨停/.test(stTxt))
  chk('显示梯队地位', stTxt.includes('梯队地位'))
  chk('显示板块地位', stTxt.includes('板块地位'))
  chk('显示买点或否决', /买点条件|否决原因/.test(stTxt))
  chk('无 JS 异常', page.exceptions.length === 0, page.exceptions[0]?.slice(0, 150) || '')
  await page.shot('v2-search.png')

  /* ══ 6) 点龙头行进诊断 ══ */
  log('\n【交互：点龙头行】')
  await page.goto(BASE + '/#/plan', 6000)
  const clicked = await page.evalJs(`
    (() => {
      const rows = document.querySelectorAll('.row.tappable');
      if (!rows.length) return false;
      rows[0].click();
      return true;
    })()
  `)
  await new Promise((r) => setTimeout(r, 3200))
  const sheetTxt = await page.text()
  const sheetOpen = await page.evalJs(`!!document.querySelector('.sheet')`)
  chk('点击龙头行可打开抽屉', clicked && sheetOpen)
  chk('抽屉有内容', /季度?[\s\S]{0,10}|梯队地位/.test(sheetTxt))
  await page.shot('v2-sheet.png')

  /* ══ 7) 布局 ══ */
  log('\n【布局】')
  const pos = await page.evalJs(`
    (() => {
      const b = document.querySelector('.tabbar');
      if (!b) return { found: false };
      const r = b.getBoundingClientRect();
      return { found: true, fixed: getComputedStyle(b).position,
               gap: Math.round(window.innerHeight - r.bottom), h: Math.round(r.height) };
    })()
  `)
  chk('底部 tab 固定', pos.found && pos.fixed === 'fixed', JSON.stringify(pos))
  chk('tab 贴底', typeof pos.gap === 'number' && Math.abs(pos.gap) <= 2, 'gap=' + pos.gap)
} finally {
  page.close()
  proc.kill()
}

console.log('\n' + '='.repeat(64))
const passed = report.filter((r) => r.ok).length
console.log(`结果：${passed}/${report.length} 通过` + (fail ? `，${fail} 项失败` : '，全部通过 ✓'))
process.exit(fail ? 1 : 0)
