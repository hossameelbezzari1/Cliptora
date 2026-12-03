// Self-contained function for chrome.scripting.executeScript.
export async function executeInPage(command, parameters) {
  const challenge = () => Boolean(document.querySelector('iframe[src*="recaptcha"],iframe[src*="hcaptcha"],iframe[src*="challenges.cloudflare.com"],.g-recaptcha,.h-captcha,.cf-turnstile'))
  const visible = element => {
    if (!element) return false
    const rect = element.getBoundingClientRect(); const style = getComputedStyle(element)
    return rect.width > 0 && rect.height > 0 && style.display !== 'none' && style.visibility !== 'hidden' && Number(style.opacity || 1) > 0
  }
  const resolve = target => {
    if (typeof target === 'string') return document.querySelector(target)
    if (!target || typeof target !== 'object') return null
    const strategy = String(target.strategy || 'css'); const value = String(target.value || '')
    if (strategy === 'css') return document.querySelector(value)
    if (strategy === 'xpath') return document.evaluate(value, document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue
    if (strategy === 'reference') return document.querySelector(`[data-cliptora-agent="${CSS.escape(value)}"]`)
    const candidates = [...document.querySelectorAll('button,a,input,textarea,select,label,[role],[contenteditable="true"]')]
    if (strategy === 'text') return candidates.find(el => String(el.innerText || el.textContent || '').trim() === value) || null
    if (strategy === 'label') return candidates.find(el => String(el.getAttribute('aria-label') || '').trim() === value) || [...document.querySelectorAll('label')].find(el => el.innerText.trim() === value)?.control || null
    if (strategy === 'placeholder') return document.querySelector(`[placeholder="${CSS.escape(value)}"]`)
    if (strategy === 'role') return candidates.find(el => el.getAttribute('role') === String(target.role || value) && (!target.name || String(el.getAttribute('aria-label') || el.innerText || '').trim() === String(target.name))) || null
    return null
  }
  const protectedElement = element => Boolean(element?.matches?.('input[type="password"],input[type="hidden"],[autocomplete="one-time-code"],[autocomplete="current-password"],[autocomplete="new-password"]'))
  const describe = (element, index) => ({
    element_id: String(index + 1), tag: element.tagName.toLowerCase(), role: element.getAttribute('role') || '',
    type: element.getAttribute('type') || '', label: String(element.getAttribute('aria-label') || element.getAttribute('placeholder') || element.innerText || element.textContent || '').trim().slice(0, 180),
    enabled: !element.disabled, visible: visible(element),
  })
  const event = (name, options = {}) => new MouseEvent(name, { bubbles: true, cancelable: true, view: window, ...options })
  const fill = (element, value) => {
    if (protectedElement(element)) throw Object.assign(new Error('Protected authentication element'), { code: 'protected_element' })
    if (element instanceof HTMLInputElement || element instanceof HTMLTextAreaElement) {
      if (element.type === 'file') throw Object.assign(new Error('File inputs require user action'), { code: 'awaiting_user_action' })
      const proto = element instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype
      const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set
      if (!setter) throw new Error('Element is not editable')
      setter.call(element, String(value)); element.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: String(value) })); element.dispatchEvent(new Event('change', { bubbles: true })); return
    }
    if (element?.isContentEditable) { element.textContent = String(value); element.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: String(value) })); return }
    throw new Error('Element is not editable')
  }
  if (['snapshot', 'get_visible_text'].includes(command)) {
    const maxText = Math.max(100, Math.min(Number(parameters.max_text_chars || parameters.max_chars || 6500), 20000))
    const result = { url: location.href.slice(0, 2000), title: document.title.slice(0, 500), text: String(document.body?.innerText || '').slice(0, maxText) }
    if (command === 'snapshot') {
      const max = Math.max(1, Math.min(Number(parameters.max_elements || 120), 200))
      const elements = [...document.querySelectorAll('button,a,input,textarea,select,[role="button"],[contenteditable="true"]')].filter(el => visible(el) && !protectedElement(el)).slice(0, max)
      elements.forEach((el, i) => el.setAttribute('data-cliptora-agent', String(i + 1)))
      result.elements = elements.map(describe)
    }
    return result
  }
  if (command === 'get_page_dimensions') return { viewport_width: innerWidth, viewport_height: innerHeight, document_width: document.documentElement.scrollWidth, document_height: document.documentElement.scrollHeight }
  if (command === 'get_scroll_position') return { x: scrollX, y: scrollY }
  if (command === 'extract_links') return { links: [...document.querySelectorAll('a[href]')].slice(0, Math.min(Number(parameters.limit || 200), 500)).map(a => ({ text: String(a.innerText || a.textContent || '').trim().slice(0, 500), url: a.href.slice(0, 4000) })) }
  if (command === 'extract_images') return { images: [...document.images].slice(0, Math.min(Number(parameters.limit || 200), 500)).map(img => ({ src: img.currentSrc || img.src, alt: String(img.alt || '').slice(0, 500), width: img.naturalWidth, height: img.naturalHeight })) }
  if (['mouse_click', 'mouse_down', 'mouse_up', 'mouse_drag'].includes(command) && challenge()) throw Object.assign(new Error('Human verification required'), { code: 'awaiting_user_action' })
  if (command === 'scroll' && !parameters.target) { window.scrollBy(Number(parameters.delta_x || 0), Number(parameters.delta_y ?? parameters.pixels ?? (parameters.delta_x !== undefined ? 0 : 600))); return { scrolled: true, x: scrollX, y: scrollY } }
  if (command === 'mouse_move' && !parameters.target && Number.isFinite(parameters.x) && Number.isFinite(parameters.y)) {
    const el = document.elementFromPoint(parameters.x, parameters.y); if (el) el.dispatchEvent(event('mousemove', { clientX: parameters.x, clientY: parameters.y })); return { moved: Boolean(el) }
  }
  if (command === 'mouse_click' && !parameters.target && Number.isFinite(parameters.x) && Number.isFinite(parameters.y)) {
    const el = document.elementFromPoint(parameters.x, parameters.y); if (!el) throw new Error('No element at coordinates'); if (protectedElement(el)) throw Object.assign(new Error('Protected authentication element'), { code: 'protected_element' }); el.dispatchEvent(event('mousedown')); el.dispatchEvent(event('mouseup')); el.click(); return { clicked: true }
  }
  if (['mouse_down', 'mouse_up'].includes(command) && !parameters.target && Number.isFinite(parameters.x) && Number.isFinite(parameters.y)) {
    const el = document.elementFromPoint(parameters.x, parameters.y); if (!el) throw new Error('No element at coordinates')
    if (protectedElement(el)) throw Object.assign(new Error('Protected authentication element'), { code: 'protected_element' })
    el.dispatchEvent(event(command === 'mouse_down' ? 'mousedown' : 'mouseup', { clientX: parameters.x, clientY: parameters.y, button: parameters.button === 'right' ? 2 : 0 })); return { synthetic: true }
  }
  const element = ['press', 'key_down', 'key_up', 'keyboard_shortcut'].includes(command) && !parameters.target ? (document.activeElement || document.body) : resolve(parameters.target)
  if (command === 'exists') return { exists: Boolean(element) }
  if (command === 'count_elements') {
    if (typeof parameters.target !== 'string') return { count: element ? 1 : 0 }
    return { count: Math.min(document.querySelectorAll(parameters.target).length, 10000) }
  }
  if (command === 'find_elements') {
    const items = typeof parameters.target === 'string' ? [...document.querySelectorAll(parameters.target)] : (element ? [element] : [])
    return { elements: items.slice(0, Math.max(1, Math.min(Number(parameters.limit || 100), 200))).map(describe) }
  }
  if (!element) throw Object.assign(new Error('Element not found'), { code: 'element_not_found' })
  if (command === 'find_element') return { element: describe(element, 0) }
  if (['click', 'double_click', 'fill', 'type', 'clear', 'select', 'check', 'uncheck', 'press', 'mouse_click', 'mouse_drag'].includes(command) && challenge()) throw Object.assign(new Error('Human verification required'), { code: 'awaiting_user_action' })
  if (protectedElement(element)) throw Object.assign(new Error('Protected authentication element'), { code: 'protected_element' })
  if (command === 'is_visible') return { visible: visible(element) }
  if (command === 'is_enabled') return { enabled: !element.disabled && element.getAttribute('aria-disabled') !== 'true' }
  if (command === 'is_checked') return { checked: Boolean(element.checked || element.getAttribute('aria-checked') === 'true') }
  if (command === 'get_text' || command === 'extract_text') return { text: String(element.innerText || element.textContent || '').slice(0, 20000) }
  if (command === 'get_element_rect') { const rect = element.getBoundingClientRect(); return { x: rect.x, y: rect.y, width: rect.width, height: rect.height, top: rect.top, right: rect.right, bottom: rect.bottom, left: rect.left } }
  if (command === 'get_element_html') return { html: String(element.outerHTML || '').slice(0, Math.min(Number(parameters.max_chars || 50000), 100000)) }
  if (command === 'extract_table') {
    const rows = [...element.querySelectorAll('tr')].slice(0, Math.min(Number(parameters.limit || 500), 1000)).map(row => [...row.querySelectorAll('th,td')].map(cell => String(cell.innerText || cell.textContent || '').trim().slice(0, 5000)))
    return { rows, row_count: rows.length }
  }
  if (command === 'get_attribute') {
    const allowed = new Set(['id','class','role','title','alt','aria-label','aria-checked','aria-selected','placeholder','href','src','value','name','type'])
    const name = String(parameters.attribute || '').toLowerCase(); if (!allowed.has(name)) throw Object.assign(new Error('Attribute is not allowlisted'), { code: 'unsupported_operation' })
    return { value: element.getAttribute(name) }
  }
  if (command === 'scroll_into_view') { element.scrollIntoView({ block: 'center', inline: 'nearest' }); return { scrolled: true } }
  if (command === 'hover' || command === 'mouse_move') { element.dispatchEvent(event('mouseover')); element.dispatchEvent(event('mouseenter')); element.dispatchEvent(event('mousemove')); return { hovered: true } }
  if (command === 'click' || command === 'mouse_click') { element.click(); return { clicked: true } }
  if (command === 'double_click') { element.dispatchEvent(event('dblclick', { detail: 2 })); return { clicked: true, count: 2 } }
  if (command === 'right_click') { element.dispatchEvent(event('contextmenu', { button: 2 })); return { clicked: true, button: 'right', synthetic: true } }
  if (command === 'focus') { element.focus(); return { focused: document.activeElement === element } }
  if (command === 'blur') { element.blur(); return { blurred: document.activeElement !== element } }
  if (command === 'submit') { const form = element instanceof HTMLFormElement ? element : element.form || element.closest('form'); if (!form) throw new Error('Element is not associated with a form'); form.requestSubmit?.(); return { submitted: true } }
  if (command === 'fill') { fill(element, parameters.value); return { filled: true } }
  if (command === 'clear') { fill(element, ''); return { cleared: true } }
  if (command === 'type') {
    const current = element.value ?? element.textContent ?? ''; const value = String(parameters.value ?? '')
    if (parameters.delay_ms) { for (const char of value) { fill(element, String(element.value ?? element.textContent ?? '') + char); await new Promise(r => setTimeout(r, Math.min(Number(parameters.delay_ms), 250))) } }
    else fill(element, String(current) + value)
    return { typed: value.length }
  }
  if (command === 'select') { if (!(element instanceof HTMLSelectElement)) throw new Error('Select element required'); element.value = String(parameters.value); element.dispatchEvent(new Event('change', { bubbles: true })); return { selected: element.value } }
  if (command === 'check' || command === 'uncheck') { if (!(element instanceof HTMLInputElement) || !['checkbox','radio'].includes(element.type)) throw new Error('Checkable input required'); const desired = command === 'check'; if (element.checked !== desired) element.click(); return { checked: element.checked } }
  if (['press', 'key_down', 'key_up', 'keyboard_shortcut'].includes(command)) {
    const allowed = new Set(['Enter','Tab','Escape','ArrowDown','ArrowUp','ArrowLeft','ArrowRight','Backspace','Delete','Space','Home','End','PageUp','PageDown'])
    const modifier = new Set(['Control','Alt','Shift','Meta'])
    const keys = command === 'keyboard_shortcut' ? parameters.keys.map(String) : [String(parameters.key)]
    if (keys.some(key => !allowed.has(key) && !modifier.has(key) && !/^[A-Za-z0-9]$/.test(key))) throw Object.assign(new Error('Keyboard key is not allowlisted'), { code: 'unsupported_operation' })
    element.focus(); const options = { bubbles: true, ctrlKey: keys.includes('Control'), altKey: keys.includes('Alt'), shiftKey: keys.includes('Shift'), metaKey: keys.includes('Meta') }
    for (const key of keys) if (command !== 'key_up') element.dispatchEvent(new KeyboardEvent('keydown', { key, ...options }))
    for (const key of [...keys].reverse()) if (command !== 'key_down') element.dispatchEvent(new KeyboardEvent('keyup', { key, ...options }))
    if (keys.includes('Enter') && element.form) element.form.requestSubmit?.()
    return { keys, synthetic: true }
  }
  if (command === 'scroll') { element.scrollBy(Number(parameters.delta_x || 0), Number(parameters.delta_y ?? parameters.pixels ?? (parameters.delta_x !== undefined ? 0 : 600))); return { scrolled: true } }
  if (command === 'mouse_drag' || command === 'drag_and_drop') {
    const destination = resolve(parameters.destination) || document.elementFromPoint(parameters.end_x, parameters.end_y)
    if (!destination) throw new Error('Drag destination not found')
    if (protectedElement(destination)) throw Object.assign(new Error('Protected authentication element'), { code: 'protected_element' })
    element.dispatchEvent(event('mousedown')); destination.dispatchEvent(event('mousemove')); destination.dispatchEvent(event('mouseup')); return { dragged: true }
  }
  if (command === 'mouse_down' || command === 'mouse_up') { element.dispatchEvent(event(command === 'mouse_down' ? 'mousedown' : 'mouseup', { button: parameters.button === 'right' ? 2 : 0 })); return { synthetic: true } }
  throw Object.assign(new Error(`Unsupported page operation: ${command}`), { code: 'unsupported_operation' })
}
