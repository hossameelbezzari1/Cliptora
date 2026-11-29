import { TabManager } from '../core/TabManager.js'
import { downloadMedia } from '../core/MediaTransfer.js'

export class TikTokProvider {
  constructor(events) { this.events = events; this.tabs = new TabManager() }
  async currentIdentity() {
    const tab = await this.tabs.get('tiktok')
    return this.tabs.run(tab.id, () => {
      const profile = document.querySelector('a[href^="/@"][data-e2e*="profile"], a[href^="/@"]')
      const username = profile?.getAttribute('href')?.match(/\/@([^/?]+)/)?.[1] || ''
      const login = Boolean(document.querySelector('[data-e2e="top-login-button"]'))
      return { authenticated: !login && Boolean(username), account_id: username, account_name: username || 'TikTok account', username,
        avatar_url: profile?.querySelector('img')?.src || '', active: true, verified: Boolean(username), session_status: login ? 'login_required' : 'available' }
    })
  }
  async discoverAccounts() { const current = await this.currentIdentity(); return current.authenticated ? [{ provider: 'tiktok', ...current }] : [] }
  async switchAccount() { return false }
  async verifyAccount(id) { const current = await this.currentIdentity(); return current.authenticated && (!id || current.account_id === id) }
  async execute(operation, parameters, context) {
    if (operation === 'verify_account') return this.currentIdentity()
    if (operation === 'open_account') { const tab = await this.tabs.get('tiktok'); await chrome.tabs.update(tab.id, { active: true }); return { opened: true } }
    if (operation === 'upload_video') {
      await downloadMedia(parameters.media_url, context)
      const tab = await this.tabs.get('tiktok', 'https://www.tiktok.com/tiktokstudio/upload')
      await chrome.tabs.update(tab.id, { active: true })
      context.progress('awaiting_user_action', 20, 'Select the downloaded CLIPTORA video in TikTok Studio and review publication consent')
      throw Object.assign(new Error('TikTok requires user review and file selection in its upload interface'), { code: 'awaiting_user_action' })
    }
    throw Object.assign(new Error(`TikTok ${operation} is not safely supported by this extension version`), { code: 'unsupported_operation' })
  }
}

