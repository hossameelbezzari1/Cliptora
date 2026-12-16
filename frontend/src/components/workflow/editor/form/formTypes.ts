export const FIELD_TYPES = [
  'text',
  'textarea',
  'number',
  'email',
  'url',
  'date',
  'select',
  'checkbox',
  'video',
  'image',
] as const

export type FormFieldType =
  typeof FIELD_TYPES[number]

export type FormValue =
  string | number | boolean | null | UploadedFormMedia

export type UploadedFormMedia = {
  media_id: number
  name: string
  kind: 'video' | 'image'
  mime: string
  size_bytes: number
}

export type FormOption =
  string | {
    label: string
    value: string
  }

export type FormField = {
  name: string
  label: string
  type: FormFieldType
  required: boolean
  placeholder?: string
  default?: FormValue
  options?: FormOption[]
}

export function readFields(
  value: unknown,
): FormField[] {
  if (!Array.isArray(value)) {
    return []
  }

  return value.filter(
    (item): item is FormField =>
      Boolean(
        item &&
        typeof item === 'object' &&
        typeof item.name === 'string'
      )
  )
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

  if (
    field.type === 'select' &&
    !(field.options ?? []).length
  ) {
    return 'Add at least one option.'
  }

  if (field.type === 'select') {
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
  if (field.type === 'number' && (typeof value !== 'number' || !Number.isFinite(value))) return `${label} must be a valid number.`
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
