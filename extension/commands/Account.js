export const ACCOUNT_COMMANDS = new Set(['discover_accounts', 'get_current_account', 'switch_account', 'verify_account', 'get_session_status'])

export async function executeAccount(command, parameters, context) {
  if (command === 'get_session_status') {
    const tab = Number.isInteger(context.tabId) ? await chrome.tabs.get(context.tabId) : null
    return { status: tab ? 'browser_available' : 'no_active_tab', provider: parameters.provider || null, url: tab?.url || null }
  }
  throw Object.assign(new Error('Account discovery and switching require backend-supplied platform selectors; this generic agent will not guess them'), { code: command === 'switch_account' ? 'awaiting_user_action' : 'unsupported_operation' })
}
