import { DynamicField, formFieldSchema, normalizeFormFieldValue } from '../WorkflowNodeFields'
import { isUploadType, type FormField, type FormValue } from './formTypes'

type Props = {
  field: FormField
  value: FormValue | undefined
  onChange: (value: FormValue) => void
  disabled?: boolean
  placeholder?: string
}

export function FormValueInput({ field, value, onChange, disabled = false, placeholder }: Props) {
  if (isUploadType(field.type)) return <p className="text-xs text-slate-400">Choose a file in the workflow form.</p>
  return <DynamicField name={field.name} schema={{ ...formFieldSchema(field), title: 'Default Value', disabled, placeholder: placeholder ?? field.placeholder }} value={value} onChange={next => onChange(normalizeFormFieldValue(field, next))} />
}
