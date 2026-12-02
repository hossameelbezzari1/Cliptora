export const BROWSER_COMMANDS = new Set([
  'navigate', 'reload', 'back', 'forward', 'get_url', 'get_title',
  'new_tab', 'switch_tab', 'close_tab', 'list_tabs', 'activate_tab',
])

export async function executeBrowser(command, parameters, context) {
  const { tabs, tabId, allowedHosts } = context
  if (command === 'list_tabs') return { tabs: await tabs.list(allowedHosts) }
  if (command === 'new_tab') return tabs.create(parameters.url, parameters.active !== false, allowedHosts, parameters.timeout_ms)
  if (command === 'switch_tab' || command === 'activate_tab') return tabs.activate(parameters.tab_id, parameters.index, allowedHosts)
  if (command === 'close_tab') return tabs.close(parameters.tab_id || tabId)
  if (command === 'navigate' && !Number.isInteger(tabId)) return tabs.create(parameters.url, true, allowedHosts, parameters.timeout_ms)
  if (!Number.isInteger(tabId)) throw Object.assign(new Error('No managed browser tab is selected'), { code: 'invalid_tab' })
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
