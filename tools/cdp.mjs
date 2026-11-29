/**
 * 极简无头浏览器驱动（CDP over WebSocket）
 *
 * 为什么不用 puppeteer/playwright：
 *   本机没装，装要联网。而 Node 24 自带 WebSocket 全局对象，
 *   Chrome 自带 DevTools Protocol —— 两者直连即可，零依赖。
 *
 * 能力：
 *   - 打开页面，等 load + 网络空闲
 *   - 抓 document.body.innerText（渲染后的真实文本）
 *   - 抓 console 错误 / 未捕获异常 / 失败的请求
 *   - 截图 PNG
 *   - 在页面里执行任意 JS 并取回结果
 *
 * 用法（命令行）：
 *   node cdp.mjs <url> [--wait 3000] [--shot out.png] [--eval "表达式"]
 */
import { spawn } from 'node:child_process'
import { mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'

const CHROME = 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe'
const PORT = 9333

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

export async function launch() {
  const profile = mkdtempSync(join(tmpdir(), 'cdp-'))
  const args = [
    '--headless=new',
    `--remote-debugging-port=${PORT}`,
    `--user-data-dir=${profile}`,
    '--no-first-run',
    '--no-default-browser-check',
    '--disable-gpu',
    '--disable-dev-shm-usage',
    '--hide-scrollbars',
    '--window-size=430,932',
    '--force-device-scale-factor=1',
    '--user-agent=Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1',
    'about:blank',
  ]
  const proc = spawn(CHROME, args, { stdio: 'ignore', detached: false })

  // 等调试端口就绪
  for (let i = 0; i < 60; i++) {
    try {
      const r = await fetch(`http://127.0.0.1:${PORT}/json/version`)
      if (r.ok) break
    } catch {}
    await sleep(150)
  }
  return { proc, profile }
}

/** 新建标签页并返回 CDP 会话 */
export async function newPage() {
  // 新版 Chrome 需要 PUT
  let r = await fetch(`http://127.0.0.1:${PORT}/json/new?about:blank`, { method: 'PUT' })
  if (!r.ok) r = await fetch(`http://127.0.0.1:${PORT}/json/new?about:blank`)
  const target = await r.json()

  const ws = new WebSocket(target.webSocketDebuggerUrl)
  await new Promise((res, rej) => {
    ws.onopen = res
    ws.onerror = (e) => rej(new Error('ws error'))
  })

  let seq = 0
  const pending = new Map()
  const events = []
  const consoleErrors = []
  const exceptions = []
  const failedRequests = []

  ws.onmessage = (ev) => {
    let msg
    try {
      msg = JSON.parse(ev.data)
    } catch {
      return
    }
    if (msg.id != null) {
      const cb = pending.get(msg.id)
      if (cb) {
        pending.delete(msg.id)
        cb(msg)
      }
      return
    }
    events.push(msg)
    const m = msg.method
    if (m === 'Runtime.consoleAPICalled' && ['error', 'warning'].includes(msg.params?.type)) {
      consoleErrors.push(
        (msg.params.args || [])
          .map((a) => a.value ?? a.description ?? a.className ?? '')
          .join(' ')
          .slice(0, 400)
      )
    } else if (m === 'Runtime.exceptionThrown') {
      const d = msg.params?.exceptionDetails || {}
      exceptions.push(
        (d.exception?.description || d.text || 'exception').slice(0, 500)
      )
    } else if (m === 'Network.loadingFailed') {
      const u = msg.params?.requestId || ''
      failedRequests.push(
        `${msg.params?.type || '?'} ${msg.params?.errorText || ''} ${u}`.slice(0, 200)
      )
    }
  }

  function send(method, params = {}) {
    const id = ++seq
    return new Promise((res, rej) => {
      pending.set(id, (msg) => {
        if (msg.error) rej(new Error(method + ': ' + (msg.error.message || '')))
        else res(msg.result)
      })
      ws.send(JSON.stringify({ id, method, params }))
      setTimeout(() => {
        if (pending.has(id)) {
          pending.delete(id)
          rej(new Error(method + ' timeout'))
        }
      }, 45000)
    })
  }

  await send('Page.enable')
  await send('Runtime.enable')
  await send('Network.enable')

  return {
    ws,
    send,
    consoleErrors,
    exceptions,
    failedRequests,
    async goto(url, waitMs = 3500) {
      const loaded = new Promise((res) => {
        const t = setInterval(() => {
          if (events.some((e) => e.method === 'Page.loadEventFired')) {
            clearInterval(t)
            res()
          }
        }, 100)
        setTimeout(() => {
          clearInterval(t)
          res()
        }, 25000)
      })
      await send('Page.navigate', { url })
      await loaded
      await sleep(waitMs)   // 等 XHR / 渲染
    },
    async text() {
      const r = await send('Runtime.evaluate', {
        expression: 'document.body ? document.body.innerText : ""',
        returnByValue: true,
      })
      return r.result?.value || ''
    },
    async evalJs(expr) {
      const r = await send('Runtime.evaluate', {
        expression: expr,
        returnByValue: true,
        awaitPromise: true,
      })
      if (r.exceptionDetails) throw new Error(r.exceptionDetails.text || 'eval error')
      return r.result?.value
    },
    async shot(path, full = false) {
      const r = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: !!full })
      writeFileSync(path, Buffer.from(r.data, 'base64'))
      return path
    },
    close() {
      try { ws.close() } catch {}
    },
  }
}

/* ─────────── CLI ─────────── */
const _isCli = process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href

if (_isCli) {
  const url = process.argv[2]
  const get = (k, d) => {
    const i = process.argv.indexOf(k)
    return i > 0 ? process.argv[i + 1] : d
  }
  const wait = parseInt(get('--wait', '3500'), 10)
  const shotPath = get('--shot', '')
  const evalExpr = get('--eval', '')

  if (!url) {
    console.error('用法: node cdp.mjs <url> [--wait ms] [--shot out.png] [--eval "js"]')
    process.exit(1)
  }

  const { proc } = await launch()
  const page = await newPage()
  try {
    await page.goto(url, wait)
    console.log('=== TITLE ===')
    console.log(await page.evalJs('document.title'))
    console.log('=== URL ===')
    console.log(await page.evalJs('location.href'))
    console.log('=== TEXT ===')
    console.log(await page.text())
    if (evalExpr) {
      console.log('=== EVAL ===')
      try {
        console.log(JSON.stringify(await page.evalJs(evalExpr), null, 1))
      } catch (e) {
        console.log('EVAL ERROR: ' + e.message)
      }
    }
    console.log('=== CONSOLE ERRORS (' + page.consoleErrors.length + ') ===')
    page.consoleErrors.forEach((e) => console.log('  ' + e))
    console.log('=== EXCEPTIONS (' + page.exceptions.length + ') ===')
    page.exceptions.forEach((e) => console.log('  ' + e))
    console.log('=== FAILED REQUESTS (' + page.failedRequests.length + ') ===')
    page.failedRequests.slice(0, 15).forEach((e) => console.log('  ' + e))
    if (shotPath) {
      await page.shot(shotPath)
      console.log('=== SCREENSHOT ===')
      console.log(shotPath)
    }
  } finally {
    page.close()
    proc.kill()
  }
}
