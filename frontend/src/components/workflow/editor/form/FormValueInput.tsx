import { ChevronDown } from 'lucide-react'

import {
  inputClass,
  normalizeOption,
  type FormField,
  type FormValue,
} from './formTypes'

type Props = {
  field: FormField
  value: FormValue | undefined
  onChange: (value: FormValue) => void
  disabled?: boolean
  placeholder?: string
}

export function FormValueInput({
  field,
  value,
  onChange,
  disabled = false,
  placeholder,
}: Props) {

  if (field.type === 'video' || field.type === 'image') {
    return (
      <div className={`${inputClass} text-slate-400`}>
        Files are uploaded when the workflow form is submitted.
      </div>
    )
  }

  if (field.type === 'checkbox') {
    return (
      <label className="
        flex min-h-9 cursor-pointer
        items-center gap-2 rounded-lg
        border border-slate-200 px-3
        text-xs text-slate-600
        dark:border-slate-700
        dark:text-slate-300
      ">
        <input
          type="checkbox"
          checked={value === true}
          disabled={disabled}
          onChange={event =>
            onChange(event.target.checked)
          }
          className="size-4 accent-violet-600"
        />

        {field.placeholder || 'Checked'}
      </label>
    )
  }

  if (field.type === 'select') {
    return (
      <div className="relative">
        <select
          value={String(value ?? '')}
          disabled={disabled}
          onChange={event =>
            onChange(event.target.value || null)
          }
          className={`
            ${inputClass}
            appearance-none pr-9
          `}
        >
          <option value="">
            Select an option
          </option>

          {(field.options ?? []).map(
            (raw, index) => {

              const option =
                normalizeOption(raw)

              return (
                <option
                  key={index}
                  value={option.value}
                >
                  {option.label}
                </option>
              )
            },
          )}
        </select>

        <ChevronDown
          size={14}
          className="
            pointer-events-none absolute
            right-3 top-1/2
            -translate-y-1/2
            text-slate-400
          "
        />
      </div>
    )
  }

  if (field.type === 'textarea') {
    return (
      <textarea
        rows={3}
        value={String(value ?? '')}
        disabled={disabled}
        placeholder={
          placeholder ?? field.placeholder
        }
        onChange={event =>
          onChange(event.target.value)
        }
        className={`
          ${inputClass}
          resize-y
        `}
      />
    )
  }

  return (
    <input
      type={field.type}
      step={
        field.type === 'number'
          ? 'any'
          : undefined
      }
      value={String(value ?? '')}
      disabled={disabled}
      placeholder={
        placeholder ?? field.placeholder
      }
      onChange={event => {
        const raw = event.target.value

        if (field.type === 'number') {
          onChange(
            raw === ''
              ? null
              : event.target.valueAsNumber,
          )

          return
        }

        onChange(raw)
      }}
      className={inputClass}
    />
  )
}
