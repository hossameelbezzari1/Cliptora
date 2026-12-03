function normalizeDomain(value) { return String(value || '').trim().toLowerCase().replace(/^\.+|\.+$/g, '') }
function ensureDomain(domain, hosts) {
  const value = normalizeDomain(domain || hosts[0])
  if (!value || !hosts.some(host => value === host || value.endsWith(`.${host}`))) throw Object.assign(new Error('Cookie domain is not authorized'), { code: 'host_not_allowed' })
  return value
}
const sensitiveName = name => /(?:^|[_-])(session|token|auth|jwt|password|secret|sid|csrf)(?:$|[_-])/i.test(name)

export class CookieManager {
  constructor() { this.confirmations = new Map() }
  authorize(domain, operation) {
    const token = crypto.randomUUID(); this.confirmations.set(token, { domain: normalizeDomain(domain), operation, expires: Date.now() + 60_000 }); return token
  }
  consume(token, domain, operation) {
    const row = this.confirmations.get(token); this.confirmations.delete(token)
    if (!row || row.expires < Date.now() || row.domain !== domain || row.operation !== operation) throw Object.assign(new Error('Local user confirmation is required'), { code: 'awaiting_user_action' })
  }
  async metadata(domain) {
    if (!(await chrome.permissions.contains({ permissions: ['cookies'] }))) throw Object.assign(new Error('Enable local cookie access in the extension popup'), { code: 'awaiting_user_action' })
    const rows = await chrome['cookies'].getAll({ domain })
    return rows.map(cookie => ({ name: sensitiveName(cookie.name) ? '[protected]' : cookie.name, domain: cookie.domain, path: cookie.path, secure: cookie.secure, http_only: cookie.httpOnly, same_site: cookie.sameSite, session: cookie.session, expiration_date: cookie.expirationDate || null, value_protected: true }))
  }
  async command(command, parameters, context) {
    const domain = ensureDomain(parameters.domain, context.allowedHosts)
    if (command === 'cookies_list') { const cookies = await this.metadata(domain); return { domain, cookies, count: cookies.length, values_included: false } }
    if (command === 'cookies_import' || command === 'cookies_export') throw Object.assign(new Error('Cookie import/export must be initiated from the local extension popup'), { code: 'awaiting_user_action' })
    if (command === 'cookies_delete') {
      this.consume(parameters.confirmation_token, domain, 'delete')
      const rows = await chrome['cookies'].getAll({ domain, name: parameters.name })
      for (const cookie of rows) await chrome['cookies'].remove({ url: `${cookie.secure ? 'https' : 'http'}://${cookie.domain.replace(/^\./, '')}${cookie.path}`, name: cookie.name, storeId: cookie.storeId })
      return { domain, deleted: rows.length }
    }
    if (command === 'cookies_clear') {
      this.consume(parameters.confirmation_token, domain, 'clear')
      const rows = await chrome['cookies'].getAll({ domain })
      for (const cookie of rows) await chrome['cookies'].remove({ url: `${cookie.secure ? 'https' : 'http'}://${cookie.domain.replace(/^\./, '')}${cookie.path}`, name: cookie.name, storeId: cookie.storeId })
      return { domain, cleared: rows.length }
    }
    throw Object.assign(new Error('Unsupported cookie operation'), { code: 'unsupported_operation' })
  }
  async exportLocal(domain) {
    if (!(await chrome.permissions.contains({ permissions: ['cookies'] }))) throw new Error('Local cookie permission is required')
    domain = normalizeDomain(domain); const rows = await chrome['cookies'].getAll({ domain })
    return rows.filter(cookie => !cookie.httpOnly && !sensitiveName(cookie.name)).map(({ name, value, path, secure, sameSite, expirationDate }) => ({ domain, name, value, path, secure, sameSite, expirationDate }))
  }
  async importLocal(domain, rows) {
    if (!(await chrome.permissions.contains({ permissions: ['cookies'] }))) throw new Error('Local cookie permission is required')
    domain = normalizeDomain(domain); if (!Array.isArray(rows) || rows.length > 500) throw new Error('Invalid cookie file')
    let imported = 0
    for (const row of rows) {
      if (!row || normalizeDomain(row.domain) !== domain || typeof row.name !== 'string' || typeof row.value !== 'string' || sensitiveName(row.name)) continue
      await chrome['cookies'].set({ url: `https://${domain}${String(row.path || '/')}`, name: row.name.slice(0, 256), value: row.value.slice(0, 4096), path: String(row.path || '/'), secure: row.secure !== false, sameSite: ['no_restriction','lax','strict','unspecified'].includes(row.sameSite) ? row.sameSite : 'lax', expirationDate: Number.isFinite(row.expirationDate) ? row.expirationDate : undefined })
      imported += 1
    }
    return imported
  }
}
