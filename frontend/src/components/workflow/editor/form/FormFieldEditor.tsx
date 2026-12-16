import {
  ArrowDown,
  ArrowUp,
  ChevronDown,
  ChevronRight,
  Copy,
  GripVertical,
  Plus,
  Trash2,
} from 'lucide-react'

import { FormValueInput } from './FormValueInput'

import {
  FIELD_TYPES,
  buttonClass,
  inputClass,
  labelClass,
  normalizeOption,
  type FormField,
  type FormFieldType,
} from './formTypes'

type Props = {
  field: FormField
  index: number
  count: number
  expanded: boolean
  error?: string
  onToggle: () => void
  onChange: (field: FormField) => void
  onMove: (direction: number) => void
  onDuplicate: () => void
  onRemove: () => void
}

export function FormFieldEditor({
  field,
  index,
  count,
  expanded,
  error,
  onToggle,
  onChange,
  onMove,
  onDuplicate,
  onRemove,
}: Props) {

  const update = (
    changes: Partial<FormField>,
  ) => onChange({
    ...field,
    ...changes,
  })

  const setType = (
    type: FormFieldType,
  ) => {
    onChange({
      ...field,
      type,
      default: type === 'checkbox'
        ? false
        : null,
      options: type === 'select'
        ? ['Option 1']
        : undefined,
    })
  }

  return (
    <section className={`
      overflow-hidden rounded-xl border
      bg-white transition
      dark:bg-[#20242c]
      ${
        error
          ? 'border-red-300 dark:border-red-800'
          : expanded
            ? 'border-violet-400/60'
            : 'border-slate-200 dark:border-slate-700'
      }
    `}>

      <div className="
        flex min-w-0 items-center gap-2 p-3
      ">

        <GripVertical
          size={15}
          className="shrink-0 text-slate-400"
        />

        <button
          type="button"
          onClick={onToggle}
          aria-expanded={expanded}
          className="
            flex min-w-0 flex-1
            items-center gap-2 text-left
          "
        >

          <span className="
            min-w-0 flex-1
          ">
            <span className="
              block truncate text-[13px]
              font-semibold text-slate-800
              dark:text-slate-100
            ">
              {field.label || 'Untitled field'}

              {field.required && (
                <span className="ml-1 text-red-500">
                  *
                </span>
              )}
            </span>

            <span className="
              block truncate text-[11px]
              text-slate-400
            ">
              {field.name} ? {field.type}
            </span>
          </span>

          {expanded
            ? <ChevronDown size={15} />
            : <ChevronRight size={15} />
          }

        </button>
      </div>

      {error && (
        <p className="
          px-3 pb-2 text-[11px]
          text-red-500
        ">
          {error}
        </p>
      )}

      {expanded && (
        <div className="
          space-y-3 border-t border-slate-100
          p-3 dark:border-slate-700
        ">

          <label className="block space-y-1.5">
            <span className={labelClass}>
              Field Name
            </span>

            <input
              value={field.name}
              maxLength={64}
              onChange={event =>
                update({
                  name: event.target.value,
                })
              }
              className={inputClass}
            />

            <span className="
              block text-[10px]
              text-slate-400
            ">
              Used in workflow expressions.
            </span>
          </label>

          <label className="block space-y-1.5">
            <span className={labelClass}>
              Label
            </span>

            <input
              value={field.label}
              onChange={event =>
                update({
                  label: event.target.value,
                })
              }
              className={inputClass}
            />
          </label>

          <label className="block space-y-1.5">
            <span className={labelClass}>
              Field Type
            </span>

            <select
              value={field.type}
              onChange={event =>
                setType(
                  event.target.value as FormFieldType
                )
              }
              className={inputClass}
            >
              {FIELD_TYPES.map(type => (
                <option key={type} value={type}>
                  {type.charAt(0).toUpperCase() +
                    type.slice(1)}
                </option>
              ))}
            </select>
          </label>

          {[
            'text',
            'textarea',
            'number',
            'email',
            'url',
          ].includes(field.type) && (

            <label className="block space-y-1.5">
              <span className={labelClass}>
                Placeholder
              </span>

              <input
                value={field.placeholder ?? ''}
                onChange={event =>
                  update({
                    placeholder: event.target.value,
                  })
                }
                className={inputClass}
              />
            </label>
          )}

          {field.type === 'select' && (
            <div className="space-y-2">

              <span className={labelClass}>
                Options
              </span>

              {(field.options ?? []).map(
                (raw, optionIndex) => {

                  const option =
                    normalizeOption(raw)

                  return (
                    <div
                      key={optionIndex}
                      className="
                        flex items-center gap-2
                      "
                    >

                      <input
                        value={option.label}
                        placeholder="Option label"
                        onChange={event => {
                          const next =
                            [...(field.options ?? [])]

                          const value =
                            event.target.value

                          next[optionIndex] = value

                          update({
                            options: next,
                            default:
                              field.default ===
                              option.value
                                ? value
                                : field.default,
                          })
                        }}
                        className={inputClass}
                      />

                      <button
                        type="button"
                        title="Remove option"
                        aria-label="Remove option"
                        className="
                          grid size-8 shrink-0
                          place-items-center
                          rounded-lg text-slate-400
                          hover:bg-red-50
                          hover:text-red-500
                          dark:hover:bg-red-950/30
                        "
                        onClick={() =>
                          update({
                            options: (
                              field.options ?? []
                            ).filter(
                              (_, i) =>
                                i !== optionIndex,
                            ),
                            default:
                              field.default ===
                              option.value
                                ? null
                                : field.default,
                          })
                        }
                      >
                        <Trash2 size={14} />
                      </button>
                    </div>
                  )
                },
              )}

              <button
                type="button"
                className={`
                  ${buttonClass}
                  w-full
                `}
                onClick={() =>
                  update({
                    options: [
                      ...(field.options ?? []),
                      '',
                    ],
                  })
                }
              >
                <Plus size={14} />
                Add Option
              </button>
            </div>
          )}

          {!['video', 'image'].includes(field.type) && <div className="space-y-1.5">
            <span className={labelClass}>
              Default Value
            </span>

            <FormValueInput
              field={field}
              value={field.default}
              placeholder="Optional"
              onChange={value =>
                update({
                  default: value,
                })
              }
            />
          </div>}

          <label className="
            flex cursor-pointer
            items-center justify-between
            rounded-lg bg-slate-50 p-3
            dark:bg-slate-800/50
          ">
            <span className={labelClass}>
              Required field
            </span>

            <input
              type="checkbox"
              checked={field.required === true}
              onChange={event =>
                update({
                  required: event.target.checked,
                })
              }
              className="size-4 accent-violet-600"
            />
          </label>

          <div className="
            flex flex-wrap items-center gap-1.5
            border-t border-slate-100 pt-3
            dark:border-slate-700
          ">

            <button
              type="button"
              className={buttonClass}
              title="Move up"
              disabled={index === 0}
              onClick={() => onMove(-1)}
            >
              <ArrowUp size={14} />
            </button>

            <button
              type="button"
              className={buttonClass}
              title="Move down"
              disabled={index === count - 1}
              onClick={() => onMove(1)}
            >
              <ArrowDown size={14} />
            </button>

            <span className="flex-1" />

            <button
              type="button"
              className={buttonClass}
              onClick={onDuplicate}
            >
              <Copy size={13} />
              Duplicate
            </button>

            <button
              type="button"
              className="
                inline-flex h-8 items-center gap-1.5
                rounded-lg px-2 text-xs text-red-500
                hover:bg-red-50
                dark:hover:bg-red-950/30
              "
              onClick={onRemove}
            >
              <Trash2 size={13} />
              Remove
            </button>
          </div>

        </div>
      )}
    </section>
  )
}
