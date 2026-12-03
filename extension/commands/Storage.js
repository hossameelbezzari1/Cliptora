// Browser storage commands. Values are restricted to the macro-owned namespace.
export const STORAGE_SCHEMAS = Object.freeze({
  storage_metadata: [[], ['kind']],
  storage_count: [['kind'], []],
  storage_has_key: [['kind','key'], []],
  storage_usage: [[], []],
  storage_keys: [['kind'], []],
  storage_get: [['kind','key'], []],
  storage_set: [['kind','key','value'], []],
  storage_delete: [['kind','key'], []],
  storage_clear: [['kind','confirmation_token'], []],
})
export const STORAGE_COMMANDS = new Set(Object.keys(STORAGE_SCHEMAS))
export const STORAGE_MACRO_COMMANDS = new Set([...STORAGE_COMMANDS].filter(name => name !== 'storage_clear'))
