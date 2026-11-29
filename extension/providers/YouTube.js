import { TabManager } from '../core/TabManager.js'
import { downloadMedia, removeDownloadedMedia } from '../core/MediaTransfer.js'

function identityFromPage() {
  const channelId = document.querySelector('meta[itemprop="channelId"]')?.content ||
    document.querySelector('link[rel="canonical"][href*="/channel/"]')?.href?.match(/\/channel\/([^/?]+)/)?.[1] || ''
  const avatar = document.querySelector('#avatar-btn img, button#avatar-btn img')
  const label = avatar?.getAttribute('alt') || avatar?.getAttribute('aria-label') || ''
  const signedOut = Boolean(document.querySelector('a[href*="accounts.google.com/ServiceLogin"], ytd-button-renderer a[href*="ServiceLogin"]'))
  return { authenticated: !signedOut, account_id: channelId || label, channel_id: channelId,
    account_name: label || channelId || 'YouTube account', channel_name: document.querySelector('meta[property="og:title"]')?.content || label,
    avatar_url: avatar?.src || '', active: true, verified: Boolean(channelId || label), session_status: signedOut ? 'login_required' : 'available' }
}

export class YouTubeProvider {
  constructor(events) { this.events = events; this.tabs = new TabManager() }
  async currentIdentity() { const tab = await this.tabs.get('youtube'); return this.tabs.run(tab.id, identityFromPage) }
  async discoverAccounts() {
    const tab = await this.tabs.get('youtube', 'https://www.youtube.com/account')
    const accounts = await this.tabs.run(tab.id, () => {
      const rows = [...document.querySelectorAll('a[href*="/channel/"], ytd-account-item-renderer')]
      const seen = new Set(); const result = []
      for (const row of rows) {
        const link = row.matches('a') ? row : row.querySelector('a[href*="/channel/"]')
        const channel = link?.href?.match(/\/channel\/([^/?]+)/)?.[1] || row.getAttribute('data-channel-id') || ''
        const name = row.querySelector('#channel-title, #account-name, yt-formatted-string')?.textContent?.trim() || link?.textContent?.trim() || ''
        if (!channel || seen.has(channel)) continue
        seen.add(channel); result.push({ provider: 'youtube', account_id: channel, channel_id: channel,
          account_name: name || channel, channel_name: name || channel,
          avatar_url: row.querySelector('img')?.src || '', active: false, verified: true, session_status: 'available' })
      }
      return result
    })
    const current = await this.currentIdentity()
    if (current.authenticated && current.account_id && !accounts.some(item => item.account_id === current.account_id)) accounts.unshift({ provider: 'youtube', ...current })
    return accounts
  }
  async switchAccount(accountId) {
    const tab = await this.tabs.get('youtube', 'https://www.youtube.com/account')
    const clicked = await this.tabs.run(tab.id, requested => {
      const link = [...document.querySelectorAll('a[href*="/channel/"]')].find(item => item.href.includes(`/channel/${requested}`))
      if (!link) return false
      link.click(); return true
    }, [accountId])
    if (!clicked) { await chrome.tabs.update(tab.id, { active: true }); return false }
    await new Promise(resolve => setTimeout(resolve, 1500)); return true
  }
  async verifyAccount(accountId, channelId) {
    const current = await this.currentIdentity(); const expected = channelId || accountId
    return current.authenticated && (!expected || current.channel_id === expected || current.account_id === expected)
  }
  async _readCards(url, limit = 20) {
    const tab = await this.tabs.get('youtube', url)
    return this.tabs.run(tab.id, maximum => [...document.querySelectorAll('ytd-video-renderer, ytd-rich-item-renderer, ytd-grid-video-renderer')].slice(0, maximum).map(card => {
      const link = card.querySelector('a#video-title, a[href*="watch?v="]'); const href = link?.href || ''
      return { video_id: new URL(href || location.href).searchParams.get('v') || '', title: link?.textContent?.trim() || '', url: href,
        channel: card.querySelector('#channel-name, ytd-channel-name')?.textContent?.trim() || '',
        metadata: card.querySelector('#metadata-line')?.textContent?.trim() || '' }
    }).filter(item => item.video_id), [Math.max(1, Math.min(Number(limit) || 20, 100))])
  }
  async _readStudioVideos(limit = 20) {
    const identity = await this.currentIdentity()
    if (!identity.authenticated || !identity.channel_id) {
      throw Object.assign(new Error('A verified YouTube channel is required'), { code: 'login_required' })
    }
    const tab = await this.tabs.get('youtube', `https://studio.youtube.com/channel/${encodeURIComponent(identity.channel_id)}/videos`)
    return this.tabs.run(tab.id, maximum => [...document.querySelectorAll('ytcp-video-row')].slice(0, maximum).map(row => {
      const link = row.querySelector('a[href*="/video/"][href*="/edit"], a#video-title')
      const href = link?.href || ''
      const videoId = href.match(/\/video\/([^/?]+)\/edit/)?.[1] || ''
      return {
        video_id: videoId,
        title: link?.textContent?.trim() || row.querySelector('#video-title')?.textContent?.trim() || '',
        url: videoId ? `https://www.youtube.com/watch?v=${videoId}` : '',
        visibility: row.querySelector('[id*="visibility"], [class*="visibility"]')?.textContent?.trim() || '',
        metadata: row.textContent?.trim().slice(0, 1000) || '',
      }
    }).filter(item => item.video_id), [Math.max(1, Math.min(Number(limit) || 20, 100))])
  }
  async _userAssistedUpload(parameters, context) {
    const transfer = await downloadMedia(parameters.media_url, context)
    const tab = await this.tabs.get('youtube', 'https://studio.youtube.com/channel/UC/videos/upload')
    await chrome.tabs.update(tab.id, { active: true })
    context.progress('awaiting_user_action', 20, 'Select the downloaded CLIPTORA media file in YouTube Studio')
    const deadline = Date.now() + 1000 * 60 * 30
    while (Date.now() < deadline) {
      if (context.signal.aborted) throw Object.assign(new Error('Cancelled'), { code: 'cancelled' })
      const state = await this.tabs.run(tab.id, values => {
        const title = document.querySelector('#textbox[aria-label*="title" i], #title-textarea #textbox')
        const description = document.querySelector('#description-textarea #textbox')
        if (title && values.title && !title.textContent?.trim()) { title.textContent = values.title; title.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: values.title })) }
        if (description && values.description && !description.textContent?.trim()) { description.textContent = values.description; description.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: values.description })) }
        const link = document.querySelector('a[href*="youtu.be/"], a[href*="youtube.com/watch"]')?.href || ''
        const done = [...document.querySelectorAll('ytcp-button, button')].some(item => /close|done/i.test(item.textContent || '') && !item.disabled) && Boolean(link)
        return { hasFile: !document.querySelector('input[type="file"]') || Boolean(document.querySelector('ytcp-uploads-dialog')), link, done }
      }, [{ title: parameters.title || '', description: parameters.description || '' }])
      if (state?.hasFile) context.progress('uploading', 45, 'YouTube Studio is uploading the selected file')
      if (state?.done) {
        await removeDownloadedMedia(transfer.downloadId)
        return {
          url: state.link,
          requested_upload_mode: parameters.upload_mode || 'draft',
          requested_visibility: parameters.visibility || 'private',
          user_assisted: true,
          platform_completed: true,
        }
      }
      await new Promise(resolve => setTimeout(resolve, 1500))
    }
    throw new Error('Timed out waiting for the YouTube Studio upload to finish')
  }
  async execute(operation, parameters, context) {
    if (operation === 'verify_account') return this.currentIdentity()
    if (operation === 'open_account') { const tab = await this.tabs.get('youtube'); await chrome.tabs.update(tab.id, { active: true }); return { opened: true } }
    if (operation === 'get_my_videos') { const videos = await this._readStudioVideos(parameters.limit); return { videos, count: videos.length } }
    if (operation === 'search_videos') { const videos = await this._readCards(`https://www.youtube.com/results?search_query=${encodeURIComponent(parameters.query || '')}`, parameters.limit); return { videos, count: videos.length, query: parameters.query || '' } }
    if (operation === 'get_video') {
      const id = String(parameters.video_id || '').replace(/^.*(?:v=|youtu\.be\/|shorts\/)/, '').slice(0, 11)
      const tab = await this.tabs.get('youtube', `https://www.youtube.com/watch?v=${encodeURIComponent(id)}`)
      return this.tabs.run(tab.id, () => ({ video_id: new URL(location.href).searchParams.get('v'), url: location.href,
        title: document.querySelector('h1 yt-formatted-string, h1')?.textContent?.trim() || document.title,
        description: document.querySelector('#description-inline-expander, #description')?.textContent?.trim() || '' }))
    }
    if (operation === 'get_comments') {
      const id = String(parameters.video_id || '').slice(-11); const tab = await this.tabs.get('youtube', `https://www.youtube.com/watch?v=${encodeURIComponent(id)}`)
      await this.tabs.run(tab.id, () => window.scrollTo(0, Math.max(700, document.body.scrollHeight * .4)))
      await new Promise(resolve => setTimeout(resolve, 1500))
      const comments = await this.tabs.run(tab.id, maximum => [...document.querySelectorAll('ytd-comment-thread-renderer')].slice(0, maximum).map(item => ({
        author: item.querySelector('#author-text')?.textContent?.trim() || '', text: item.querySelector('#content-text')?.textContent?.trim() || '',
        comment_id: item.querySelector('a[href*="lc="]')?.href?.match(/[?&]lc=([^&]+)/)?.[1] || '' })), [Math.min(Number(parameters.limit) || 20, 100)])
      return { comments, count: comments.length, video_id: id }
    }
    if (operation === 'upload_video') return this._userAssistedUpload(parameters, context)
    throw Object.assign(new Error(`YouTube ${operation} is disabled because no verified safe UI implementation is available`), { code: 'unsupported_operation' })
  }
}

