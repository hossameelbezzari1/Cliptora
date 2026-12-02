export const PROTOCOL_VERSION = '2.0'

const schemas = {
  navigate: [['url'], ['timeout_ms']], reload: [[], ['timeout_ms']], back: [[], ['timeout_ms']], forward: [[], ['timeout_ms']],
  get_url: [[], []], get_title: [[], []], new_tab: [[], ['url', 'active', 'timeout_ms']],
  switch_tab: [[], ['tab_id', 'index']], close_tab: [[], ['tab_id']], list_tabs: [[], []], activate_tab: [[], ['tab_id']],
  click: [['target'], ['timeout_ms', 'button', 'click_count']], double_click: [['target'], ['timeout_ms']],
  fill: [['target', 'value'], ['timeout_ms']], type: [['target', 'value'], ['timeout_ms', 'delay_ms']], clear: [['target'], ['timeout_ms']],
  select: [['target', 'value'], ['timeout_ms']], check: [['target'], ['timeout_ms']], uncheck: [['target'], ['timeout_ms']],
  exists: [['target'], ['timeout_ms']], wait: [[], ['milliseconds', 'target', 'state', 'timeout_ms']],
  extract_text: [['target'], ['timeout_ms']], get_attribute: [['target', 'attribute'], ['timeout_ms']],
  find_elements: [['target'], ['limit', 'timeout_ms']], count_elements: [['target'], ['timeout_ms']],
  is_visible: [['target'], ['timeout_ms']], is_enabled: [['target'], ['timeout_ms']], scroll_into_view: [['target'], ['timeout_ms']],
  mouse_move: [[], ['target', 'x', 'y', 'steps', 'timeout_ms']], mouse_click: [[], ['target', 'x', 'y', 'button', 'timeout_ms']],
  mouse_drag: [[], ['target', 'destination', 'start_x', 'start_y', 'end_x', 'end_y', 'steps', 'timeout_ms']],
  hover: [['target'], ['timeout_ms']], press: [['key'], ['target', 'timeout_ms']],
  scroll: [[], ['target', 'pixels', 'delta_x', 'delta_y', 'timeout_ms']],
  snapshot: [[], ['max_elements', 'max_text_chars']], screenshot: [[], ['format', 'quality', 'full_page']],
  wait_for_navigation: [[], ['timeout_ms', 'url_contains']], wait_for_element: [['target'], ['timeout_ms', 'state']],
  get_visible_text: [[], ['max_chars']], download: [['url'], ['filename']], download_status: [['download_id'], []],
  cancel_download: [['download_id'], []], upload_media: [['target'], ['media_url', 'filename']],
  select_file: [['target'], ['media_url', 'filename']], remove_temporary_media: [[], ['download_id']],
  discover_accounts: [[], ['provider']], get_current_account: [[], ['provider']],
  switch_account: [['account_id'], ['provider', 'channel_id']], verify_account: [[], ['provider', 'account_id', 'channel_id']],
  get_session_status: [[], ['provider']],
}

export const COMMANDS = Object.freeze(Object.keys(schemas))

function fail(message) { const error = new Error(message); error.code = 'invalid_command'; throw error }

export function validateCommand(message) {
  if (!message || typeof message !== 'object' || Array.isArray(message)) fail('Invalid browser command')
  if (message.type !== 'browser_command' || typeof message.command_id !== 'string' || message.command_id.length > 96) fail('Invalid command envelope')
  if (message.protocol_version !== PROTOCOL_VERSION) fail('Unsupported protocol version')
  const schema = schemas[message.command]
  if (!schema) fail(`Unsupported command: ${message.command}`)
  const parameters = message.parameters
  if (!parameters || typeof parameters !== 'object' || Array.isArray(parameters)) fail('Command parameters must be an object')
  const [required, optional] = schema
  const keys = Object.keys(parameters)
  for (const key of required) if (!(key in parameters)) fail(`Missing command parameter: ${key}`)
  for (const key of keys) if (!required.includes(key) && !optional.includes(key)) fail(`Unsupported command parameter: ${key}`)
  if (JSON.stringify(message).length > 96000) fail('Command payload is too large')
  if (!Array.isArray(message.allowed_hosts) || !message.allowed_hosts.length || message.allowed_hosts.some(host => typeof host !== 'string')) fail('Missing host allowlist')
  const timeout = message.timeout_ms
  if (!Number.isInteger(timeout) || timeout < 100 || timeout > 600000) fail('Invalid command timeout')
  return { ...message, parameters: { ...parameters } }
}

export function capabilities() {
  return {
    type: 'browser_capabilities', protocol_version: PROTOCOL_VERSION,
    commands: COMMANDS, browser: navigator.userAgent,
    limitations: {
      unsupported: ['discover_accounts', 'get_current_account', 'verify_account'],
      awaiting_user_action: ['switch_account', 'upload_media', 'select_file'],
      full_page_screenshot: false,
    },
  }
}
