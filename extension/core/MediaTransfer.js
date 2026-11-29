export async function downloadMedia(mediaUrl, context) {
  if (!mediaUrl) throw new Error('Secure media URL is missing')
  const absolute = new URL(
    mediaUrl,
    context.serverAddress || 'http://localhost:8100',
  ).href
  const downloadId = await chrome.downloads.download({
    url: absolute,
    saveAs: false,
    conflictAction: 'uniquify',
  })

  while (true) {
    if (context.signal?.aborted) {
      await chrome.downloads.cancel(downloadId).catch(() => {})
      await chrome.downloads.removeFile(downloadId).catch(() => {})
      throw Object.assign(new Error('Cancelled'), { code: 'cancelled' })
    }
    const [item] = await chrome.downloads.search({ id: downloadId })
    if (!item) throw new Error('Chrome removed the media download')
    if (item.error) throw new Error(`Media download failed: ${item.error}`)
    const total = Number(item.totalBytes) || 0
    const received = Number(item.bytesReceived) || 0
    const percent = total > 0 ? Math.min(35, 5 + Math.round((received / total) * 30)) : 10
    context.progress('processing', percent, total > 0
      ? `Downloading project media (${Math.round((received / total) * 100)}%)`
      : 'Downloading project media')
    if (item.state === 'complete') {
      context.log('info', `Project media downloaded as ${item.filename || 'a temporary file'}`)
      return { downloadId, filename: item.filename || '' }
    }
    await new Promise(resolve => setTimeout(resolve, 500))
  }
}

export async function removeDownloadedMedia(downloadId) {
  if (!Number.isInteger(downloadId)) return
  await chrome.downloads.removeFile(downloadId).catch(() => {})
  await chrome.downloads.erase({ id: downloadId }).catch(() => {})
}
