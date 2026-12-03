export const BROWSER_COMMANDS = new Set([
  'navigate', 'reload', 'back', 'forward', 'get_url', 'get_title',
  'new_tab', 'switch_tab', 'close_tab', 'list_tabs', 'activate_tab',
  'new_window', 'close_window', 'switch_window', 'list_windows',
  'minimize_window', 'maximize_window',
])

export async function executeBrowser(command, parameters, context) {
  const { tabs, allowedHosts, session, sessions } = context
  let tabId = session.activeTabId
  if (command === 'list_tabs') {
    const output = []
    for (const ownedId of [...session.tabIds]) {
      const tab = await chrome.tabs.get(ownedId).catch(() => null)
      if (!tab) continue
      tabs.assertAllowed(tab.url, allowedHosts)
      output.push({ tab_id: tab.id, window_id: tab.windowId, active: tab.id === session.activeTabId, url: tab.url || '', title: tab.title || '', status: tab.status })
    }
    return { tabs: output }
  }
  if (command === 'new_tab' || (command === 'navigate' && !Number.isInteger(tabId))) {
    const result = await tabs.create(parameters.url, parameters.active !== false, allowedHosts, parameters.timeout_ms || context.timeoutMs)
    const tab = await chrome.tabs.get(result.tab_id); await sessions.addTab(session, tab)
    await sessions.emit('tab_created', session, { tab_id: tab.id, window_id: tab.windowId, url: tab.url || '' })
    return result
  }
  if (command === 'switch_tab' || command === 'activate_tab') {
    let requested = parameters.tab_id
    if (!Number.isInteger(requested) && Number.isInteger(parameters.index)) requested = [...session.tabIds][parameters.index]
    const tab = await sessions.selectTab(session, requested)
    tabs.assertAllowed(tab.url, allowedHosts); await chrome.tabs.update(tab.id, { active: true }); await chrome.windows.update(tab.windowId, { focused: true }).catch(() => {})
    await sessions.emit('session_changed', session, { tab_id: tab.id })
    return { tab_id: tab.id, window_id: tab.windowId, url: tab.url || '', title: tab.title || '' }
  }
  if (command === 'close_tab') {
    const requested = sessions.assertTab(session, parameters.tab_id ?? tabId)
    await tabs.close(requested); await sessions.removeTab(requested)
    return { tab_id: requested, closed: true }
  }
  if (command === 'new_window') {
    const checked = parameters.url ? tabs.assertAllowed(parameters.url, allowedHosts) : undefined
    const win = await chrome.windows.create({ url: checked, focused: parameters.focused !== false, incognito: parameters.incognito === true })
    const created = (win.tabs || [])[0]
    if (created) await sessions.addTab(session, created)
    if (Number.isInteger(win.id)) { session.windowIds.add(win.id); session.activeWindowId = win.id; await sessions.persist() }
    return { window_id: win.id, tab_id: created?.id || null, incognito: Boolean(win.incognito) }
  }
  if (command === 'list_windows') {
    const windows = []
    for (const id of session.windowIds) { const win = await chrome.windows.get(id).catch(() => null); if (win) windows.push({ window_id: win.id, focused: win.focused, state: win.state, type: win.type, active: win.id === session.activeWindowId }) }
    return { windows }
  }
  if (['switch_window', 'minimize_window', 'maximize_window', 'close_window'].includes(command)) {
    let windowId = parameters.window_id
    if (!Number.isInteger(windowId) && Number.isInteger(parameters.index)) windowId = [...session.windowIds][parameters.index]
    if (!Number.isInteger(windowId)) windowId = session.activeWindowId
    if (!session.windowIds.has(windowId)) throw Object.assign(new Error('Window is not owned by this session'), { code: 'window_not_owned' })
    if (command === 'close_window') { await chrome.windows.remove(windowId); session.windowIds.delete(windowId); await sessions.persist(); return { window_id: windowId, closed: true } }
    const state = command === 'minimize_window' ? 'minimized' : command === 'maximize_window' ? 'maximized' : 'normal'
    const win = await chrome.windows.update(windowId, { focused: command === 'switch_window', ...(command === 'switch_window' ? {} : { state }) })
    session.activeWindowId = windowId; await sessions.persist(); return { window_id: windowId, state: win.state, focused: win.focused }
  }
  sessions.assertTab(session, tabId)
  if (command === 'navigate') return tabs.navigate(tabId, parameters.url, allowedHosts, parameters.timeout_ms)
  if (command === 'reload') { await chrome.tabs.reload(tabId); return tabs.waitComplete(tabId, parameters.timeout_ms) }
  if (command === 'back') { await chrome.tabs.goBack(tabId); return tabs.waitComplete(tabId, parameters.timeout_ms) }
  if (command === 'forward') { await chrome.tabs.goForward(tabId); return tabs.waitComplete(tabId, parameters.timeout_ms) }
  const tab = await chrome.tabs.get(tabId)
  tabs.assertAllowed(tab.url, allowedHosts)
  if (command === 'get_url') return { tab_id: tab.id, url: tab.url || '' }
  if (command === 'get_title') return { tab_id: tab.id, title: tab.title || '' }
  throw Object.assign(new Error(`Unsupported browser operation: ${command}`), { code: 'unsupported_operation' })
}
