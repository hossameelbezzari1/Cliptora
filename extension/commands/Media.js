export const MEDIA_COMMANDS = new Set(['download', 'download_status', 'wait_for_download', 'cancel_download', 'upload_file', 'upload_media', 'upload_multiple', 'select_file', 'remove_temporary_media'])

import { setFileInput } from '../core/FileInputController.js'

async function secureMediaUrl(rawUrl) {
  const config = await chrome.storage.local.get(['serverAddress'])
  const server = new URL(String(config.serverAddress || 'http://localhost:8100'))
  const url = new URL(String(rawUrl || ''), server)
  const authorizedPath = url.pathname.startsWith('/api/v1/browser-bridge/command-media/')
    || url.pathname.startsWith('/api/v1/browser-bridge/media/')
  if (url.origin !== server.origin || !authorizedPath) {
    throw Object.assign(new Error('Media URL is not an authorized CLIPTORA transfer'), { code: 'host_not_allowed' })
  }
  if (!url.searchParams.get('token')) {
    throw Object.assign(new Error('Authorized media token is missing'), { code: 'invalid_command' })
  }
  return url.href
}

async function waitForDownload(downloadId, signal, timeoutMs) {
  const deadline = Date.now() + Math.max(1000, Math.min(Number(timeoutMs) || 300000, 600000))
  while (Date.now() < deadline) {
    if (signal?.aborted) {
      await chrome.downloads.cancel(downloadId).catch(() => {})
      throw Object.assign(new Error('Media transfer cancelled'), { code: 'cancelled' })
    }
    const [item] = await chrome.downloads.search({ id: downloadId })
    if (!item) throw new Error('Chrome removed the temporary media download')
    if (item.error) throw new Error(`Media transfer failed: ${item.error}`)
    if (item.state === 'complete') return item
    await new Promise(resolve => setTimeout(resolve, 250))
  }
  await chrome.downloads.cancel(downloadId).catch(() => {})
  throw Object.assign(new Error('Media transfer timed out'), { code: 'timeout' })
}

export async function executeMedia(command, parameters, context) {
  context.session.downloadIds ||= new Set()
  if (command === 'download') {
    context.tabs.assertAllowed(parameters.url, context.allowedHosts)
    const downloadId = await chrome.downloads.download({ url: parameters.url, filename: parameters.filename, saveAs: false, conflictAction: 'uniquify' })
    context.session.downloadIds.add(downloadId)
    await context.sessions.emit('download_started', context.session, { command_id: context.session.runningCommand, download_id: downloadId })
    return { download_id: downloadId, state: 'in_progress' }
  }
  if (command === 'download_status' || command === 'wait_for_download') {
    if (!context.session.downloadIds.has(parameters.download_id)) throw Object.assign(new Error('Download is not owned by this session'), { code: 'download_not_owned' })
    if (command === 'wait_for_download') {
      const item = await waitForDownload(parameters.download_id, context.signal, parameters.timeout_ms || context.timeoutMs)
      await context.sessions.emit('download_completed', context.session, { download_id: item.id })
      return { download_id: item.id, state: item.state, bytes_received: item.bytesReceived, total_bytes: item.totalBytes }
    }
    const [item] = await chrome.downloads.search({ id: parameters.download_id })
    if (!item) throw Object.assign(new Error('Download was not found'), { code: 'not_found' })
    return { download_id: item.id, state: item.state, bytes_received: item.bytesReceived, total_bytes: item.totalBytes, error: item.error || null }
  }
  if (command === 'cancel_download') { if (!context.session.downloadIds.has(parameters.download_id)) throw Object.assign(new Error('Download is not owned by this session'), { code: 'download_not_owned' }); await chrome.downloads.cancel(parameters.download_id); return { download_id: parameters.download_id, cancelled: true } }
  if (command === 'remove_temporary_media') {
    if (Number.isInteger(parameters.download_id)) {
      if (!context.session.downloadIds.has(parameters.download_id)) throw Object.assign(new Error('Download is not owned by this session'), { code: 'download_not_owned' })
      await chrome.downloads.removeFile(parameters.download_id).catch(() => {})
      await chrome.downloads.erase({ id: parameters.download_id }).catch(() => {})
      context.session.downloadIds.delete(parameters.download_id)
    }
    return { removed: true }
  }
  if (['upload_file', 'upload_media', 'select_file'].includes(command)) {
    if (!Number.isInteger(context.tabId)) throw Object.assign(new Error('No managed tab is selected'), { code: 'invalid_tab' })
    const tab = await chrome.tabs.get(context.tabId)
    context.tabs.assertAllowed(tab.url, context.allowedHosts)
    const url = await secureMediaUrl(parameters.media_url)
    const requestedName = String(parameters.filename || '').split(/[\\/]/).pop()
      ?.replace(/[^a-zA-Z0-9._ -]/g, '_').slice(0, 180) || undefined
    const downloadId = await chrome.downloads.download({
      url,
      filename: requestedName,
      saveAs: false,
      conflictAction: 'uniquify',
    })
    context.session.downloadIds.add(downloadId)
    try {
      const item = await waitForDownload(downloadId, context.signal, context.timeoutMs)
      await setFileInput(context.tabId, parameters.target, item.filename)
      const name = String(item.filename || '').split(/[\\/]/).pop() || ''
      await context.sessions.emit('file_selected', context.session, { tab_id: context.tabId, download_id: downloadId, filename: name })
      return { tab_id: context.tabId, download_id: downloadId, selected: true, filename: name }
    } catch (error) {
      await chrome.downloads.removeFile(downloadId).catch(() => {})
      await chrome.downloads.erase({ id: downloadId }).catch(() => {})
      throw error
    }
  }
  if (command === 'upload_multiple') {
    if (!Number.isInteger(context.tabId)) throw Object.assign(new Error('No managed tab is selected'), { code: 'invalid_tab' })
    if (!Array.isArray(parameters.media_urls) || !parameters.media_urls.length || parameters.media_urls.length > 20) throw Object.assign(new Error('A bounded media_urls list is required'), { code: 'invalid_command' })
    const paths = []; const downloadIds = []
    try {
      for (let index = 0; index < parameters.media_urls.length; index += 1) {
        const url = await secureMediaUrl(parameters.media_urls[index])
        const requested = Array.isArray(parameters.filenames) ? String(parameters.filenames[index] || '').replace(/[^a-zA-Z0-9._ -]/g, '_').slice(0, 180) || undefined : undefined
        const id = await chrome.downloads.download({ url, filename: requested, saveAs: false, conflictAction: 'uniquify' })
        context.session.downloadIds.add(id); downloadIds.push(id)
        const item = await waitForDownload(id, context.signal, context.timeoutMs); paths.push(item.filename)
      }
      await setFileInput(context.tabId, parameters.target, paths)
      await context.sessions.emit('file_selected', context.session, { tab_id: context.tabId, download_ids: downloadIds, file_count: paths.length })
      return { tab_id: context.tabId, download_ids: downloadIds, selected: true, file_count: paths.length }
    } catch (error) {
      for (const id of downloadIds) { await chrome.downloads.removeFile(id).catch(() => {}); await chrome.downloads.erase({ id }).catch(() => {}) }
      throw error
    }
  }
  throw Object.assign(new Error(`Unsupported media operation: ${command}`), { code: 'unsupported_operation' })
}
