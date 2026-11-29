import { TabManager } from '../core/TabManager.js'

export class GoogleProvider {
  constructor(events) { this.events = events; this.tabs = new TabManager() }
  async currentIdentity() {
    const tab = await this.tabs.get('google', 'https://myaccount.google.com/')
    return this.tabs.run(tab.id, () => {
      const text = document.body?.innerText || ''
      const email = text.match(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/i)?.[0] || ''
      const name = document.querySelector('h1')?.textContent?.trim() || ''
      return { authenticated: !location.pathname.includes('signin') && Boolean(email || name), account_id: email, account_name: name || email, username: email }
    })
  }
  async discoverAccounts() {
    const identity = await this.currentIdentity()
    if (!identity.authenticated) return []
    return [{ provider: 'google', ...identity, verified: true, active: true, session_status: 'available' }]
  }
  async switchAccount() { return false }
  async verifyAccount(id) { const current = await this.currentIdentity(); return current.authenticated && (!id || current.account_id === id) }
  async execute(operation) {
    if (operation === 'verify_account') return this.currentIdentity()
    if (operation === 'open_account') { const tab = await this.tabs.get('google'); await chrome.tabs.update(tab.id, { active: true }); return { opened: true } }
    throw Object.assign(new Error('Google operation is not supported by this bridge version'), { code: 'unsupported_operation' })
  }
}

