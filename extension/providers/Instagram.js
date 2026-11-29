import { TabManager } from '../core/TabManager.js'
import { downloadMedia } from '../core/MediaTransfer.js'

export class InstagramProvider {
  constructor(events) { this.events = events; this.tabs = new TabManager() }
  async currentIdentity() {
    const tab = await this.tabs.get('instagram')
    return this.tabs.run(tab.id, () => {
      const link = [...document.querySelectorAll('a[href^="/"]')].find(item => /^\/[A-Za-z0-9._]+\/$/.test(item.getAttribute('href') || '') && item.querySelector('img'))
      const username = link?.getAttribute('href')?.split('/').filter(Boolean)[0] || ''
      const login = Boolean(document.querySelector('input[name="username"], form[action*="login"]'))
      return { authenticated: !login && Boolean(username), account_id: username, account_name: username || 'Instagram account', username,
        avatar_url: link?.querySelector('img')?.src || '', active: true, verified: Boolean(username), session_status: login ? 'login_required' : 'available' }
    })
  }
  async discoverAccounts() { const current = await this.currentIdentity(); return current.authenticated ? [{ provider: 'instagram', ...current }] : [] }
  async switchAccount() { return false }
  async verifyAccount(id) { const current = await this.currentIdentity(); return current.authenticated && (!id || current.account_id === id) }
  async execute(operation, parameters, context) {
    if (operation === 'verify_account' || operation === 'get_account') return this.currentIdentity()
    if (operation === 'open_account') { const tab = await this.tabs.get('instagram'); await chrome.tabs.update(tab.id, { active: true }); return { opened: true } }
    if (operation.startsWith('upload_')) {
      await downloadMedia(parameters.media_url, context)
      const tab = await this.tabs.get('instagram'); await chrome.tabs.update(tab.id, { active: true })
      context.progress('awaiting_user_action', 20, 'Use Create in Instagram and select the downloaded CLIPTORA media')
      throw Object.assign(new Error('Instagram requires user-assisted media selection and final review'), { code: 'awaiting_user_action' })
    }
    throw Object.assign(new Error(`Instagram ${operation} is not safely supported by this extension version`), { code: 'unsupported_operation' })
  }
}

