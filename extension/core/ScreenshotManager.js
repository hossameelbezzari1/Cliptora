export async function captureScreenshot(message, context) {
  const {session,signal}=context

      if (message.parameters.full_page) throw Object.assign(new Error('Full-page capture is not available without DevTools access'), { code: 'unsupported_operation' })
      const tabId = context.sessions.assertTab(session); const tab = await chrome.tabs.get(tabId); context.tabs.assertAllowed(tab.url, message.allowed_hosts)
      for (const frame of (await chrome.webNavigation.getAllFrames({tabId}) || [])) context.tabs.assertAllowed(frame.url,message.allowed_hosts)
      if(signal.aborted) throw Object.assign(new Error('Cancelled'),{code:'cancelled'})
      const sensitive = await chrome.scripting.executeScript({ target: { tabId, allFrames: true }, world: 'ISOLATED', func: () => [...document.querySelectorAll('input[type="password"],[autocomplete="one-time-code"],[autocomplete="current-password"],[data-sensitive]')].some(element => { const rect = element.getBoundingClientRect(); const style = getComputedStyle(element); return rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden' && style.display !== 'none' }) })
      if (sensitive.some(row => row.result === true)) throw Object.assign(new Error('Screenshot blocked because a sensitive field is visible'), { code: 'protected_element' })
      await chrome.tabs.update(tab.id, { active: true }); const [active] = await chrome.tabs.query({windowId:tab.windowId,active:true}); if(active?.id!==tabId) throw new Error('Active tab changed'); context.tabs.assertAllowed(active.url,message.allowed_hosts); const dataUrl = await chrome.tabs.captureVisibleTab(tab.windowId, { format: message.parameters.format === 'jpeg' ? 'jpeg' : 'png', quality: message.parameters.quality })
      if (dataUrl.length > 6_000_000) throw new Error('Screenshot exceeds the result size limit')
      return { tab_id: tab.id, data_url: dataUrl }
    }
