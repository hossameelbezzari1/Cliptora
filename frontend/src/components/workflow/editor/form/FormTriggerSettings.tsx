import { useState } from 'react'

import {
  AlertCircle,
  ChevronLeft,
  ChevronRight,
  Eye,
  FlaskConical,
  List,
  Plus,
} from 'lucide-react'

import type {
  WorkflowNodeParametersProps,
} from '../../nodeTypes'

import { FormSubmissionDialog } from '../../FormSubmissionDialog'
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
} from './formTypes'

type Tab = 'form' | 'preview' | 'testing'
const tabs = [
  { id: 'form', label: 'Form', Icon: List },
  { id: 'preview', label: 'Preview', Icon: Eye },
  { id: 'testing', label: 'Test Mode', Icon: FlaskConical },
] as const

export function FormTriggerSettings({
  node,
  onChange,
  studio,
  activeTab,
  onTabChange,
}: WorkflowNodeParametersProps & { activeTab?: Tab; onTabChange?: (tab: Tab) => void }) {

  const settings = node.settings

  const fields = readFields(settings.fields)

  const testValues = readValues(
    settings.test_values,
  )

  const [localTab, setTab] =
    useState<Tab>('form')

  const [expanded, setExpanded] =
    useState<number | null>(0)

  const tab = activeTab ?? localTab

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
    setTab(next)
    onTabChange?.(next)
  }
  const index = tabs.findIndex(item => item.id === tab)

  return (
    <div className="
      min-w-0 space-y-4
      text-slate-800
      dark:text-slate-100
    ">

      <nav aria-label="Form sections" className="flex h-[44px] min-w-0 items-stretch gap-3 border-b border-[#e5e5e5] dark:border-[#374151]">
        <button type="button" aria-label="Previous tab" disabled={index === 0} onClick={() => switchTab(tabs[Math.max(0, index - 1)].id)} className="flex shrink-0 items-center justify-center text-[#666] dark:text-[#b8bec7] disabled:opacity-30"><ChevronLeft size={16} /></button>
        <div className="flex min-w-0 flex-1 items-stretch gap-4 overflow-x-auto">
          {tabs.map(({ id, label, Icon }) => (
            <button key={id} type="button" aria-pressed={tab === id} onClick={() => switchTab(id)}
              className={`relative inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap text-[13px] font-medium transition-colors ${tab === id ? 'text-[#202020] dark:text-[#f3f4f6] after:absolute after:bottom-0 after:left-0 after:h-[2px] after:w-full after:bg-[#202020] dark:after:bg-white' : 'text-[#666] dark:text-[#b8bec7]'}`}>
              <Icon size={15} />{label}
            </button>
          ))}
        </div>
        <button type="button" aria-label="Next tab" disabled={index === tabs.length - 1} onClick={() => switchTab(tabs[Math.min(tabs.length - 1, index + 1)].id)} className="flex shrink-0 items-center justify-center text-[#666] dark:text-[#b8bec7] disabled:opacity-30"><ChevronRight size={16} /></button>
      </nav>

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
          error(s). Review the Form tab.
        </div>
      )}

      {/* General */}

      {tab === 'form' && (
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

      {tab === 'form' && (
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

      {tab === 'form' && <label className="flex items-center justify-between text-xs font-medium">
        Enabled
        <button type="button" role="switch" aria-checked={enabled} aria-label="Enable form trigger" onClick={() => onChange('enabled', !enabled)} className={`relative h-6 w-11 rounded-full ${enabled ? 'bg-violet-600' : 'bg-slate-300 dark:bg-slate-700'}`}><span className={`absolute left-1 top-1 size-4 rounded-full bg-white transition-transform ${enabled ? 'translate-x-5' : ''}`} /></button>
      </label>}
      <div hidden={tab !== 'preview'}>
        <FormSubmissionDialog key={node.id + JSON.stringify(fields)} embedded projectId={studio?.projectId ?? 0} settings={settings} working={studio?.working || !enabled || errorCount > 0 || !studio} onClose={() => switchTab('form')} onSubmit={async values => {
          if (!studio) throw new Error('Workflow editor is unavailable.')
          await studio.executeFormStep(node.id, values)
        }} />
      </div>
    </div>
  )
}
