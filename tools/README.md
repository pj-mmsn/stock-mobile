# tools/ —— 自动化验证工具

## 为什么有这些

之前每次改完前端都得让用户自己打开页面看，效率低且容易漏。
这里用 **Chrome DevTools Protocol (CDP)** 做了一个零依赖的无头浏览器驱动，
让 agent 能自己打开页面、抓文本、抓报错、截图、跑断言。

**不依赖 puppeteer/playwright**：Node 24 自带 `WebSocket`，Chrome 自带 CDP，
两者直连即可。省掉几百 MB 的 node_modules 和下载时间。

## 前提

- 本机已安装 Chrome：`C:\Program Files\Google\Chrome\Application\chrome.exe`
- Node.js ≥ 22（要有全局 `WebSocket`）

## 用法

### 1) 看单个页面

```bash
# 打印渲染后的文本 + 截图
node tools/cdp.mjs "https://mmsnpj.online/#/plan" --wait 6000 --shot plan.png

# 在页面里执行 JS 取回结果
node tools/cdp.mjs "https://mmsnpj.online/#/plan" --eval "document.querySelectorAll('.card').length"
```

输出包含：
- `TITLE` / `URL`
- `TEXT` —— `document.body.innerText`（渲染后的真实文本，不是源码）
- `CONSOLE ERRORS` —— 控制台报错
- `EXCEPTIONS` —— 未捕获异常
- `FAILED REQUESTS` —— 失败的请求
- `SCREENSHOT`（加了 `--shot` 时）

退出码：断言失败为 1，便于脚本串联。

### 2) 跑整套验收

```bash
node tools/verify-web.mjs
```

覆盖：
- 4 个 tab 是否渲染（计划 / 持仓 / 个股 / 市场）
- 每页关键文案是否存在
- 搜索交互（输入代码 → 点诊断 → 出结果）
- 点龙头行能否打开诊断抽屉
- 底部 tab 栏是否固定贴底
- 全程是否有 JS 异常 / 控制台错误 / 失败请求

输出形如 `结果：29/29 通过，全部通过 ✓`。

## 注意

- 截图默认只截**视口**（`captureBeyondViewport: false`），
  因为整页截图会让 `position: fixed` 的元素（底部 tab 栏）错位到页面中间。
- 这个工具跑在本机 Windows 上，访问的是公网 HTTPS 站点，
  **不占服务器资源**，也和生产环境隔离。
- 页面里的 API 调用走同源，所以能真实验证「前端 → nginx → Flask」整条链路。

## 常见坑

| 现象 | 原因 |
|---|---|
| 输出为空、退出码 0 | CLI 入口检测失败（中文路径 URL 编码问题），已用 `pathToFileURL` 修复 |
| 搜索点了没反应 | Vue 异步渲染：`input` 事件后要等一拍按钮才从 `disabled` 变为可用 |
| 截图里 tab 栏跑到中间 | 用了整页截图；改回视口截图 |
