const URLS = {
  youtube: 'https://www.youtube.com/', tiktok: 'https://www.tiktok.com/',
  instagram: 'https://www.instagram.com/', facebook: 'https://www.facebook.com/',
  google: 'https://myaccount.google.com/',
}

export class TabManager {
  async get(provider, url = URLS[provider]) {
    if (!url) throw new Error(`Unsupported platform: ${provider}`)
    const target = new URL(url)
    const tabs = await chrome.tabs.query({})
    let tab = tabs.find(item => {
      try { return new URL(item.url).hostname === target.hostname } catch (_) { return false }
    })
    if (!tab) tab = await chrome.tabs.create({ url, active: false })
    else if (url && tab.url !== url) tab = await chrome.tabs.update(tab.id, { url })
    await this.wait(tab.id, target.hostname)
    return chrome.tabs.get(tab.id)
  }

  async wait(tabId, expectedHost, timeout = 30000) {
    const deadline = Date.now() + timeout
    while (Date.now() < deadline) {
      const tab = await chrome.tabs.get(tabId)
      let host = ''
      try { host = new URL(tab.url).hostname } catch (_) { }
      if (tab.status === 'complete' && (host === expectedHost || host.endsWith(`.${expectedHost}`))) return tab
      await new Promise(resolve => setTimeout(resolve, 300))
    }
    throw new Error(`Timed out opening ${expectedHost}`)
  }

  async run(tabId, func, args = []) {
    const [result] = await chrome.scripting.executeScript({ target: { tabId }, func, args })
    return result?.result
  }
}

