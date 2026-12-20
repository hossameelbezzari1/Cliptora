export type WorkflowWidgetKind =
  | 'array'
  | 'boolean'
  | 'browser_account'
  | 'browser_channel'
  | 'browser_connection'
  | 'credential'
  | 'json'
  | 'media_upload'
  | 'messages'
  | 'model'
  | 'number'
  | 'object'
  | 'select'
  | 'tags'
  | 'text'
  | 'textarea'
  | 'upstream'

export type WidgetSchema = {
  type?: string
  widget?: string
  enum?: unknown[]
  options?: unknown[]
}

type WidgetDefinition = {
  kind: WorkflowWidgetKind
  aliases?: readonly string[]
}

const definitions: readonly WidgetDefinition[] = [
  { kind: 'array', aliases: ['array', 'collection', 'list'] },
  { kind: 'boolean', aliases: ['boolean', 'checkbox', 'switch', 'toggle'] },
  { kind: 'browser_account' },
  { kind: 'browser_channel' },
  { kind: 'browser_connection' },
  { kind: 'credential' },
  { kind: 'json', aliases: ['code', 'json_editor'] },
  { kind: 'media_upload' },
  { kind: 'messages', aliases: ['message_list'] },
  { kind: 'model', aliases: ['model_select'] },
  { kind: 'number', aliases: ['integer', 'range', 'slider'] },
  { kind: 'object', aliases: ['dictionary', 'key_value'] },
  { kind: 'select', aliases: ['dropdown', 'radio', 'multi_select'] },
  { kind: 'tags', aliases: ['tag_input'] },
  { kind: 'text', aliases: ['date', 'email', 'password', 'time', 'url'] },
  { kind: 'textarea', aliases: ['multiline'] },
  { kind: 'upstream', aliases: ['input_selector', 'node_output'] },
]

const registry = new Map<string, WorkflowWidgetKind>()

for (const definition of definitions) {
  registry.set(definition.kind, definition.kind)

  for (const alias of definition.aliases ?? []) {
    registry.set(alias, definition.kind)
  }
}

export function registerWorkflowWidget(
  name: string,
  kind: WorkflowWidgetKind,
): void {
  const normalized = name.trim().toLowerCase()

  if (!normalized) {
    throw new Error('Widget name cannot be empty')
  }

  registry.set(normalized, kind)
}

export function registeredWorkflowWidgets(): string[] {
  return [...registry.keys()].sort()
}

export function resolveWorkflowWidget(
  schema: WidgetSchema | undefined,
  value?: unknown,
): WorkflowWidgetKind {
  const requested = schema?.widget?.trim().toLowerCase()

  if (requested && registry.has(requested)) {
    return registry.get(requested) as WorkflowWidgetKind
  }

  if (schema?.enum?.length || schema?.options?.length) return 'select'

  const type = schema?.type?.toLowerCase()

  if (type && registry.has(type)) {
    return registry.get(type) as WorkflowWidgetKind
  }

  if (Array.isArray(value)) return 'array'
  if (value !== null && typeof value === 'object') return 'object'
  if (typeof value === 'boolean') return 'boolean'
  if (typeof value === 'number') return 'number'

  return 'text'
}

/** Boolean aliases share one control; retain the requested presentation. */
export function resolveBooleanWidget(widget?: string): 'checkbox' | 'toggle' {
  return widget?.trim().toLowerCase() === 'checkbox' ? 'checkbox' : 'toggle'
}
