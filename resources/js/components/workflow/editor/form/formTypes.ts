import { matchesSchemaCondition } from '../workflowSchemaEngine.ts'
import { parseTags } from '../../../ui/tags.ts'

export const FIELD_TYPES = [
  'text',
  'textarea',
  'number',
  'email',
  'url',
  'date',
  'tags',
  'select',
  'checkbox',
  'video',
  'image',
  'file',
] as const

export type FormFieldType =
  typeof FIELD_TYPES[number]

export type FormValue =
  string | number | boolean | null | UploadedFormMedia

export type UploadedFormMedia = {
  media_id: number
  name: string
  kind: 'video' | 'image' | 'file'
  mime: string
  size_bytes: number
}

export function isUploadType(kind: FormFieldType): kind is UploadedFormMedia['kind'] {
  return kind === 'video' || kind === 'image' || kind === 'file'
}

export function validUpload(kind: UploadedFormMedia['kind'], value: unknown): value is UploadedFormMedia {
  const item = value as Partial<UploadedFormMedia> | undefined
  return item?.kind === kind && typeof item.name === 'string' && typeof item.mime === 'string' &&
    Number.isSafeInteger(item.media_id) && Number(item.media_id) > 0 &&
    Number.isSafeInteger(item.size_bytes) && Number(item.size_bytes) > 0
}

export type FormOption =
  string | {
    label: string
    value: string
  }

export type FormOptionFilter = { column: string; operator: 'eq' | 'ne' | 'contains'; value: string }
export type FormOptionSource = 'youtube_pickle_accounts' | {
  type: 'database'
  table: string
  label_column: string
  value_column: string
  filters?: FormOptionFilter[]
}
export type FormOptionCatalog = Record<string, { label: string; columns: string[] }>

export type FormField = {
  name: string
  label: string
  type: FormFieldType
  required: boolean
  widget?: 'toggle' | 'checkbox'
  boolean_align?: 'left' | 'right'
  description?: string
  placeholder?: string
  default?: FormValue
  options?: FormOption[]
  option_source?: FormOptionSource
  disabled_if?: Record<string, boolean> | null
}

type StoredField = Omit<FormField, 'type'> & { type: FormFieldType | 'toggle' }

export function readFields(
  value: unknown,
): FormField[] {
  if (!Array.isArray(value)) {
    return []
  }

  const fields = value.filter(
    (item): item is StoredField =>
      Boolean(
        item &&
        typeof item === 'object' &&
        typeof item.name === 'string'
      )
  )

  // Older saved forms predate the tag widget and configurable dependencies.
  const hasTelegramToggle = fields.some(field =>
    field.name === 'notify_telegram' && ['checkbox', 'toggle'].includes(field.type))
  return fields.map((stored): FormField => {
    const field: FormField = stored.type === 'toggle'
      ? { ...stored, type: 'checkbox', widget: 'toggle' }
      : { ...stored, type: stored.type }
    if (field.name === 'account_name' && field.label === 'YouTube Account' && field.type === 'text' && !field.option_source) {
      return { ...field, type: 'select', option_source: 'youtube_pickle_accounts' }
    }
    if ((field.name === 'hashtags' || field.name === 'tags') && field.type === 'text') {
      return { ...field, type: 'tags' }
    }
    if (hasTelegramToggle && field.name === 'telegram_chat_id' && field.disabled_if === undefined) {
      return { ...field, disabled_if: { notify_telegram: false } }
    }
    return field
  })
}

export function formDefault(field: FormField): FormValue {
  return field.default ?? (field.type === 'checkbox' ? false
    : field.type === 'number' || isUploadType(field.type) ? null : '')
}

export function formDefaults(fields: FormField[]): Record<string, FormValue> {
  return Object.fromEntries(fields.map(field => [field.name, formDefault(field)]))
}

export function formSubmissionValues(fields: FormField[], values: Record<string, FormValue>) {
  const result = formDefaults(fields)
  for (const field of fields) {
    const value = values[field.name]
    if (value !== undefined) result[field.name] = value
    if (field.type === 'tags') result[field.name] = parseTags(String(result[field.name] ?? '')).join(', ')
    // A saved dynamic option may no longer be available when the form reopens.
    if (field.option_source && !field.options?.some(option => normalizeOption(option).value === result[field.name])) {
      result[field.name] = ''
    }
  }
  return result
}

export function disabledFormFields(fields: FormField[], values: Record<string, FormValue>) {
  const scope = { ...formDefaults(fields), ...values }
  const byName = new Map(fields.map(field => [field.name, field]))
  const disabled = new Set<string>()
  for (const field of fields) {
    const visited = new Set<string>()
    let current: FormField | undefined = field
    while (current?.disabled_if) {
      const [parent] = Object.keys(current.disabled_if)
      if (visited.has(parent) || matchesSchemaCondition(current.disabled_if, scope)) {
        disabled.add(field.name)
        break
      }
      visited.add(parent)
      current = byName.get(parent)
    }
  }
  return disabled
}

