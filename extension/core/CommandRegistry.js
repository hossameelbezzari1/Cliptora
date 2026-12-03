import { STORAGE_SCHEMAS } from '../commands/Storage.js'
import { VARIABLE_SCHEMAS } from '../commands/Variables.js'
import { MOUSE_SCHEMAS } from '../commands/Mouse.js'
import { RECORDER_SCHEMAS } from '../commands/RecorderSchemas.js'
import { LOGIC_SCHEMAS } from '../commands/Logic.js'
import { WAIT_SCHEMAS } from '../commands/Wait.js'
import { DIAGNOSTIC_SCHEMAS } from '../commands/Diagnostics.js'
export const PROTOCOL_VERSION = '2.0'

const define = (required = [], optional = []) => [required, optional]
export const COMMAND_SCHEMAS = Object.freeze({
  ...STORAGE_SCHEMAS, ...VARIABLE_SCHEMAS, ...MOUSE_SCHEMAS, ...RECORDER_SCHEMAS, ...LOGIC_SCHEMAS, ...WAIT_SCHEMAS, ...DIAGNOSTIC_SCHEMAS,
  macro_run: define(['source'], ['inputs']),
  navigate: define(['url'], ['timeout_ms']), reload: define([], ['timeout_ms']), back: define([], ['timeout_ms']), forward: define([], ['timeout_ms']), get_url: define(), get_title: define(), wait_for_navigation: define([], ['timeout_ms', 'url_contains']),
  new_tab: define([], ['url', 'active', 'timeout_ms']), close_tab: define([], ['tab_id']), switch_tab: define([], ['tab_id', 'index']), activate_tab: define([], ['tab_id']), list_tabs: define(),
  new_window: define([], ['url', 'focused', 'incognito']), close_window: define([], ['window_id']), switch_window: define([], ['window_id', 'index']), list_windows: define(), minimize_window: define([], ['window_id']), maximize_window: define([], ['window_id']),
  click: define(['target'], ['timeout_ms', 'button', 'click_count']), double_click: define(['target'], ['timeout_ms']), right_click: define(['target'], ['timeout_ms']), fill: define(['target', 'value'], ['timeout_ms']), type: define(['target', 'value'], ['timeout_ms', 'delay_ms']), clear: define(['target'], ['timeout_ms']), select: define(['target', 'value'], ['timeout_ms']), check: define(['target'], ['timeout_ms']), uncheck: define(['target'], ['timeout_ms']), hover: define(['target'], ['timeout_ms']), focus: define(['target'], ['timeout_ms']), blur: define(['target'], ['timeout_ms']), submit: define(['target'], ['timeout_ms']), scroll_into_view: define(['target'], ['timeout_ms']), drag_and_drop: define(['target', 'destination'], ['timeout_ms']),
  exists: define(['target'], ['timeout_ms']), find_element: define(['target'], ['timeout_ms']), find_elements: define(['target'], ['limit', 'timeout_ms']), count_elements: define(['target'], ['timeout_ms']), is_visible: define(['target'], ['timeout_ms']), is_enabled: define(['target'], ['timeout_ms']), is_checked: define(['target'], ['timeout_ms']), get_attribute: define(['target', 'attribute'], ['timeout_ms']), get_text: define(['target'], ['timeout_ms']), get_element_rect: define(['target'], ['timeout_ms']), wait_for_element: define(['target'], ['timeout_ms', 'state']),
  wait: define([], ['milliseconds', 'target', 'state', 'timeout_ms']), extract_text: define(['target'], ['timeout_ms']),
  press: define(['key'], ['target', 'timeout_ms']), key_down: define(['key'], ['target', 'timeout_ms']), key_up: define(['key'], ['target', 'timeout_ms']), keyboard_shortcut: define(['keys'], ['target', 'timeout_ms']),
  snapshot: define([], ['max_elements', 'max_text_chars']), screenshot: define([], ['format', 'quality', 'full_page']), get_visible_text: define([], ['max_chars']), get_element_html: define(['target'], ['max_chars']), extract_links: define([], ['limit']), extract_images: define([], ['limit']), extract_table: define(['target'], ['limit']), get_page_dimensions: define(), get_scroll_position: define(), list_frames: define(), switch_frame: define([], ['frame_id', 'target']), switch_to_main_frame: define(),
  upload_file: define(['target', 'media_url'], ['filename']), upload_media: define(['target', 'media_url'], ['filename']), upload_multiple: define(['target', 'media_urls'], ['filenames']), select_file: define(['target', 'media_url'], ['filename']), download: define(['url'], ['filename']), download_status: define(['download_id']), wait_for_download: define(['download_id'], ['timeout_ms']), cancel_download: define(['download_id']), remove_temporary_media: define([], ['download_id']),
  cookies_list: define([], ['domain']), cookies_import: define([], ['domain']), cookies_export: define([], ['domain']), cookies_delete: define(['domain', 'name', 'confirmation_token']), cookies_clear: define(['domain', 'confirmation_token']),
  session_create: define(), session_get: define(), session_list: define(), session_select: define(['session_id']), session_status: define(), session_close: define(), session_forget: define(),
  discover_accounts: define(['profile'], ['provider']), get_current_account: define(['profile'], ['provider']), switch_account: define(['account_id', 'profile'], ['provider', 'channel_id']), verify_account: define(['profile'], ['provider', 'account_id', 'channel_id']), get_session_status: define([], ['provider', 'profile']),
})

