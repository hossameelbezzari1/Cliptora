export class TabManager {
  async get(provider, url) {
    const homes = {
      youtube: 'https://www.youtube.com/', tiktok: 'https://www.tiktok.com/',
      instagram: 'https://www.instagram.com/', facebook: 'https://www.facebook.com/',
      google: 'https://myaccount.google.com/',
    }
    const target = new URL(url || homes[provider] || '')
    let tab = (await chrome.tabs.query({})).find(item => {
      try { return new URL(item.url).hostname === target.hostname } catch (_) { return false }
    })
    if (!tab) tab = await chrome.tabs.create({ url: target.href, active: false })
    else if (url && tab.url !== target.href) tab = await chrome.tabs.update(tab.id, { url: target.href })
    await this.waitComplete(tab.id, 30000)
    return chrome.tabs.get(tab.id)
  }

  assertAllowed(rawUrl, allowedHosts) {
    let url
    try { url = new URL(String(rawUrl || '')) } catch (_) { throw Object.assign(new Error('Invalid browser URL'), { code: 'invalid_url' }) }
    if (url.protocol !== 'https:' || url.username || url.password || (url.port && url.port !== '443')) {
      throw Object.assign(new Error('Only allowlisted HTTPS URLs are supported'), { code: 'host_not_allowed' })
    }
    const hostname = url.hostname.toLowerCase().replace(/\.$/, '')
    const allowed = allowedHosts.some(host => hostname === host || hostname.endsWith(`.${host}`))
    if (!allowed) throw Object.assign(new Error(`Browser host is not allowlisted: ${hostname}`), { code: 'host_not_allowed' })
    return url.href
  }

  async waitComplete(tabId, timeout = 30000) {
    const deadline = Date.now() + Math.max(100, Math.min(Number(timeout) || 30000, 600000))
    while (Date.now() < deadline) {
      const tab = await chrome.tabs.get(tabId)
      if (tab.status === 'complete') return { tab_id: tab.id, url: tab.url || '', title: tab.title || '' }
      await new Promise(resolve => setTimeout(resolve, 150))
    }
    throw Object.assign(new Error('Browser navigation timed out'), { code: 'timeout' })
  }

  async create(url, active, allowedHosts, timeout) {
    const checked = url ? this.assertAllowed(url, allowedHosts) : undefined
    const tab = await chrome.tabs.create({ url: checked, active: active !== false })
    if (checked) return this.waitComplete(tab.id, timeout)
    return { tab_id: tab.id, url: tab.url || '' }
  }

  async navigate(tabId, url, allowedHosts, timeout) {
    const checked = this.assertAllowed(url, allowedHosts)
    await chrome.tabs.update(tabId, { url: checked })
    return this.waitComplete(tabId, timeout)
  }

  async activate(tabId, index, allowedHosts) {
    let tab
    if (Number.isInteger(tabId)) tab = await chrome.tabs.get(tabId)
    else {
      const tabs = (await chrome.tabs.query({})).filter(item => {
        try { this.assertAllowed(item.url, allowedHosts); return true } catch (_) { return false }
      })
      tab = tabs[Number.isInteger(index) ? index : 0]
    }
    if (!tab?.id) throw Object.assign(new Error('Requested browser tab was not found'), { code: 'invalid_tab' })
    this.assertAllowed(tab.url, allowedHosts)
    await chrome.tabs.update(tab.id, { active: true })
    if (tab.windowId) await chrome.windows.update(tab.windowId, { focused: true }).catch(() => {})
    return { tab_id: tab.id, url: tab.url || '', title: tab.title || '' }
  }

  async close(tabId) {
    if (!Number.isInteger(tabId)) throw Object.assign(new Error('A tab_id is required'), { code: 'invalid_tab' })
    await chrome.tabs.remove(tabId)
    return { tab_id: tabId, closed: true }
  }

  async list(allowedHosts) {
    const output = []
    for (const tab of await chrome.tabs.query({})) {
      try {
        this.assertAllowed(tab.url, allowedHosts)
        output.push({ tab_id: tab.id, window_id: tab.windowId, active: tab.active, url: tab.url || '', title: tab.title || '', status: tab.status })
      } catch (_) {}
    }
    return output
  }

  async run(tabId, func, args = []) {
    const [result] = await chrome.scripting.executeScript({ target: { tabId }, func, args, world: 'ISOLATED' })
    if (result?.error) throw new Error(result.error)
    return result?.result
  }
}
