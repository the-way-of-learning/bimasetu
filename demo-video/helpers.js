// Page helpers injected before every `eval` (see cdp.mjs).
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const $all = (sel) => [...document.querySelectorAll(sel)]
const visible = (el) => !!(el && el.offsetParent !== null)
function setValue(el, value) {
  const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype
    : el.tagName === 'SELECT' ? HTMLSelectElement.prototype : HTMLInputElement.prototype
  Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, value)
  el.dispatchEvent(new Event('input', { bubbles: true }))
  el.dispatchEvent(new Event('change', { bubbles: true }))
}
function byPlaceholder(p) {
  return $all('input,textarea').find((e) => (e.placeholder || '').includes(p))
}
function fill(p, v) {
  const el = byPlaceholder(p)
  if (!el) throw new Error('no input ' + p)
  setValue(el, v)
}
function findText(text, sel = 'button,a,label,[role=button],input[type=checkbox]') {
  const els = $all(sel).filter(visible)
  return els.find((e) => (e.innerText || e.getAttribute('aria-label') || e.title || '').trim() === text)
    || els.find((e) => (e.innerText || e.getAttribute('aria-label') || e.title || '').includes(text))
}
function click(text, sel) {
  const el = findText(text, sel)
  if (!el) throw new Error('no element ' + text)
  el.scrollIntoView({ block: 'center' })
  el.click()
  return (el.innerText || el.getAttribute('aria-label') || '').slice(0, 60)
}
function scrollToText(text, block = 'start', offset = 0) {
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)
  let n
  while ((n = w.nextNode())) {
    if (n.textContent.includes(text) && visible(n.parentElement)) {
      n.parentElement.scrollIntoView({ block })
      if (offset) window.scrollBy(0, offset)
      return true
    }
  }
  return false
}
function buttons() {
  return $all('button').filter(visible).map((b) => (b.innerText || b.getAttribute('aria-label') || '').trim().slice(0, 40))
}
