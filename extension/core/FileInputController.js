function safeSelector(value) {
  if (typeof value !== 'string' || !value.trim() || value.length > 1000) {
    throw Object.assign(new Error('File input requires a bounded CSS selector'), { code: 'invalid_command' })
  }
  return value.trim()
}

export async function setFileInput(tabId, target, filename) {
  const files = Array.isArray(filename) ? filename : [filename]
  if (!Number.isInteger(tabId) || !files.length || files.some(value => typeof value !== 'string' || !value)) {
    throw Object.assign(new Error('Invalid file input request'), { code: 'invalid_command' })
  }
  const selector = safeSelector(target)
  const debuggee = { tabId }
  let attached = false
  try {
    await chrome.debugger.attach(debuggee, '1.3')
    attached = true
    const document = await chrome.debugger.sendCommand(debuggee, 'DOM.getDocument', {
      depth: -1,
      pierce: true,
    })
    const rootId = document?.root?.nodeId
    if (!Number.isInteger(rootId)) throw new Error('Browser DOM is unavailable')
    const found = await chrome.debugger.sendCommand(debuggee, 'DOM.querySelector', {
      nodeId: rootId,
      selector,
    })
    if (!Number.isInteger(found?.nodeId) || found.nodeId < 1) {
      throw Object.assign(new Error('File input element was not found'), { code: 'element_not_found' })
    }
    const description = await chrome.debugger.sendCommand(debuggee, 'DOM.describeNode', {
      nodeId: found.nodeId,
      depth: 0,
    })
    const nodeName = String(description?.node?.nodeName || '').toLowerCase()
    const attributes = Array.isArray(description?.node?.attributes) ? description.node.attributes : []
    const typeIndex = attributes.findIndex(value => value === 'type')
    const inputType = typeIndex >= 0 ? String(attributes[typeIndex + 1] || '').toLowerCase() : ''
    if (nodeName !== 'input' || inputType !== 'file') {
      throw Object.assign(new Error('Target is not a file input'), { code: 'invalid_command' })
    }
    await chrome.debugger.sendCommand(debuggee, 'DOM.setFileInputFiles', {
      nodeId: found.nodeId,
      files,
    })
  } finally {
    if (attached) await chrome.debugger.detach(debuggee).catch(() => {})
  }
  await chrome.scripting.executeScript({
    target: { tabId },
    world: 'ISOLATED',
    func: selectorValue => {
      const element = document.querySelector(selectorValue)
      if (!element || element.tagName !== 'INPUT' || element.type !== 'file') return false
      element.dispatchEvent(new Event('input', { bubbles: true }))
      element.dispatchEvent(new Event('change', { bubbles: true }))
      return Boolean(element.files?.length)
    },
    args: [selector],
  })
  return true
}
