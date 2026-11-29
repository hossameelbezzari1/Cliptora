import { GoogleProvider } from '../providers/Google.js'
import { YouTubeProvider } from '../providers/YouTube.js'
import { TikTokProvider } from '../providers/TikTok.js'
import { InstagramProvider } from '../providers/Instagram.js'
import { FacebookProvider } from '../providers/Facebook.js'

export class SessionManager {
  constructor(events) {
    this.events = events
    this.providers = {
      google: new GoogleProvider(events), youtube: new YouTubeProvider(events),
      tiktok: new TikTokProvider(events), instagram: new InstagramProvider(events),
      facebook: new FacebookProvider(events),
    }
  }

  provider(name) {
    const item = this.providers[name]
    if (!item) throw new Error(`Unsupported provider: ${name}`)
    return item
  }

  async discover(name) {
    const accounts = await this.provider(name).discoverAccounts()
    const stored = await chrome.storage.local.get(['accounts'])
    const existing = Array.isArray(stored.accounts) ? stored.accounts : []
    const keep = existing.filter(item => item.provider !== name)
    await chrome.storage.local.set({ accounts: [...keep, ...accounts] })
    return accounts
  }

  async prepare(provider, account) {
    const adapter = this.provider(provider)
    const current = await adapter.currentIdentity()
    const requested = String(account?.account_id || '')
    const channel = String(account?.channel_id || '')
    if (!current?.authenticated) throw Object.assign(new Error('Login required'), { code: 'login_required' })
    if (requested && current.account_id !== requested) {
      await this.events.emit('switching_account', { provider, requested })
      const switched = await adapter.switchAccount(requested, channel)
      if (!switched) throw Object.assign(new Error('Manual account switch required'), { code: 'awaiting_user_action' })
    }
    const verified = await adapter.verifyAccount(requested, channel)
    if (!verified) throw Object.assign(new Error('Account identity verification failed'), { code: 'account_mismatch' })
    await chrome.storage.local.set({ activeAccount: { provider, account_id: requested, channel_id: channel } })
    return adapter
  }

  async remove(provider, accountId) {
    const stored = await chrome.storage.local.get(['accounts'])
    const accounts = (stored.accounts || []).filter(item => !(item.provider === provider && item.account_id === accountId))
    await chrome.storage.local.set({ accounts })
  }
}

