import {
  useEffect,
  useId,
  useRef,
  useState,
} from 'react'

import { createPortal } from 'react-dom'
import { DynamicForm, formFieldSchema, normalizeFormFieldValue } from '../editor/WorkflowNodeFields'

import {
  ClipboardList,
  LoaderCircle,
  AlertCircle,
  Play,
  RotateCcw,
  X,
} from 'lucide-react'

import { api } from '../../../lib/api'
import {
  disabledFormFields, formDefaults, formSubmissionValues, isUploadType, readFields,
  validateFormValue, type FormField, type FormValue, type UploadedFormMedia,
} from '../editor/form/formTypes'
import { useFormDraft } from '../editor/form/useFormDraft'

type Props = {
  projectId: number
  settings: Record<string, unknown>
  draftPath?: string
  embedded?: boolean
  working?: boolean
  controlledValues?: Record<string, FormValue>
  onValuesChange?: (values: Record<string, FormValue>) => void
  valuesOnly?: boolean
  onClose: () => void
  onSubmit: (
    values: Record<string, unknown>,
  ) => Promise<void>
}

export function FormSubmissionDialog({
  projectId,
  settings,
  draftPath,
  embedded = false,
  working = false,
  controlledValues,
  onValuesChange,
  valuesOnly = false,
  onClose,
  onSubmit,
}: Props) {
  const configuredFields = readFields(settings.fields)
  const draft = useFormDraft(draftPath, configuredFields)
  const values = controlledValues ?? draft.values
  const disabled = disabledFormFields(configuredFields, values)
  const sourcesKey = draft.loading ? '[]' : JSON.stringify(configuredFields
    .filter(f => f.option_source && !disabled.has(f.name))
    .map(f => ({ name: f.name, source: f.option_source })))
  const [resolved, setResolved] = useState<{key: string; options: Record<string, NonNullable<FormField['options']>>; error: string}>({ key: '', options: {}, error: '' })
  const optionsLoading = sourcesKey !== '[]' && resolved.key !== sourcesKey
  const optionsError = resolved.key === sourcesKey ? resolved.error : ''
  const fields = configuredFields.map(field => field.option_source ? { ...field, options: resolved.key === sourcesKey ? resolved.options[field.name] ?? [] : [] } : field)
  const enabledFields = fields.filter(field => !disabled.has(field.name))
  const formId = useId()

  function setValues(next: Record<string, FormValue>, immediate = false) {
    if (controlledValues !== undefined) {
      onValuesChange?.(next)
    } else {
      draft.update(next, immediate)
    }
    setError('')
  }

  function reset() {
    setValues(formDefaults(configuredFields), true)
  }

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
  const locked = busy || draft.loading

  useEffect(() => {
    let active = true
    const sources = JSON.parse(sourcesKey) as Array<{ name: string; source: NonNullable<FormField['option_source']> }>
    void Promise.all(sources.map(async ({ name, source }) => {
      const result = await api<{options: NonNullable<FormField['options']>}>(
        source === 'youtube_pickle_accounts' ? '/workflows/form-options/youtube-pickle-accounts' : '/workflows/form-options/database',
        source === 'youtube_pickle_accounts' ? undefined : { method: 'POST', body: JSON.stringify(source) },
      )
      return [name, result.options] as const
    })).then(entries => {
      if (active) setResolved({ key: sourcesKey, options: Object.fromEntries(entries), error: '' })
    }).catch(reason => {
      if (active) setResolved({ key: sourcesKey, options: {}, error: reason instanceof Error ? reason.message : 'Unable to load options.' })
    })
    return () => { active = false }
  }, [sourcesKey])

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
    field: FormField,
    value: FormValue,
  ) {
    setValues({ ...values, [field.name]: value }, isUploadType(field.type))
  }

  async function uploadField(
    field: FormField,
    file: File | undefined,
  ) {
    if (!file || locked || disabled.has(field.name) || !isUploadType(field.type)) return
    if (projectId < 1) { setError('Select a project before uploading media.'); return }
    const expected = field.type
    setUploadingField(field.name)
    setError('')
    try {
      const body = new FormData()
      body.append('file', file)
      const media = await api<Omit<UploadedFormMedia, 'media_id'> & {id: number}>(
        `/projects/${projectId}/${expected === 'file' ? 'form-files' : 'media'}`,
        { method: 'POST', body },
      )
      if (media.kind !== expected) {
        throw new Error(`Upload a valid ${expected} file.`)
      }
      update(field, {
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
    if (locked || lock.current) return
    if (optionsLoading) { setError('Options are still loading.'); return }
    if (optionsError) { setError(optionsError); return }
    const submission = formSubmissionValues(enabledFields, values)
    const invalid = enabledFields.map(field => validateFormValue(field, submission[field.name])).find(Boolean)
    if (invalid) { setError(invalid); return }

    lock.current = true
    setSubmitting(true)
    setError('')

    try {
      draft.flush()
      await onSubmit(submission)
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
        aria-busy={locked}
        className={embedded ? "w-full min-w-0" : `
          flex max-h-[calc(100dvh-2rem)] w-full max-w-[440px] flex-col
          overflow-hidden rounded-2xl
          border border-slate-200
          bg-white shadow-2xl outline-none
          dark:border-slate-700
          dark:bg-[#20242c]
        `}
      >
        {!embedded && !valuesOnly && <header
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
          className={embedded ? undefined : "flex min-h-0 flex-col"}
          onSubmit={event => {
            event.preventDefault()
            if (!valuesOnly) void submit()
          }}
        >
          <div
            className={embedded ? "space-y-4" : "max-h-[65vh] space-y-4 overflow-y-auto p-4"}
          >
            {draft.loading && <p role="status" className="text-xs text-slate-500">Loading saved form…</p>}
            {(draft.loadFailed || draft.saveError) && (
              <p role="alert" className="text-xs text-amber-700 dark:text-amber-300">
                {draft.loadFailed ? 'Could not load the saved form. Autosave is paused.' : `Form not saved. ${draft.saveError}`}{' '}
                <button type="button" className="underline" disabled={locked} onClick={draft.retry}>
                  {draft.loadFailed ? 'Reload saved form' : 'Retry'}
                </button>
              </p>
            )}
            <DynamicForm
              schema={Object.fromEntries(fields.map(field => [field.name, {
                ...formFieldSchema(field),
                disabled: disabled.has(field.name) || (!!field.option_source && (optionsLoading || !!optionsError)),
                uploading: uploadingField === field.name,
                on_upload: (file: File) => { void uploadField(field, file) },
              }]))}
              values={values}
              disabled={locked}
              onChange={(name, next) => {
                const field = fields.find(item => item.name === name)
                if (field) update(field, normalizeFormFieldValue(field, next))
              }}
            />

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

            {optionsLoading && <p role="status" className="text-xs text-slate-500">Loading options...</p>}
            {optionsError && <p role="alert" className="text-xs text-red-600">{optionsError}</p>}
            {!optionsLoading && !optionsError && enabledFields.filter(f => f.option_source && !f.options?.length).map(f => <p key={f.name} role="status" className="text-xs text-amber-600">No options available for {f.label}.</p>)}
          </div>

          <footer
            className={embedded ? "mt-4 flex justify-end gap-2" : "flex shrink-0 flex-wrap justify-end gap-2 border-t border-slate-100 px-4 py-3 dark:border-slate-700"}
          >
            {!embedded && draftPath && (
              <button
                type="button"
                onClick={reset}
                disabled={locked}
                title="Clear saved values and restore defaults"
                className="mr-auto inline-flex h-9 items-center gap-1.5 rounded-lg px-2 text-xs font-medium text-slate-500 hover:bg-slate-100 disabled:opacity-40 dark:text-slate-300 dark:hover:bg-slate-700"
              >
                <RotateCcw size={14} /> Reset
              </button>
            )}
            <button
              type="button"
              onClick={embedded ? reset : onClose}
              disabled={embedded ? locked : busy}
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
              {valuesOnly ? "Reset to defaults" : embedded ? "Reset" : "Cancel"}
            </button>

            {!valuesOnly && <button
              type="submit"
              disabled={locked}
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
            </button>}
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
