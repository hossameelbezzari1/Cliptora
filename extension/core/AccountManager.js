import { SessionManager } from './SessionManager.js'

const HOME = {
  youtube: 'https://www.youtube.com/', tiktok: 'https://www.tiktok.com/',
  instagram: 'https://www.instagram.com/', facebook: 'https://www.facebook.com/',
}

export class AccountManager {
  constructor(events) { this.sessions = new SessionManager(events) }
  discover(provider) { return this.sessions.discover(provider) }
  async open(provider) {
    const url = HOME[provider]
    if (!url) throw new Error('Unsupported platform')
    await chrome.tabs.create({ url, active: true })
  }
}