export function updateFormField(fields: FormField[], index: number, next?: FormField) {
  const previous = fields[index]
  return fields.flatMap((field, i) => {
    if (i === index) return next ? [next] : []
    const condition = field.disabled_if
    if (!condition || !Object.hasOwn(condition, previous.name)) return [field]
    const disabled_if = next?.type === 'checkbox' ? { [next.name]: condition[previous.name] } : null
    return [{ ...field, disabled_if }]
  })
}

export function readValues(
  value: unknown,
): Record<string, FormValue> {
  if (
    !value ||
    typeof value !== 'object' ||
    Array.isArray(value)
  ) {
    return {}
  }

  return value as Record<string, FormValue>
}

export function normalizeOption(
  option: FormOption,
) {
  return typeof option === 'string'
    ? {
        label: option,
        value: option,
      }
    : option
}

export function uniqueName(
  fields: FormField[],
  base = 'field',
) {
  const used = new Set(
    fields.map(field => field.name)
  )

  let name = base
  let index = 2

  while (used.has(name)) {
    name = `${base}_${index++}`
  }

  return name
}

export function createField(
  fields: FormField[],
): FormField {
  return {
    name: uniqueName(fields, 'field'),
    label: 'New Field',
    type: 'text',
    required: false,
    placeholder: '',
    default: null,
  }
}

export function fieldError(
  field: FormField,
  fields: FormField[],
): string {
  if (
    !/^[A-Za-z][A-Za-z0-9_]{0,63}$/.test(
      field.name,
    )
  ) {
    return 'Use a valid field identifier.'
  }

  if (
    fields.filter(
      item => item.name === field.name,
    ).length > 1
  ) {
    return 'This field name is already used.'
  }

  const seen = new Set([field.name])
  let condition = field.disabled_if
  while (condition) {
    const [name] = Object.keys(condition)
    if (seen.has(name)) return 'Fields cannot depend on each other in a loop.'
    seen.add(name)
    const parent = fields.find(item => item.name === name && item.type === 'checkbox')
    if (!parent) return 'Choose a toggle or checkbox to control this field.'
    condition = parent.disabled_if
  }

  if (
    field.type === 'select' &&
    !field.option_source && !(field.options ?? []).length
  ) {
    return 'Add at least one option.'
  }

  if (field.type === 'select' && typeof field.option_source === 'object') {
    const source = field.option_source
    if (!source.table || !source.label_column || !source.value_column) return 'Select a table and both columns.'
    if ((source.filters ?? []).some(filter => !filter.column)) return 'Select a column for every filter.'
  }

  if (field.type === 'select' && !field.option_source) {
    const values = (field.options ?? [])
      .map(normalizeOption)
      .map(option => option.value)

    if (values.some(value => !value.trim())) {
      return 'Option values cannot be empty.'
    }

    if (new Set(values).size !== values.length) {
      return 'Option values must be unique.'
    }

    if (
      field.default !== null &&
      field.default !== undefined &&
      field.default !== '' &&
      !values.includes(String(field.default))
    ) {
      return 'Default value must match an option.'
    }
  }

  return ''
}

export function validateFormValue(
  field: FormField,
  value: FormValue | undefined,
): string {
  const label = field.label || field.name
  const empty = value == null || (typeof value === 'string' && !value.trim())
  if (field.required && (empty || (field.type === 'checkbox' && value !== true))) return `${label} is required.`
  if (empty) return ''
  if (isUploadType(field.type) && !validUpload(field.type, value)) return `Upload a valid file for ${label}.`
  if (field.type === 'number' && (typeof value !== 'number' || !Number.isFinite(value))) return `${label} must be a valid number.`
  if (field.type === 'tags' && (typeof value !== 'string' || value.length > 20000)) return `${label} must be a valid tag list.`
  if (field.type === 'date' && (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value) || Number.isNaN(Date.parse(`${value}T00:00:00Z`)) || new Date(`${value}T00:00:00Z`).toISOString().slice(0, 10) !== value)) return `${label} must be a valid date.`
  if (field.type === 'select' && !(field.options ?? []).some(option => normalizeOption(option).value === value)) return `${label} must be a valid option.`
  if (field.type === 'email' && !/^[^\s@]+@[^\s@]+$/.test(String(value))) return `${label} must be a valid email.`
  if (field.type === 'url') {
    try { new URL(String(value)) } catch { return `${label} must be a valid URL.` }
  }
  if (field.type === 'textarea' && String(value).length > 20000) return `${label} exceeds 20000 characters.`
  return ''
}

export const inputClass = `
  min-h-9 w-full min-w-0
  rounded-lg border border-slate-200
  bg-white px-3 py-2
  text-[13px] text-slate-800
  outline-none transition
  placeholder:text-slate-400
  focus:border-violet-500
  focus:ring-2 focus:ring-violet-500/10
  disabled:opacity-50
  dark:border-slate-700
  dark:bg-[#20242c]
  dark:text-slate-100
`

export const buttonClass = `
  inline-flex min-h-8 items-center
  justify-center gap-1.5 rounded-lg
  border border-slate-200 px-2.5
  text-xs font-medium text-slate-600
  transition hover:bg-slate-100
  disabled:cursor-not-allowed
  disabled:opacity-30
  dark:border-slate-700
  dark:text-slate-300
  dark:hover:bg-slate-800
`

export const labelClass = `
  block text-[12px] font-medium
  text-slate-700 dark:text-slate-300
`
