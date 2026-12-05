// Tiny Chrome DevTools Protocol driver for capturing demo snapshots.
// Usage: node cdp.mjs <command> [args...]
//   nav <url>                 navigate the page and wait for load
//   eval <js>                 evaluate JS in the page (await allowed), print result
//   shot <file> [w h dsf]     set viewport (default 1600x900 @1.2) and save a PNG
//   size <w> <h> <dsf>        set viewport only
// Chrome must already be running with --remote-debugging-port=9333.
import { existsSync, readFileSync, writeFileSync } from 'node:fs'

const HELPERS_FILE = new URL('./helpers.js', import.meta.url)
const HELPERS = existsSync(HELPERS_FILE) ? `{ ${readFileSync(HELPERS_FILE, 'utf8')}\n` : '{'

const PORT = 9333
const [cmd, ...args] = process.argv.slice(2)

async function pageWs() {
  const list = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json()
  let page = list.find((t) => t.type === 'page')
  if (!page) page = await (await fetch(`http://127.0.0.1:${PORT}/json/new?about:blank`, { method: 'PUT' })).json()
  return page.webSocketDebuggerUrl
}

const ws = new WebSocket(await pageWs())
await new Promise((r) => ws.addEventListener('open', r, { once: true }))
let seq = 0
const pending = new Map()
const listeners = []
ws.addEventListener('message', (e) => {
  const m = JSON.parse(e.data)
  if (m.id && pending.has(m.id)) {
    const { res, rej } = pending.get(m.id)
    pending.delete(m.id)
    m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result)
  } else if (m.method) listeners.forEach((l) => l(m))
})
const send = (method, params = {}) =>
  new Promise((res, rej) => {
    const id = ++seq
    pending.set(id, { res, rej })
    ws.send(JSON.stringify({ id, method, params }))
  })

async function viewport(w = 1600, h = 900, dsf = 1.2) {
  await send('Emulation.setDeviceMetricsOverride', {
    width: +w, height: +h, deviceScaleFactor: +dsf, mobile: +w < 600,
  })
}

try {
  await send('Page.enable')
  await send('Runtime.enable')
  if (cmd === 'nav') {
    const loaded = new Promise((r) => listeners.push((m) => m.method === 'Page.loadEventFired' && r()))
    await send('Page.navigate', { url: args[0] })
    await Promise.race([loaded, new Promise((r) => setTimeout(r, 15000))])
    await new Promise((r) => setTimeout(r, 1500))
    console.log('ok')
  } else if (cmd === 'eval') {
    const r = await send('Runtime.evaluate', {
      expression: `${HELPERS}\n(async () => { ${args.join(' ')} })()\n}`,
      awaitPromise: true, returnByValue: true, userGesture: true,
    })
    if (r.exceptionDetails) console.log('ERROR', JSON.stringify(r.exceptionDetails).slice(0, 800))
    else console.log(typeof r.result.value === 'string' ? r.result.value : JSON.stringify(r.result.value))
  } else if (cmd === 'hold') {
    // hold <css selector> <ms> [snapshot file taken halfway]
    const [sel, ms, file] = args
    const r = await send('Runtime.evaluate', {
      expression: `(() => { const b = document.querySelector(${JSON.stringify(sel)}).getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2] })()`,
      returnByValue: true,
    })
    const [x, y] = r.result.value
    const mouse = (type) => send('Input.dispatchMouseEvent', { type, x, y, button: 'left', buttons: 1, clickCount: 1, pointerType: 'mouse' })
    await mouse('mouseMoved')
    await mouse('mousePressed')
    await new Promise((res) => setTimeout(res, +ms / 2))
    if (file) {
      const { data } = await send('Page.captureScreenshot', { format: 'png' })
      writeFileSync(file, Buffer.from(data, 'base64'))
    }
    await new Promise((res) => setTimeout(res, +ms / 2))
    await mouse('mouseReleased')
    console.log('held', x, y)
  } else if (cmd === 'size') {
    await viewport(...args)
    console.log('ok')
  } else if (cmd === 'shot') {
    const [file, w, h, dsf] = args
    await viewport(w, h, dsf)
    await new Promise((r) => setTimeout(r, 700))
    const { data } = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false })
    writeFileSync(file, Buffer.from(data, 'base64'))
    console.log('saved', file)
  } else {
    console.log('unknown command')
  }
} finally {
  ws.close()
}
