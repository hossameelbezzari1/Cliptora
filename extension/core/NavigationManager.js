export async function waitForNavigation(message, context) {
  const {session,signal}=context

      const deadline = Date.now() + Number(message.parameters.timeout_ms || message.timeout_ms)
      const tabId = context.sessions.assertTab(session)
      while (Date.now() < deadline) { if (signal.aborted) throw Object.assign(new Error('Cancelled'), {code:'cancelled'}); const tab = await chrome.tabs.get(tabId); context.tabs.assertAllowed(tab.url, message.allowed_hosts); if (tab.status === 'complete' && (!message.parameters.url_contains || String(tab.url).includes(message.parameters.url_contains))) return { tab_id: tab.id, url: tab.url || '' }; await new Promise(r => setTimeout(r, 150)) }
      throw Object.assign(new Error('Navigation wait timed out'), { code: 'timeout' })
    }
