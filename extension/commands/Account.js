export const ACCOUNT_COMMANDS = new Set(['discover_accounts', 'get_current_account', 'switch_account', 'verify_account', 'get_session_status'])

function inspectAccount(command, parameters) {
  const profile = parameters.profile || {}
  const read = (root, spec) => {
    if (!spec || typeof spec !== 'object') return ''
    const element = spec.selector ? root.querySelector(spec.selector) : root
    if (!element) return ''
    if (spec.attribute) return String(element.getAttribute(spec.attribute) || '').trim().slice(0, 2000)
    return String(element.innerText || element.textContent || '').trim().slice(0, 2000)
  }
  const current = () => {
    const cfg = profile.current || {}
    const signedOut = cfg.signed_out_selector ? Boolean(document.querySelector(cfg.signed_out_selector)) : false
    const fields = {}
    for (const [name, spec] of Object.entries(cfg.fields || {})) fields[name] = read(document, spec)
    const identity = fields.account_id || fields.username || fields.channel_id || ''
    return { authenticated: !signedOut && Boolean(identity), ...fields,
      session_status: signedOut || !identity ? 'login_required' : 'available' }
  }
  if (command === 'get_current_account' || command === 'get_session_status') return current()
  if (command === 'verify_account') {
    const item = current()
    const expected = String(parameters.channel_id || parameters.account_id || '')
    const actual = String(item.channel_id || item.account_id || item.username || '')
    return { ...item, verified: item.authenticated && (!expected || actual === expected || actual.includes(expected)) }
  }
  if (command === 'discover_accounts') {
    const cfg = profile.discovery || {}
    const maximum = Math.max(1, Math.min(Number(cfg.limit || 50), 100))
    const items = [...document.querySelectorAll(cfg.item_selector || ':not(*)')].slice(0, maximum)
    const seen = new Set(); const accounts = []
    for (const root of items) {
      const row = {}
      for (const [name, spec] of Object.entries(cfg.fields || {})) row[name] = read(root, spec)
      const identity = row.account_id || row.username || row.channel_id || ''
      if (!identity || seen.has(identity)) continue
      seen.add(identity)
      accounts.push({ ...row, authenticated: true, session_status: 'available' })
    }
    return { accounts, count: accounts.length }
  }
  if (command === 'switch_account') {
    const cfg = profile.switch
    if (!cfg?.item_selector || !cfg?.identity) {
      return { switched: false, unsupported: true }
    }
    const expected = String(parameters.channel_id || parameters.account_id || '')
    const matchMode = cfg.match_mode === 'contains' ? 'contains' : 'exact'
    const item = [...document.querySelectorAll(cfg.item_selector)].find(root => {
      const value = read(root, cfg.identity)
      return matchMode === 'contains' ? value.includes(expected) : value === expected
    })
    if (!item) return { switched: false, found: false }
    const clickable = cfg.click_selector ? item.querySelector(cfg.click_selector) : item
    if (!clickable) return { switched: false, found: true }
    clickable.click()
    return { switched: true, found: true }
  }
  throw new Error('Unsupported account operation')
}

export async function executeAccount(command, parameters, context) {
  if (!Number.isInteger(context.tabId)) {
    return { status: 'no_active_tab', authenticated: false }
  }
  const tab = await chrome.tabs.get(context.tabId)
  context.tabs.assertAllowed(tab.url, context.allowedHosts)
  const result = await context.tabs.run(context.tabId, inspectAccount, [command, parameters])
  if (command === 'switch_account' && result?.unsupported) {
    throw Object.assign(new Error('This account profile cannot switch accounts automatically'), { code: 'unsupported_operation' })
  }
  return { tab_id: context.tabId, provider: parameters.provider || null, ...result }
}
