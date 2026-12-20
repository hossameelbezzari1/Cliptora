import { formDefault, formDefaults, isUploadType, normalizeOption, validUpload, type FormField, type FormValue } from './formTypes.ts'

type Values = Record<string, FormValue>

export function formDraftPath(projectId: number, workflowId: number | null, nodeId: string) {
  return projectId > 0 && workflowId
    ? `/workflows/${projectId}/definitions/${workflowId}/form-drafts/${encodeURIComponent(nodeId)}`
    : undefined
}

function canRemember(field: FormField) {
  return !/password|passphrase|secret|token|api[_-]?key/i.test(field.name)
}

function compatible(field: FormField, value: unknown): value is FormValue {
  if (isUploadType(field.type)) return validUpload(field.type, value)
  if (field.type === 'checkbox') return typeof value === 'boolean'
  if (field.type === 'number') return value === null || (typeof value === 'number' && Number.isFinite(value))
  if (typeof value !== 'string') return false
  return field.type !== 'select' || !value || !!field.option_source ||
    !!field.options?.some(option => normalizeOption(option).value === value)
}

export function restoreFormDraft(fields: FormField[], draft: Record<string, unknown>): Values {
  const values = formDefaults(fields)
  for (const field of fields) {
    const value = draft[field.name]
    if (canRemember(field) && compatible(field, value)) values[field.name] = value
  }
  return values
}

export function serializeFormDraft(fields: FormField[], values: Values) {
  const draft: Record<string, unknown> = {}
  for (const field of fields) {
    const value = values[field.name]
    if (!canRemember(field) || value === formDefault(field) || !compatible(field, value)) continue
    draft[field.name] = value && typeof value === 'object' ? { media_id: value.media_id } : value
  }
  return JSON.stringify({ values: draft })
}
