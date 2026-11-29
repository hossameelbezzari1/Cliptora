import { TabManager } from '../core/TabManager.js'
import { downloadMedia } from '../core/MediaTransfer.js'

export class FacebookProvider {
  constructor(events) { this.events = events; this.tabs = new TabManager() }
  async currentIdentity() {
    const tab = await this.tabs.get('facebook')
    return this.tabs.run(tab.id, () => {
      const profile = document.querySelector('a[aria-label*="profile" i], a[href*="/me/"]')
      const name = profile?.getAttribute('aria-label') || profile?.textContent?.trim() || ''
      const login = Boolean(document.querySelector('input[name="email"], form[action*="login"]'))
      return { authenticated: !login && Boolean(name), account_id: name, account_name: name || 'Facebook account', username: name,
        avatar_url: profile?.querySelector('img')?.src || '', active: true, verified: Boolean(name), session_status: login ? 'login_required' : 'available' }
    })
  }
  async discoverAccounts() { const current = await this.currentIdentity(); return current.authenticated ? [{ provider: 'facebook', ...current }] : [] }
  async switchAccount() { return false }
  async verifyAccount(id) { const current = await this.currentIdentity(); return current.authenticated && (!id || current.account_id === id) }
  async execute(operation, parameters, context) {
    if (operation === 'verify_account') return this.currentIdentity()
    if (operation === 'open_account') { const tab = await this.tabs.get('facebook'); await chrome.tabs.update(tab.id, { active: true }); return { opened: true } }
    if (operation.startsWith('upload_')) {
      await downloadMedia(parameters.media_url, context)
      const tab = await this.tabs.get('facebook'); await chrome.tabs.update(tab.id, { active: true })
      context.progress('awaiting_user_action', 20, 'Select the downloaded CLIPTORA media and choose the verified Facebook Page')
      throw Object.assign(new Error('Facebook requires user-assisted media selection and final review'), { code: 'awaiting_user_action' })
    }
    throw Object.assign(new Error(`Facebook ${operation} is not safely supported by this extension version`), { code: 'unsupported_operation' })
  }
}

