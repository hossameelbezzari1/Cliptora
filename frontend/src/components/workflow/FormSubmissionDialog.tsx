import {
  useEffect,
  useId,
  useRef,
  useState,
} from 'react'

import { createPortal } from 'react-dom'
import { DynamicField, type FieldSchema } from './editor/WorkflowNodeFields'

import {
  ClipboardList,
  LoaderCircle,
  AlertCircle,
  Play,
  Upload,
  X,
} from 'lucide-react'

import { api } from '../../lib/api'
import type { MediaAsset } from '../../types'
import { readFields, validateFormValue, type FormField, type FormValue } from './editor/form/formTypes'

type Props = {
  projectId: number
  settings: Record<string, unknown>
  embedded?: boolean
  working?: boolean
  onClose: () => void
  onSubmit: (
    values: Record<string, unknown>,
  ) => Promise<void>
}

/** Adapt runtime form fields to the existing WorkflowNodeEditor renderer. */
function formFieldPresentation(field: FormField, value: FormValue | undefined) {
  const kind = field.type || 'text'
  const schema: FieldSchema = {
    title: `${field.label || field.name}${field.required ? ' *' : ''}`,
    type: kind === 'checkbox' ? 'boolean' : kind === 'number' ? 'number' : 'string',
    allow_expression: false,
    placeholder: field.placeholder,
  }
  if (kind === 'textarea') schema.widget = 'textarea'
  if (['email', 'url', 'date'].includes(kind)) schema.format = kind
  if (kind === 'select') {
    // The generic renderer accepts enum values, not separate label/value pairs.
    // Adapt display labels without changing the submitted backend values.
    const options = (field.options ?? []).map(option => typeof option === 'string'
      ? { label: option, value: option } : option)
    const labels = new Set<string>([''])
    const choices = options.map(option => {
      const base = option.label || option.value || 'Option'
      let label = base
      let suffix = 2
      while (labels.has(label)) label = `${base} (${suffix++})`
      labels.add(label)
      return { ...option, label }
    })
    schema.widget = 'select'
    schema.enum = choices.map(option => option.label)
    schema.default = ''
    return {
      schema,
      value: choices.find(option => option.value === value)?.label ?? '',
      decode: (next: unknown): FormValue => choices.find(option => option.label === next)?.value ?? '',
    }
  }
  return {
    schema,
    value: kind === 'checkbox' ? value === true : kind === 'number' ? (value === '' ? null : value ?? null) : value ?? '',
    decode: (next: unknown): FormValue => {
      if (kind === 'checkbox') return next === true
      if (kind === 'number') return typeof next === 'number' && Number.isFinite(next) ? next : ''
      return typeof next === 'string' ? next : ''
    },
  }
}

