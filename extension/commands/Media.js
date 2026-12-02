export const MEDIA_COMMANDS = new Set(['download', 'download_status', 'cancel_download', 'upload_media', 'select_file', 'remove_temporary_media'])

export async function executeMedia(command, parameters, context) {
  if (command === 'download') {
    context.tabs.assertAllowed(parameters.url, context.allowedHosts)
    const downloadId = await chrome.downloads.download({ url: parameters.url, filename: parameters.filename, saveAs: false, conflictAction: 'uniquify' })
    return { download_id: downloadId, state: 'in_progress' }
  }
  if (command === 'download_status') {
    const [item] = await chrome.downloads.search({ id: parameters.download_id })
    if (!item) throw Object.assign(new Error('Download was not found'), { code: 'not_found' })
    return { download_id: item.id, state: item.state, bytes_received: item.bytesReceived, total_bytes: item.totalBytes, error: item.error || null }
  }
  if (command === 'cancel_download') { await chrome.downloads.cancel(parameters.download_id); return { download_id: parameters.download_id, cancelled: true } }
  if (command === 'remove_temporary_media') {
    if (Number.isInteger(parameters.download_id)) {
      await chrome.downloads.removeFile(parameters.download_id).catch(() => {})
      await chrome.downloads.erase({ id: parameters.download_id }).catch(() => {})
    }
    return { removed: true }
  }
  throw Object.assign(new Error('Chrome extensions cannot silently assign a local file to a file input; user selection is required'), { code: 'awaiting_user_action' })
}
