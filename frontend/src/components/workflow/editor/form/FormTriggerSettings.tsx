import { useState } from 'react'

import {
  AlertCircle,
  ClipboardList,
  Eye,
  FlaskConical,
  List,
  Play,
  Plus,
  Settings2,
} from 'lucide-react'

import type {
  WorkflowNodeParametersProps,
} from '../../nodeTypes'

import { FormFieldEditor } from './FormFieldEditor'
import { FormValueInput } from './FormValueInput'

import {
  buttonClass,
  createField,
  fieldError,
  inputClass,
  labelClass,
  readFields,
  readValues,
  uniqueName,
  type FormField,
  type FormValue,
} from './formTypes'

type Tab =
  | 'general'
  | 'fields'
  | 'testing'
  | 'preview'

const tabs = [
  {
    id: 'general',
    label: 'General',
    Icon: Settings2,
  },
  {
    id: 'fields',
    label: 'Fields',
    Icon: List,
  },
  {
    id: 'testing',
    label: 'Testing',
    Icon: FlaskConical,
  },
  {
    id: 'preview',
    label: 'Preview',
    Icon: Eye,
  },
] as const

export function FormTriggerSettings({
  node,
  onChange,
}: WorkflowNodeParametersProps) {

  const settings = node.settings

  const fields = readFields(settings.fields)

  const testValues = readValues(
    settings.test_values,
  )

  const [tab, setTab] =
    useState<Tab>('fields')

  const [expanded, setExpanded] =
    useState<number | null>(0)

  const [previewValues, setPreviewValues] =
    useState<Record<string, FormValue>>({})

  const errors = fields.map(
    field => fieldError(field, fields),
  )

  const errorCount =
    errors.filter(Boolean).length

  const title = String(
    settings.form_title ?? 'New Form'
  )

  const description = String(
    settings.form_description ?? ''
  )

  const submitLabel = String(
    settings.submit_label ?? 'Submit'
  )

  const successMessage = String(
    settings.success_message ??
      'Form submitted successfully.',
  )

  const enabled =
    settings.enabled !== false

  const testMode =
    settings.test_mode === true

  const setFields = (
    next: FormField[],
  ) => onChange('fields', next)

  function updateField(
    index: number,
    next: FormField,
  ) {

    const previous = fields[index]

    setFields(
      fields.map(
        (field, i) =>
          i === index ? next : field,
      ),
    )

    if (
      previous.name !== next.name ||
      previous.type !== next.type
    ) {

      const values = { ...testValues }

      delete values[previous.name]

      onChange('test_values', values)

      setPreviewValues({})
    }
  }

  function removeField(index: number) {

    const field = fields[index]

    setFields(
      fields.filter(
        (_, i) => i !== index,
      ),
    )

    if (field) {
      const values = { ...testValues }

      delete values[field.name]

      onChange('test_values', values)
    }

    setExpanded(null)
    setPreviewValues({})
  }

  function addField() {
    if (fields.length >= 100) return

    setFields([
      ...fields,
      createField(fields),
    ])

    setExpanded(fields.length)
  }

  function duplicateField(index: number) {
    if (fields.length >= 100) return

    const source = fields[index]

    const duplicated = {
      ...structuredClone(source),
      name: uniqueName(
        fields,
        source.name.slice(0, 45) + '_copy',
      ),
      label: `${source.label} (copy)`,
    }

    const next = [...fields]

    next.splice(index + 1, 0, duplicated)

    setFields(next)
    setExpanded(index + 1)
  }

  function moveField(
    index: number,
    direction: number,
  ) {

    const destination = index + direction

    if (
      destination < 0 ||
      destination >= fields.length
    ) return

    const next = [...fields]

    const [field] = next.splice(index, 1)

    next.splice(destination, 0, field)

    setFields(next)
    setExpanded(destination)
  }

  const switchTab = (next: Tab) => {
    if (next === 'preview') {
      setPreviewValues(
        Object.fromEntries(
          fields.map(field => [
            field.name,
            field.default ??
              (
                field.type === 'checkbox'
                  ? false
                  : null
              ),
          ]),
        ),
      )
    }

    setTab(next)
  }

  return (
    <div className="
      min-w-0 space-y-4
      text-slate-800
      dark:text-slate-100
    ">

      {/* Header */}

      <div className="
        flex min-w-0 items-center gap-3
      ">

        <div className="
          grid size-10 shrink-0
          place-items-center rounded-xl
          bg-amber-100 text-amber-600
          dark:bg-amber-500/10
          dark:text-amber-400
        ">
          <ClipboardList size={21} />
        </div>

        <div className="min-w-0 flex-1">
          <h3 className="
            text-sm font-semibold
          ">
            Form Trigger
          </h3>

          <p className="
            text-[11px] text-slate-400
          ">
            Configure your workflow form
          </p>
        </div>

        <button
          type="button"
          role="switch"
          aria-label="Enable form trigger"
          aria-checked={enabled}
          onClick={() =>
            onChange('enabled', !enabled)
          }
          className={`
            relative h-5 w-9 shrink-0
            rounded-full transition-colors
            ${
              enabled
                ? 'bg-violet-600'
                : 'bg-slate-300 dark:bg-slate-700'
            }
          `}
        >
          <span className={`
            absolute top-0.5 size-4
            rounded-full bg-white shadow-sm
            transition-transform
            ${
              enabled
                ? 'translate-x-[18px]'
                : 'translate-x-0.5'
            }
            left-0
          `} />
        </button>
      </div>

      {/* Navigation */}

      <div className="
        grid grid-cols-4 gap-1 rounded-xl
        bg-slate-100 p-1
        dark:bg-slate-800/60
      ">
        {tabs.map(({ id, label, Icon }) => (
          <button
            key={id}
            type="button"
            onClick={() => switchTab(id)}
            aria-pressed={tab === id}
            className={`
              flex min-w-0 flex-col
              items-center justify-center
              gap-1 rounded-lg px-1 py-2
              text-[11px] font-medium
              transition
              ${
                tab === id
                  ? 'bg-white text-violet-600 shadow-sm dark:bg-slate-700 dark:text-violet-300'
                  : 'text-slate-500 hover:text-slate-800 dark:text-slate-400'
              }
            `}
          >
            <Icon size={15} />
            {label}
          </button>
        ))}
      </div>

      {errorCount > 0 && (
        <div className="
          flex items-start gap-2 rounded-lg
          border border-red-200 bg-red-50 p-3
          text-xs text-red-600
          dark:border-red-900
          dark:bg-red-950/20
          dark:text-red-300
        ">
          <AlertCircle
            size={15}
            className="shrink-0"
          />

          {errorCount} field configuration
          error(s). Review the Fields tab.
        </div>
      )}

      {/* General */}

      {tab === 'general' && (
        <div className="space-y-4">

          <label className="block space-y-1.5">
            <span className={labelClass}>
              Form Title
            </span>

            <input
              value={title}
              onChange={event =>
                onChange(
                  'form_title',
                  event.target.value,
                )
              }
              className={inputClass}
            />
          </label>

          <label className="block space-y-1.5">
            <span className={labelClass}>
              Description
            </span>

            <textarea
              rows={3}
              value={description}
              onChange={event =>
                onChange(
                  'form_description',
                  event.target.value,
                )
              }
              className={`
                ${inputClass}
                resize-y
              `}
            />
          </label>

          <label className="block space-y-1.5">
            <span className={labelClass}>
              Submit Button
            </span>

            <input
              value={submitLabel}
              onChange={event =>
                onChange(
                  'submit_label',
                  event.target.value,
                )
              }
              className={inputClass}
            />
          </label>

          <label className="block space-y-1.5">
            <span className={labelClass}>
              Success Message
            </span>

            <textarea
              rows={3}
              value={successMessage}
              onChange={event =>
                onChange(
                  'success_message',
                  event.target.value,
                )
              }
              className={`
                ${inputClass}
                resize-y
              `}
            />
          </label>
        </div>
      )}

      {/* Fields */}

      {tab === 'fields' && (
        <div className="space-y-3">

          <div className="
            flex items-center justify-between
          ">
            <span className="
              text-xs font-semibold
            ">
              Form Fields
            </span>

            <span className="
              text-[11px] text-slate-400
            ">
              {fields.length} / 100
            </span>
          </div>

          {fields.map((field, index) => (
            <FormFieldEditor
              key={index}
              field={field}
              index={index}
              count={fields.length}
              expanded={expanded === index}
              error={errors[index]}
              onToggle={() =>
                setExpanded(
                  expanded === index
                    ? null
                    : index,
                )
              }
              onChange={next =>
                updateField(index, next)
              }
              onMove={direction =>
                moveField(index, direction)
              }
              onDuplicate={() =>
                duplicateField(index)
              }
              onRemove={() =>
                removeField(index)
              }
            />
          ))}

          {fields.length === 0 && (
            <div className="
              rounded-xl border border-dashed
              border-slate-300 p-6 text-center
              text-xs text-slate-400
              dark:border-slate-700
            ">
              No fields configured.
            </div>
          )}

          <button
            type="button"
            disabled={fields.length >= 100}
            onClick={addField}
            className={`
              ${buttonClass}
              min-h-10 w-full
              border-dashed
              hover:border-violet-400
              hover:text-violet-600
            `}
          >
            <Plus size={16} />
            Add Form Field
          </button>

        </div>
      )}

      {/* Testing */}

      {tab === 'testing' && (
        <div className="space-y-4">

          <label className="
            flex items-center gap-3
            rounded-xl border
            border-slate-200 p-3
            dark:border-slate-700
          ">
            <input
              type="checkbox"
              checked={testMode}
              onChange={event =>
                onChange(
                  'test_mode',
                  event.target.checked,
                )
              }
              className="size-4 accent-violet-600"
            />

            <span className="flex-1">
              <span className="
                block text-xs font-semibold
              ">
                Enable Test Mode
              </span>

              <span className="
                mt-1 block text-[11px]
                leading-relaxed text-slate-400
              ">
                Run with predefined values instead
                of opening the live form.
              </span>
            </span>
          </label>

          {testMode && (
            <div className="space-y-3">

              {fields.map((field, index) => (
                <div
                  key={index}
                  className="space-y-1.5"
                >

                  <span className={labelClass}>
                    {field.label || field.name}

                    {field.required && (
                      <span className="ml-1 text-red-500">
                        *
                      </span>
                    )}
                  </span>

                  <FormValueInput
                    field={field}
                    value={
                      testValues[field.name] ??
                      field.default
                    }
                    onChange={value =>
                      onChange(
                        'test_values',
                        {
                          ...testValues,
                          [field.name]: value,
                        },
                      )
                    }
                  />
                </div>
              ))}

              <button
                type="button"
                className={`
                  ${buttonClass}
                  w-full
                `}
                onClick={() =>
                  onChange(
                    'test_values',
                    Object.fromEntries(
                      fields.map(field => [
                        field.name,
                        field.default ??
                          (
                            field.type === 'checkbox'
                              ? false
                              : null
                          ),
                      ]),
                    ),
                  )
                }
              >
                Reset to defaults
              </button>
            </div>
          )}
        </div>
      )}

      {/* Preview */}

      {tab === 'preview' && (
        <div className="
          space-y-4 rounded-xl border
          border-slate-200 bg-white p-4
          dark:border-slate-700
          dark:bg-[#20242c]
        ">

          <div className="
            flex items-center gap-2
            text-[10px] font-medium
            uppercase tracking-wider
            text-slate-400
          ">
            <Eye size={13} />
            Form Preview
          </div>

          <div className="
            space-y-1 border-b
            border-slate-100 pb-3
            dark:border-slate-700
          ">
            <h3 className="
              break-words text-base font-semibold
            ">
              {title || 'New Form'}
            </h3>

            <p className="
              whitespace-pre-wrap
              break-words text-xs
              leading-relaxed text-slate-500
              dark:text-slate-400
            ">
              {description}
            </p>
          </div>

          {fields.map((field, index) => (
            <div
              key={index}
              className="space-y-1.5"
            >
              <span className={labelClass}>
                {field.label || field.name}

                {field.required && (
                  <span className="ml-1 text-red-500">
                    *
                  </span>
                )}
              </span>

              <FormValueInput
                field={field}
                value={previewValues[field.name]}
                onChange={value =>
                  setPreviewValues(previous => ({
                    ...previous,
                    [field.name]: value,
                  }))
                }
              />
            </div>
          ))}

          <button
            type="button"
            disabled
            className="
              flex h-10 w-full items-center
              justify-center gap-2 rounded-lg
              bg-violet-600 text-xs
              font-semibold text-white
              opacity-80
            "
          >
            <Play size={14} />
            {submitLabel || 'Submit'}
          </button>

          <p className="
            text-center text-[11px]
            text-slate-400
          ">
            Preview only. No workflow is executed.
          </p>
        </div>
      )}
    </div>
  )
}