export function FormSubmissionDialog({
  projectId,
  settings,
  embedded = false,
  working = false,
  onClose,
  onSubmit,
}: Props) {
  const fields = readFields(settings.fields)
  const formId = useId()

  const [values, setValues] = useState<
    Record<string, FormValue>
  >(() =>
    Object.fromEntries(
      readFields(settings.fields).map(field => [
        field.name,
        field.default ??
          (
            field.type === 'checkbox'
              ? false
              : ''
          ),
      ]),
    ),
  )

  const [submitting, setSubmitting] =
    useState(false)

  const [error, setError] =
    useState('')

  const [uploadingField, setUploadingField] =
    useState<string | null>(null)

  const lock = useRef(false)

  const dialogRef =
    useRef<HTMLElement>(null)

  const busy = working || submitting || uploadingField !== null

  const title = String(
    settings.form_title || 'Complete Form',
  )

  const description = String(
    settings.form_description ||
    'Complete the fields to start execution.',
  )

  const submitLabel = String(
    settings.submit_label || 'Start Workflow',
  )

  useEffect(() => {
    if (embedded) return
    const previous =
      document.activeElement

    dialogRef.current?.focus()

    return () => {
      if (previous instanceof HTMLElement) {
        previous.focus()
      }
    }
  }, [embedded])

  useEffect(() => {
    if (embedded) return
    const handler = (
      event: KeyboardEvent,
    ) => {
      if (
        event.key === 'Escape' &&
        !busy
      ) {
        onClose()
        return
      }

      if (event.key !== 'Tab') return

      const elements =
        dialogRef.current?.querySelectorAll<HTMLElement>(
          'button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled])',
        )

      if (!elements?.length) {
        event.preventDefault()
        return
      }

      const first = elements[0]
      const last =
        elements[elements.length - 1]

      if (
        event.shiftKey &&
        (
          document.activeElement === first ||
          document.activeElement === dialogRef.current
        )
      ) {
        event.preventDefault()
        last.focus()
      } else if (
        !event.shiftKey &&
        document.activeElement === last
      ) {
        event.preventDefault()
        first.focus()
      }
    }

    document.addEventListener(
      'keydown',
      handler,
    )

    return () =>
      document.removeEventListener(
        'keydown',
        handler,
      )
  }, [busy, onClose, embedded])

  function update(
    name: string,
    value: FormValue,
  ) {
    setValues(previous => ({
      ...previous,
      [name]: value,
    }))

    setError('')
  }

  async function uploadField(
    field: FormField,
    file: File | undefined,
  ) {
    if (!file || busy) return
    const expected = field.type === 'image' ? 'image' : 'video'
    setUploadingField(field.name)
    setError('')
    try {
      const body = new FormData()
      body.append('file', file)
      const media = await api<MediaAsset>(
        `/projects/${projectId}/media`,
        { method: 'POST', body },
      )
      if (media.kind !== expected) {
        throw new Error(`Upload a valid ${expected} file.`)
      }
      update(field.name, {
        media_id: media.id,
        name: media.name,
        kind: media.kind,
        mime: media.mime,
        size_bytes: media.size_bytes,
      })
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : `Unable to upload ${expected}.`,
      )
    } finally {
      setUploadingField(null)
    }
  }

  async function submit() {
    if (busy || lock.current) return
    const invalid = fields.map(field => validateFormValue(field, values[field.name])).find(Boolean)
    if (invalid) { setError(invalid); return }

    lock.current = true
    setSubmitting(true)
    setError('')

    try {
      await onSubmit(values)
      if (!embedded) onClose()
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : 'Unable to start workflow.',
      )
    } finally {
      lock.current = false
      setSubmitting(false)
    }
  }

  const content = (
      <section
        ref={dialogRef}
        tabIndex={-1}
        role={embedded ? undefined : "dialog"}
        aria-modal={embedded ? undefined : true}
        aria-labelledby={embedded ? undefined : formId}
        aria-label={embedded ? title : undefined}
        aria-busy={busy}
        className={embedded ? "w-full min-w-0" : `
          w-full max-w-[440px]
          overflow-hidden rounded-2xl
          border border-slate-200
          bg-white shadow-2xl outline-none
          dark:border-slate-700
          dark:bg-[#20242c]
        `}
      >
        {!embedded && <header
          className="
            flex items-start gap-3
            border-b border-slate-100
            p-4 dark:border-slate-700
          "
        >
          <div
            className="
              grid size-11 shrink-0
              place-items-center rounded-xl
              bg-amber-100 text-amber-600
              dark:bg-amber-500/10
              dark:text-amber-300
            "
          >
            <ClipboardList size={22} />
          </div>

          <div className="min-w-0 flex-1">
            <h2
              id={formId}
              className="
                break-words text-sm font-semibold
                text-slate-900 dark:text-white
              "
            >
              {title}
            </h2>

            <p
              className="
                mt-1 whitespace-pre-wrap
                break-words text-xs leading-5
                text-slate-500 dark:text-slate-400
              "
            >
              {description}
            </p>
          </div>

          {!embedded && <button
            type="button"
            onClick={onClose}
            disabled={busy}
            aria-label="Close form"
            className="
              grid size-7 place-items-center
              rounded-lg text-slate-400
              hover:bg-slate-100
              disabled:opacity-40
              dark:hover:bg-slate-700
            "
          >
            <X size={17} />
          </button>}
        </header>}

        <form
          onSubmit={event => {
            event.preventDefault()
            void submit()
          }}
        >
          <div
            className={embedded ? "space-y-4" : "max-h-[65vh] space-y-4 overflow-y-auto p-4"}
          >
            {fields.map((field, index) => {
              const id = `${formId}-field-${index}`
              const value = values[field.name]
              const kind = field.type || 'text'

              if (kind === 'video' || kind === 'image') {
                return (
                  <div key={id} className="space-y-1.5">
                    <span className="text-xs font-medium text-slate-700 dark:text-slate-200">
                      {field.label || field.name}{field.required && <span className="ml-1 text-red-500">*</span>}
                    </span>
                    <label htmlFor={id} className={`flex min-h-11 cursor-pointer items-center gap-2 rounded-lg border border-dashed border-slate-300 px-3 text-xs text-slate-600 transition hover:border-violet-400 hover:text-violet-600 dark:border-slate-600 dark:text-slate-300 ${busy ? 'pointer-events-none opacity-50' : ''}`}>
                      <Upload size={16} />
                      <span className="min-w-0 flex-1 truncate">
                        {uploadingField === field.name ? 'Uploading...' : value && typeof value === 'object' ? value.name : `Choose ${kind} file`}
                      </span>
                      <input
                        id={id}
                        type="file"
                        required={field.required && !(value && typeof value === 'object')}
                        disabled={busy}
                        accept={kind === 'video' ? '.mp4,.mov,.mkv,.webm,.m4v,video/*' : '.jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp'}
                        className="sr-only"
                        onChange={event => {
                          void uploadField(field, event.target.files?.[0])
                          event.target.value = ''
                        }}
                      />
                    </label>
                  </div>
                )
              }

              const presentation = formFieldPresentation(field, value)
              return (
                <fieldset key={id} disabled={busy} className="min-w-0 disabled:opacity-50">
                  <DynamicField
                    name={field.name}
                    schema={presentation.schema}
                    value={presentation.value}
                    onChange={next => update(field.name, presentation.decode(next))}
                  />
                </fieldset>
              )
            })}

            {!fields.length && (
              <p className="text-xs text-slate-500">
                No fields configured.
              </p>
            )}

            {error && (
              <div
                role="alert"
                className="
                  flex items-start gap-2
                  rounded-lg bg-red-50 p-3
                  text-xs text-red-600
                  dark:bg-red-500/10
                  dark:text-red-300
                "
              >
                <AlertCircle
                  size={16}
                  className="shrink-0"
                />

                <span className="break-words">
                  {error}
                </span>
              </div>
            )}
          </div>

          <footer
            className={embedded ? "mt-4 flex justify-end gap-2" : "flex justify-end gap-2 border-t border-slate-100 px-4 py-3 dark:border-slate-700"}
          >
            <button
              type="button"
              onClick={embedded ? () => { setValues(Object.fromEntries(fields.map(field => [field.name, field.default ?? (field.type === 'checkbox' ? false : '')]))); setError('') } : onClose}
              disabled={busy}
              className="
                h-9 rounded-lg border
                border-slate-200 px-4
                text-xs font-medium
                text-slate-600
                hover:bg-slate-50
                disabled:opacity-40
                dark:border-slate-700
                dark:text-slate-300
                dark:hover:bg-slate-700
              "
            >
              {embedded ? "Reset" : "Cancel"}
            </button>

            <button
              type="submit"
              disabled={busy}
              className="
                inline-flex h-9 items-center
                justify-center gap-2 rounded-lg
                bg-violet-600 px-4 text-xs
                font-semibold text-white
                hover:bg-violet-700
                disabled:cursor-not-allowed
                disabled:opacity-50
              "
            >
              {busy ? (
                <LoaderCircle
                  size={15}
                  className="animate-spin"
                />
              ) : (
                <Play size={14} />
              )}

              {busy ? 'Starting...' : embedded ? 'Test submission' : submitLabel}
            </button>
          </footer>
        </form>
      </section>
  )
  if (embedded) return content
  return createPortal(
    <div
      className="
        fixed inset-0 z-[10000]
        flex items-center justify-center
        bg-black/35 p-4 backdrop-blur-sm
      "
      onMouseDown={event => {
        if (
          event.target === event.currentTarget &&
          !busy
        ) {
          onClose()
        }
      }}
    >
      {content}

    </div>,
    document.body,
  )
}