export const COMMANDS = Object.freeze(Object.keys(COMMAND_SCHEMAS))
const TARGET_STRATEGIES = new Set(['css', 'xpath', 'text', 'label', 'placeholder', 'role', 'reference'])

function fail(message, code = 'invalid_command') { throw Object.assign(new Error(message), { code }) }
function finite(value) { return typeof value === 'number' && Number.isFinite(value) }

function validateTarget(target) {
  if (typeof target === 'string') { if (!target.trim() || target.length > 2000) fail('Invalid element target'); return }
  if (!target || typeof target !== 'object' || Array.isArray(target)) fail('Invalid element target')
  const strategy = String(target.strategy || 'css')
  if (!TARGET_STRATEGIES.has(strategy)) fail(`Unsupported selector strategy: ${strategy}`)
  if (typeof target.value !== 'string' || !target.value || target.value.length > 2000) fail('Invalid selector value')
}

export function validateCommand(message) {
  if (!message || typeof message !== 'object' || Array.isArray(message)) fail('Invalid browser command')
  if (message.type !== 'browser_command' || typeof message.command_id !== 'string' || !message.command_id || message.command_id.length > 96) fail('Invalid command envelope')
  if (message.protocol_version !== PROTOCOL_VERSION) fail('Unsupported protocol version')
  if (typeof message.session_id !== 'string' || !/^[A-Za-z0-9._:-]{1,96}$/.test(message.session_id)) fail('Invalid session_id')
  const schema = Object.hasOwn(COMMAND_SCHEMAS, message.command) ? COMMAND_SCHEMAS[message.command] : null; if (!schema) fail(`Unsupported command: ${message.command}`)
  const parameters = message.parameters
  if (!parameters || typeof parameters !== 'object' || Array.isArray(parameters)) fail('Command parameters must be an object')
  const [required, optional] = schema; const keys = Object.keys(parameters)
  for (const key of required) if (!(key in parameters)) fail(`Missing command parameter: ${key}`)
  for (const key of keys) if (!required.includes(key) && !optional.includes(key)) fail(`Unsupported command parameter: ${key}`)
  if (JSON.stringify(message).length > 96000) fail('Command payload is too large')
  if (!Array.isArray(message.allowed_hosts) || !message.allowed_hosts.length || message.allowed_hosts.length > 30 || message.allowed_hosts.some(host => typeof host !== 'string' || !/^(?:[a-z0-9-]+\.)*[a-z0-9-]+$/i.test(host))) fail('Invalid host allowlist')
  if (!Number.isInteger(message.timeout_ms) || message.timeout_ms < 100 || message.timeout_ms > 600000) fail('Invalid command timeout')
  if ('target' in parameters) validateTarget(parameters.target)
  if ('destination' in parameters) validateTarget(parameters.destination)
  if ('url' in parameters && (typeof parameters.url !== 'string' || parameters.url.length > 4000)) fail('Invalid URL')
  if (message.command === 'macro_run' && (typeof parameters.source !== 'string' || parameters.source.length > 64000 || (parameters.inputs !== undefined && (!parameters.inputs || typeof parameters.inputs !== 'object' || Array.isArray(parameters.inputs))))) fail('Invalid macro parameters')
  if (message.command !== 'set_variable' && 'value' in parameters && !['string', 'number', 'boolean'].includes(typeof parameters.value)) fail('Invalid value')
  for (const key of ['tab_id', 'window_id', 'frame_id', 'download_id', 'index', 'limit', 'timeout_ms', 'delay_ms', 'quality']) if (key in parameters && !Number.isInteger(parameters[key])) fail(`Invalid integer parameter: ${key}`)
  for (const key of ['x', 'y', 'start_x', 'start_y', 'end_x', 'end_y', 'delta_x', 'delta_y', 'pixels']) if (key in parameters && !finite(parameters[key])) fail(`Invalid numeric parameter: ${key}`)
  if ('keys' in parameters && (!Array.isArray(parameters.keys) || !parameters.keys.length || parameters.keys.length > 5 || parameters.keys.some(key => typeof key !== 'string'))) fail('Invalid keyboard shortcut')
  return { ...message, parameters: { ...parameters } }
}

export function capabilities() {
  return {
    type: 'browser_capabilities', protocol_version: PROTOCOL_VERSION, commands: COMMANDS,
    command_schemas: COMMAND_SCHEMAS, browser: navigator.userAgent,
    input_mode: 'synthetic_dom_events', session_isolation: 'logical_tabs_shared_profile',
    limitations: { full_page_screenshot: false, native_input: false, isolated_profiles: false, cookie_values_remote: false },
  }
}
