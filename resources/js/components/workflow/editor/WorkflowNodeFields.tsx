import {

  useEffect,
  useLayoutEffect,

  useRef,

  useState,

  type ReactNode,
  type DragEvent,

} from 'react'

import {


  ChevronDown,
  GripVertical,
  Upload,
  X,

  MoreVertical,

  RotateCcw,

} from 'lucide-react'

import { modelsForGeminiAction } from '../icons/geminiModels'

import { modelsForOpenAIAction } from '../icons/openAIModels'

import {
  matchesSchemaCondition,
  reconcileSchemaRecord,
  resolveDynamicSchema,
  type DependencyCondition,
  type DerivedValueDefinition,
  type DynamicSchemaDefinition,
} from './workflowSchemaEngine'

import { TagsInput } from '../../ui/TagsInput'
import { formDefault, isUploadType, normalizeOption, type FormField, type FormValue, type UploadedFormMedia } from './form/formTypes'
import { resolveBooleanWidget, resolveWorkflowWidget } from './workflowWidgetRegistry'

export type FieldSchema = {

  type?: string

  title?: string
  label?: string
  boolean_align?: 'left' | 'right'
  disabled?: boolean

  description?: string

  enum?: unknown[]
  options?: { label: string; value: string }[]
  media_kind?: UploadedFormMedia['kind']
  on_upload?: (file: File) => void
  uploading?: boolean

  default?: unknown

  format?: string

  minimum?: number

  maximum?: number
  items?: FieldSchema
  properties?: Record<string, FieldSchema>
  additionalProperties?: boolean
  widget?: string
  allow_expression?: boolean
  visible_if?: DependencyCondition
  disabled_if?: DependencyCondition
  clear_when_hidden?: boolean
  value_from?: DerivedValueDefinition
  placeholder?: string
  readOnly?: boolean
  minItems?: number
  maxItems?: number
  options_from?: string
  item_title?: string
  item_subtitle?: string
  add_label?: string
  appearance?: { divider?: boolean; border?: boolean; background?: boolean; density?: 'compact' | 'comfortable' }
  drag?: { enabled?: boolean; handle?: boolean; animation?: boolean; duration?: number; drop_indicator?: boolean; auto_scroll?: boolean; preserve_scroll?: boolean }
  sortable?: boolean
  duplicable?: boolean
  collapsible?: boolean
  dynamic_schema?: DynamicSchemaDefinition<FieldSchema>
  editor_modes?: {
    default?: 'visual' | 'json'
    available?: ('visual' | 'json')[]
    json?: {
      editable?: boolean
      copyable?: boolean
      pasteable?: boolean
      formattable?: boolean
      validate?: boolean
      indent?: number
      apply_mode?: 'manual' | 'automatic'
    }
  }
}

type FieldMode = 'fixed' | 'expression'

export const inputClass =

  'min-h-10 w-full rounded-lg border border-[#dedede] dark:border-[#374151] bg-white dark:bg-cl-dark-panel px-3 py-2 text-[13px] text-[#272727] dark:text-[#f3f4f6] outline-none transition-colors focus:border-[#9461fc] focus:ring-2 focus:ring-[#9461fc]/10 disabled:bg-[#f7f7f7] dark:disabled:bg-[#1f2937] disabled:text-[#4b5563] dark:disabled:text-[#999]'

export const lightButton =

  'inline-flex min-h-9 items-center justify-center gap-1.5 rounded-full border border-[#e3e3e3] dark:border-[#374151] bg-white dark:bg-cl-dark-panel px-3 text-xs font-medium text-[#202020] dark:text-[#f3f4f6] shadow-sm transition-colors hover:bg-[#f5f5f5] dark:hover:bg-[#1f2937] disabled:cursor-not-allowed disabled:opacity-45'

export const getObject = (value: unknown): Record<string, unknown> =>

  value && typeof value === 'object' && !Array.isArray(value)

    ? value as Record<string, unknown>

    : {}

export const isExcel = (value: string) =>

  /excel|workbook/i.test(value)

export const titleize = (name: string) =>

  name.replace(/[_-]/g, ' ').replace(/\b\w/g, s => s.toUpperCase())

export const formatJSON = (value: unknown) =>

  JSON.stringify(value ?? null, null, 2)

const isExpression = (value: unknown): value is string =>

  typeof value === 'string' &&

  /^\s*\{\{[\s\S]*\}\}\s*$/.test(value)

function defaultValue(schema?: FieldSchema): unknown {

  if (schema?.default !== undefined) return schema.default

  if (schema?.type === 'boolean') return false

  if (schema?.type === 'array') return []

  if (schema?.type === 'object') return {}

  if (schema?.type === 'number' || schema?.type === 'integer') {

    return null

  }

  return ''

}

export function SectionLabel({

  children,

}: {

  children: ReactNode

}) {

  return (

    <p className="mb-2 text-[13px] font-medium text-[#303030] dark:text-[#f3f4f6]">

      {children}

    </p>

  )

}

function FieldToolbar({

  label,

  mode,

  onModeChange,

  onReset,

}: {

  label: string

  mode: FieldMode

  onModeChange: (mode: FieldMode) => void

  onReset: () => void

}) {

  const [menuOpen, setMenuOpen] = useState(false)

  return (

    <div className="relative flex min-h-9 min-w-0 flex-1 items-center">

      <span
        title={label}
        className={`block min-w-0 flex-1 overflow-hidden text-[13px] font-medium leading-5 text-[#303030] dark:text-[#f3f4f6]
          ${menuOpen
            ? 'truncate pr-[210px]'
            : 'whitespace-normal break-words group-hover/field:truncate group-hover/field:pr-[210px] group-focus-within/field:truncate group-focus-within/field:pr-[210px] [@media(hover:none)]:truncate [@media(hover:none)]:pr-[210px]'
          }`}
      >

        {label}

      </span>

      <div
        className={`absolute right-0 top-0 flex shrink-0 items-center gap-1 transition-opacity duration-150
          ${menuOpen
            ? 'opacity-100 pointer-events-auto'
            : 'opacity-0 pointer-events-none group-hover/field:opacity-100 group-hover/field:pointer-events-auto group-focus-within/field:opacity-100 group-focus-within/field:pointer-events-auto [@media(hover:none)]:opacity-100 [@media(hover:none)]:pointer-events-auto'
          }`}
      >

        <div className="relative">

          <button

            type="button"

            aria-label={`Options for ${label}`}

            aria-expanded={menuOpen}

            title="Field options"

            onClick={() => setMenuOpen(!menuOpen)}

            className={`flex size-8 items-center justify-center rounded-full transition-colors ${menuOpen

                ? 'bg-[#e7e7e7] text-[#222] dark:bg-[#4b5563] dark:text-white'

                : 'text-[#666] hover:bg-[#eeeeee] dark:text-[#cbd5e1] dark:hover:bg-[#374151]'

              }`}

          >

            <MoreVertical size={18} />

          </button>

          {menuOpen && (

            <>

              <button

                type="button"

                aria-label="Close field menu"

                className="fixed inset-0 z-40 cursor-default"

                onClick={() => setMenuOpen(false)}

              />

              <div className="absolute right-0 top-10 z-50 min-w-[180px] overflow-hidden rounded-xl border border-[#e2e2e2] bg-white p-1.5 shadow-[0_8px_28px_#0000001a] dark:border-[#374151] dark:bg-[#252b36]">

                <button

                  type="button"

                  onClick={() => {

                    onReset()

                    setMenuOpen(false)

                  }}

                  className="flex w-full items-center gap-2 rounded-lg px-3 py-2.5 text-left text-[13px] text-[#333] hover:bg-[#f4f4f5] dark:text-[#e5e7eb] dark:hover:bg-[#374151]"

                >

                  <RotateCcw size={15} />

                  Reset Value

                </button>

              </div>

            </>

          )}

        </div>

        <div className="inline-flex h-9 items-center rounded-xl bg-[#ededed] p-[3px] dark:bg-[#303746]">

          {(['fixed', 'expression'] as const).map(item => (

            <button

              key={item}

              type="button"

              aria-pressed={mode === item}

              onClick={() => onModeChange(item)}

              className={`h-[30px] rounded-[9px] px-3 text-[12px] font-medium transition-all ${mode === item

                  ? 'bg-white text-[#222] shadow-sm dark:bg-[#4b5563] dark:text-white'

                  : 'text-[#656565] hover:text-[#222] dark:text-[#c4cad4] dark:hover:text-white'

                }`}

            >

              {item === 'fixed' ? 'Fixed' : 'Expression'}

            </button>

          ))}

        </div>

      </div>

    </div>

  )

}

function ExpressionEditor({

  value,

  onChange,

  multiline = false,

}: {

  value: unknown

  onChange: (value: string) => void

  multiline?: boolean

}) {

  const current = typeof value === 'string' ? value : ''

  return (

    <div className="overflow-hidden rounded-lg border border-[#c5b0fc] bg-white focus-within:ring-2 focus-within:ring-violet-500/10 dark:border-[#7955ba] dark:bg-cl-dark-panel">

      <div className="flex items-center justify-between border-b border-[#eee8fa] bg-[#faf7ff] px-3 py-1.5 dark:border-[#47375e] dark:bg-[#30263e]">

        <span className="font-mono text-[11px] font-semibold text-[#8651d5] dark:text-[#c4a5ff]">

          fx Expression

        </span>

        <span className="text-[10px] text-[#96909e] dark:text-[#b2a7c5]">

          Dynamic value

        </span>

      </div>

      {multiline ? (

        <textarea

          rows={4}

          spellCheck={false}

          aria-label="Expression"

          className="min-h-[100px] w-full resize-y bg-transparent px-3 py-2.5 font-mono text-[12px] leading-5 text-[#333] outline-none dark:text-[#f3f4f6]"

          placeholder="{{ $json.field }}"

          value={current}

          onChange={event => onChange(event.target.value)}

        />

      ) : (

        <input

          type="text"

          spellCheck={false}

          aria-label="Expression"

          className="min-h-10 w-full bg-transparent px-3 py-2 font-mono text-[12px] text-[#333] outline-none dark:text-[#f3f4f6]"

          placeholder="{{ $json.field }}"

          value={current}

          onChange={event => onChange(event.target.value)}

        />

      )}

      <div className="border-t border-[#efefef] px-3 py-2 text-[11px] text-[#888] dark:border-[#374151] dark:text-[#aeb5c1]">

        Reference data from previous nodes using expressions.

      </div>

    </div>

  )

}

function useFieldMode(

  value: unknown,

  fallback: unknown,

  onChange: (value: unknown) => void,

) {

  const [mode, setMode] = useState<FieldMode>(

    isExpression(value) ? 'expression' : 'fixed',

  )

  const fixedValueRef = useRef<unknown>(

    isExpression(value) ? fallback : value ?? fallback,

  )

  useEffect(() => {

    if (isExpression(value)) {

      setMode('expression')

    } else if (mode === 'fixed') {

      fixedValueRef.current = value ?? fallback

    }

  }, [value, fallback, mode])

  const changeMode = (next: FieldMode) => {

    if (next === mode) return

    if (next === 'expression') {

      fixedValueRef.current = value ?? fallback

      setMode('expression')

      onChange('{{  }}')

      return

    }

    setMode('fixed')

    onChange(fixedValueRef.current ?? fallback)

  }

  const reset = () => {

    fixedValueRef.current = fallback

    setMode('fixed')

    onChange(fallback)

  }

  return { mode, changeMode, reset }

}

export function matchesCondition(
  condition: DependencyCondition | undefined,
  scope: Record<string, unknown>,
): boolean {
  return matchesSchemaCondition(condition, scope)
}

export function resolveFieldSchema(
  schema: FieldSchema | undefined,
  scope: Record<string, unknown>,
): FieldSchema | undefined {
  const resolved = resolveDynamicSchema(schema, scope)
  if (!resolved) return undefined

  if (resolved.options_from) {
    const options = scope[resolved.options_from]

    if (Array.isArray(options)) {
      resolved.enum = options.map(option => {
        if (
          option &&
          typeof option === 'object'
        ) {
          return getObject(option).value
        }

        return option
      }).filter(option => option !== undefined)
    }
  }

  return resolved
}

function visualInitial(schema?: FieldSchema): unknown {
  if (schema?.default !== undefined) return structuredClone(schema.default)
  if (schema?.type === 'array') return []
  if (schema?.type === 'object') return Object.fromEntries(
    Object.entries(schema.properties || {}).map(([name, field]) => [name, visualInitial(field)])
  )
  if (schema?.enum?.length) {
    return schema.enum[0]
  }

  if (schema?.type === 'boolean') return false
  if (schema?.type === 'integer' || schema?.type === 'number') return null
  return ''
}


/** Shared boolean control for fixed fields, expression fields and settings. */
export function BooleanControl({ checked, onChange, label, widget, disabled = false }: {
  checked: boolean
  onChange: (checked: boolean) => void
  label: string
  widget?: string
  disabled?: boolean
}) {
  if (resolveBooleanWidget(widget) === 'checkbox') {
    return <input type="checkbox" aria-label={label} checked={checked} disabled={disabled}
      onChange={event => onChange(event.target.checked)}
      className="size-4 shrink-0 accent-violet-600 disabled:cursor-not-allowed disabled:opacity-50" />
  }
  return <button type="button" role="switch" aria-label={label} aria-checked={checked} disabled={disabled}
    onClick={() => onChange(!checked)}
    className={`relative h-6 w-11 shrink-0 rounded-full transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-violet-500 disabled:cursor-not-allowed disabled:opacity-50 ${checked ? 'bg-[#9461fc]' : 'bg-[#e9edf2] dark:bg-[#555f6e]'}`}>
    <span className={`absolute left-[3px] top-[3px] size-[18px] rounded-full bg-white shadow-sm transition-transform ${checked ? 'translate-x-5' : ''}`} />
  </button>
}

/** Shared handle-only sorting and FLIP animation for collection widgets. */
export function useCollectionMove(count: number, schema?: FieldSchema) {
  const serial = useRef(0)
  const ids = useRef<number[]>([])
  while (ids.current.length < count) ids.current.push(serial.current++)
  if (ids.current.length > count) ids.current.length = count
  const rows = useRef(new Map<number, HTMLElement>())
  const before = useRef<Map<number, DOMRect> | null>(null)
  const source = useRef<number | null>(null)
  const [target, setTarget] = useState<{ id: number; after: boolean } | null>(null)
  const [dragging, setDragging] = useState<number | null>(null)
  const enabled = schema?.sortable !== false && schema?.drag?.enabled !== false && schema?.drag?.handle !== false && !schema?.disabled && !schema?.readOnly
  const duration = Math.max(0, Math.min(1000, schema?.drag?.duration ?? 200))
  const capture = () => { before.current = new Map(Array.from(rows.current, ([id, el]) => [id, el.getBoundingClientRect()])) }
  useLayoutEffect(() => {
    const previous = before.current
    before.current = null
    if (!previous || schema?.drag?.animation === false || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    rows.current.forEach((el, id) => {
      const old = previous.get(id)
      if (!old) return
      const delta = old.top - el.getBoundingClientRect().top
      if (Math.abs(delta) > 1) el.animate?.([{ transform: `translateY(${delta}px)` }, { transform: 'translateY(0)' }], { duration, easing: 'ease-out' })
    })
  })
  const end = () => { source.current = null; setTarget(null); setDragging(null) }
  const move = (from: number, to: number) => {
    if (from === to || from < 0 || to < 0 || from >= count || to >= count) return false
    capture()
    const [id] = ids.current.splice(from, 1)
    ids.current.splice(to, 0, id)
    return true
  }
  const insert = (index: number) => { capture(); ids.current.splice(index, 0, serial.current++) }
  const remove = (index: number) => { capture(); ids.current.splice(index, 1) }
  const handle = (index: number) => ({
    draggable: enabled,
    onDragStart: (event: DragEvent<HTMLButtonElement>) => {
      if (!enabled) { event.preventDefault(); return }
      event.stopPropagation()
      source.current = ids.current[index]
      setDragging(source.current)
      event.dataTransfer.effectAllowed = 'move'
      event.dataTransfer.setData('text/plain', String(source.current))
      const row = rows.current.get(source.current)
      if (row) event.dataTransfer.setDragImage(row, 20, 20)
    },
    onDragEnd: end,
  })
  const row = (index: number, reorder: (from: number, to: number) => void) => {
    const id = ids.current[index]
    return {
      ref: (element: HTMLDivElement | null) => { if (element) rows.current.set(id, element); else rows.current.delete(id) },
      onDragOver: (event: DragEvent<HTMLDivElement>) => {
        if (!enabled || source.current === null) return
        event.preventDefault(); event.stopPropagation(); event.dataTransfer.dropEffect = 'move'
        const rect = event.currentTarget.getBoundingClientRect()
        const after = event.clientY > rect.top + rect.height / 2
        setTarget(previous => previous?.id === id && previous.after === after ? previous : { id, after })
        if (schema?.drag?.auto_scroll !== false) {
          let parent = event.currentTarget.parentElement
          while (parent && parent.scrollHeight <= parent.clientHeight) parent = parent.parentElement
          if (parent) { const bounds = parent.getBoundingClientRect(); if (event.clientY < bounds.top + 36) parent.scrollTop -= 12; else if (event.clientY > bounds.bottom - 36) parent.scrollTop += 12 }
        }
      },
      onDrop: (event: DragEvent<HTMLDivElement>) => {
        if (source.current === null) return
        event.preventDefault(); event.stopPropagation()
        const from = ids.current.indexOf(source.current)
        const rect = event.currentTarget.getBoundingClientRect()
        const insertion = index + (event.clientY > rect.top + rect.height / 2 ? 1 : 0)
        const to = Math.max(0, Math.min(count - 1, insertion - (from < insertion ? 1 : 0)))
        end(); if (from >= 0 && from !== to) reorder(from, to)
      },
      className: `relative min-w-0 ${schema?.appearance?.divider !== false ? 'border-b border-slate-200 dark:border-slate-700' : ''} ${schema?.appearance?.border ? 'rounded-lg border border-slate-200 dark:border-slate-700' : ''} ${schema?.appearance?.background ? 'bg-slate-50 dark:bg-slate-800/40' : ''} ${dragging === id ? 'opacity-50' : ''} ${schema?.drag?.drop_indicator !== false && target?.id === id && dragging !== id ? (target.after ? 'after:absolute after:bottom-0 after:inset-x-0 after:h-0.5 after:bg-violet-500' : 'before:absolute before:top-0 before:inset-x-0 before:h-0.5 before:bg-violet-500') : ''}`,
    }
  }
  return { ids: ids.current, enabled, handle, row, move, insert, remove }
}

function VisualValueEditor({
  value,
  onChange,
  schema,
  depth = 0,
}: {
  value: unknown
  onChange: (value: unknown) => void
  schema?: FieldSchema
  depth?: number
}) {
  const [collapsed, setCollapsed] =
    useState<Record<number, boolean>>({})

  const collection = useCollectionMove(Array.isArray(value) ? value.length : 0, schema)
  const widget = resolveWorkflowWidget(schema, value)
  const type = widget === 'text' ? 'string' : widget

  if (widget === 'tags') return (
    <TagsInput value={String(value ?? '')} onChange={onChange} label={schema?.title}
      placeholder={schema?.placeholder} disabled={schema?.disabled || schema?.readOnly} />
  )

  if (depth > 32) {
    return (
      <span className="text-xs text-amber-600">
        Maximum safe nesting depth reached.
      </span>
    )
  }

  if (widget === 'media_upload') {
    const kind = schema?.media_kind ?? 'video'
    const filename = getObject(value).name
    const accept = kind === 'video' ? '.mp4,.mov,.mkv,.webm,.m4v,video/*'
      : kind === 'image' ? '.jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp' : undefined
    const disabled = !schema?.on_upload || schema.disabled || schema.readOnly || schema.uploading
    return <div className="flex items-center rounded-lg border border-dashed border-slate-300 text-xs text-slate-600 focus-within:border-violet-500 dark:border-slate-600 dark:text-slate-300">
      <label className="flex min-h-11 min-w-0 flex-1 cursor-pointer items-center gap-2 px-3">
        <Upload size={16} />
        <span className="min-w-0 flex-1 truncate">{schema?.uploading ? 'Uploading...' : typeof filename === 'string' ? filename : kind === 'file' ? 'Choose file' : `Choose ${kind} file`}</span>
        <input type="file" aria-label={schema?.title ?? `Upload ${kind}`} className="sr-only" disabled={disabled} accept={accept}
          onChange={event => { const file = event.target.files?.[0]; if (file) schema?.on_upload?.(file); event.target.value = '' }} />
      </label>
      {typeof filename === 'string' && <button type="button" disabled={disabled} aria-label={`Remove ${filename}`}
        title="Remove from form" className="mr-1 rounded p-2 hover:bg-slate-100 dark:hover:bg-slate-700" onClick={() => onChange(null)}>
        <X size={15} />
      </button>}
    </div>
  }

  if (type === 'array') {
    const items = Array.isArray(value) ? value : []

    const move = (
      index: number,
      offset: number,
    ) => {
      const destination = index + offset

      if (
        destination < 0 ||
        destination >= items.length
      ) return

      const next = [...items]

      const [item] = next.splice(index, 1)
      next.splice(destination, 0, item)

      if (!collection.move(index, destination)) return
      onChange(next)
    }

    const canAdd =
      schema?.maxItems === undefined ||
      items.length < schema.maxItems

    return (
      <div className="space-y-2">
        {items.map((item, index) => {
          const object = getObject(item)

          const itemTitle =
            schema?.item_title
              ? object[schema.item_title]
              : undefined

          const subtitle =
            schema?.item_subtitle
              ? object[schema.item_subtitle]
              : undefined

          const title =
            typeof itemTitle === 'string' && itemTitle
              ? itemTitle
              : `Item ${index + 1}`

          const closed =
            schema?.collapsible === true &&
            collapsed[collection.ids[index]] === true

          return (
            <div key={collection.ids[index]} {...collection.row(index, (from, to) => move(from, to - from))}>
              <div className="flex min-w-0 items-center gap-2 py-2">
                {schema?.sortable && collection.enabled && <button type="button" {...collection.handle(index)} title="Drag to reorder" aria-label={`Drag ${title}`} className="cursor-grab p-1 text-slate-400 active:cursor-grabbing"><GripVertical size={16} /></button>}
                <button
                  type="button"
                  disabled={!schema?.collapsible}
                  aria-expanded={!closed}
                  className="
                    min-w-0 flex-1 text-left
                  "
                  onClick={() =>
                    setCollapsed(previous => ({
                      ...previous,
                      [collection.ids[index]]: !closed,
                    }))
                  }
                >
                  <span className="
                    block truncate text-xs
                    font-semibold
                  ">
                    {title}
                  </span>

                  {subtitle !== undefined && (
                    <span className="
                      block truncate text-[10px]
                      text-[#888]
                    ">
                      {String(subtitle)}
                    </span>
                  )}
                </button>

                {schema?.sortable && (
                  <>
                    <button
                      type="button"
                      title="Move up"
                      aria-label="Move up"
                      className={lightButton}
                      disabled={index === 0}
                      onClick={() => move(index, -1)}
                    >
                      ?
                    </button>

                    <button
                      type="button"
                      title="Move down"
                      aria-label="Move down"
                      className={lightButton}
                      disabled={index === items.length - 1}
                      onClick={() => move(index, 1)}
                    >
                      ?
                    </button>
                  </>
                )}

                <button
                  type="button"
                  className="
                    px-2 text-xs text-red-500
                    hover:text-red-600
                    disabled:opacity-40
                  "
                  disabled={
                    items.length <=
                    (schema?.minItems ?? 0)
                  }
                  onClick={() => {
                    collection.remove(index)
                    onChange(
                      items.filter(
                        (_, i) => i !== index,
                      ),
                    )
                  }}
                >
                  Remove
                </button>
              </div>

              {!closed && (
                <div className="
                  space-y-2 pb-3 pl-6
                ">
                  <VisualValueEditor
                    depth={depth + 1}
                    schema={schema?.items}
                    value={item}
                    onChange={next =>
                      onChange(
                        items.map(
                          (current, i) =>
                            i === index
                              ? next
                              : current,
                        ),
                      )
                    }
                  />

                  {schema?.duplicable && (
                    <button
                      type="button"
                      disabled={!canAdd}
                      className={lightButton}
                      onClick={() => {
                        const next = [...items]

                        next.splice(
                          index + 1,
                          0,
                          structuredClone(item),
                        )

                        collection.insert(index + 1)
                        onChange(next)
                      }}
                    >
                      Duplicate
                    </button>
                  )}
                </div>
              )}
            </div>
          )
        })}

        <button
          type="button"
          disabled={!canAdd}
          className={`
            ${lightButton}
            w-full border-dashed
          `}
          onClick={() => { collection.insert(items.length); onChange([...items, visualInitial(schema?.items)]) }}
        >
          + {schema?.add_label ?? 'Add item'}
        </button>
      </div>
    )
  }

  if (type === 'object') {
    const entries = getObject(value)

    const fixed = schema?.properties ?? {}

    const scope = {
      ...Object.fromEntries(
        Object.entries(fixed).map(
          ([name, field]) => [
            name,
            visualInitial(field),
          ],
        ),
      ),
      ...entries,
    }

    const names =
      schema?.additionalProperties === false
        ? Object.keys(fixed)
        : [...new Set([
          ...Object.keys(fixed),
          ...Object.keys(entries),
        ])]

    return (
      <div className="min-w-0 space-y-3">
        {names.map(key => {
          const field = resolveFieldSchema(
            fixed[key],
            scope,
          )

          if (
            !matchesCondition(
              field?.visible_if,
              scope,
            )
          ) return null

          const disabled =
            field?.readOnly === true ||
            (
              !!field?.disabled_if &&
              matchesCondition(
                field.disabled_if,
                scope,
              )
            )

          return (
            <fieldset
              key={key}
              disabled={disabled}
              className="
                min-w-0 space-y-1.5
                disabled:opacity-60
              "
            >
              <div className="
                flex items-center
                justify-between gap-2
              ">
                <span className="
                  break-all text-xs font-medium
                ">
                  {field?.title ?? titleize(key)}
                </span>

                {!fixed[key] && (
                  <button
                    type="button"
                    className="
                      text-xs text-red-500
                    "
                    onClick={() => {
                      const next = { ...entries }
                      delete next[key]
                      onChange(next)
                    }}
                  >
                    Remove
                  </button>
                )}
              </div>

              <VisualValueEditor
                depth={depth + 1}
                schema={field}
                value={
                  entries[key] ??
                  visualInitial(field)
                }
                onChange={next => onChange(
                  reconcileSchemaRecord(fixed, {
                    ...entries,
                    [key]: next,
                  }),
                )}
              />

              {field?.description && (
                <p className="
                  text-[11px] text-[#888]
                ">
                  {field.description}
                </p>
              )}
            </fieldset>
          )
        })}

        {schema?.additionalProperties !== false && (
          <button
            type="button"
            className={lightButton}
            onClick={() => {
              const name = window.prompt(
                'Field name:',
              )?.trim()

              if (
                name &&
                /^[a-zA-Z_][a-zA-Z0-9_-]{0,63}$/.test(name) &&
                !['__proto__', 'constructor', 'prototype'].includes(name) &&
                !(name in entries) &&
                !(name in fixed)
              ) {
                onChange({
                  ...entries,
                  [name]: '',
                })
              }
            }}
          >
            + {schema?.add_label ?? 'Add field'}
          </button>
        )}
      </div>
    )
  }

  if (
    widget === 'select' ||
    schema?.options_from
  ) {
    return (
      <select
        aria-label={schema?.title}
        className={inputClass}
        value={String(value ?? '')}
        onChange={event =>
          onChange(
            schema?.enum?.find(
              option =>
                String(option) === event.target.value,
            ) ?? event.target.value,
          )
        }
      >
        <option value="">Choose...</option>

        {schema?.options ? schema.options.map(option => <option key={option.value} value={option.value}>{option.label}</option>) : (schema?.enum ?? []).map(
          (option, index) => (
            <option
              key={index}
              value={String(option)}
            >
              {String(option)}
            </option>
          ),
        )}
      </select>
    )
  }

  if (widget === 'boolean') {
    return <BooleanControl widget={schema?.widget} label={schema?.title ?? schema?.label ?? 'Toggle'}
      checked={value === true} disabled={schema?.readOnly === true || schema?.disabled === true} onChange={onChange} />
  }

  if (widget === 'textarea') {
    return (
      <textarea
        aria-label={schema?.title}
        rows={4}
        className={`${inputClass} resize-y`}
        value={String(value ?? '')}
        placeholder={schema?.placeholder}
        onChange={event =>
          onChange(event.target.value)
        }
      />
    )
  }

  const numeric = widget === 'number'

  const htmlType = numeric
    ? 'number'
    : ['date', 'email', 'url', 'color', 'time']
      .includes(schema?.format ?? '')
      ? schema?.format
      : 'text'

  return (
    <input
      type={htmlType}
      aria-label={schema?.title}
      disabled={schema?.disabled || schema?.readOnly}
      className={inputClass}
      value={String(value ?? '')}
      placeholder={schema?.placeholder}
      min={schema?.minimum}
      max={schema?.maximum}
      step={schema?.type === 'integer' ? 1 : 'any'}
      onChange={event => {
        const raw = event.target.value

        onChange(
          numeric
            ? raw === ''
              ? null
              : Number(raw)
            : raw,
        )
      }}
    />
  )
}

export function JsonField({ label, value, onChange, schema }: {
  label: string
  value: unknown
  onChange: (value: unknown) => void
  schema?: FieldSchema
}) {
  const { mode, changeMode, reset } = useFieldMode(value, visualInitial(schema), onChange)
  return <div className="group/field min-w-0 space-y-2">
    <FieldToolbar label={label} mode={mode} onModeChange={changeMode} onReset={reset} />
    {mode === 'expression' ? <ExpressionEditor value={value} onChange={onChange} multiline /> :
      <VisualValueEditor value={value} schema={schema} onChange={onChange} />}
  </div>
}

export function DynamicField({

  name,

  schema,

  value,

  onChange,

}: {

  name: string

  schema?: FieldSchema

  value: unknown

  onChange: (value: unknown) => void

}) {

  const label = schema?.title ?? schema?.label ?? titleize(name)

  if (schema?.allow_expression === false) {
    const fixedSchema = { ...schema, title: label }
    if (resolveWorkflowWidget(schema, value) === 'boolean') {
      return (
        <fieldset disabled={schema.readOnly === true || schema.disabled === true} className={`flex min-w-0 items-center gap-3 disabled:opacity-60 ${schema.boolean_align === 'left' || (resolveBooleanWidget(schema.widget) === 'checkbox' && schema.boolean_align !== 'right') ? 'flex-row-reverse' : ''}`}>
          <div className="min-w-0 flex-1">
            <span className="block text-[13px] font-medium text-[#303030] dark:text-[#f3f4f6]">{label}</span>
            {schema.description && <p className="mt-1 text-[11px] leading-4 text-[#888] dark:text-[#b8bec7]">{schema.description}</p>}
          </div>
          <VisualValueEditor schema={fixedSchema} value={value ?? visualInitial(schema)} onChange={onChange} />
        </fieldset>
      )
    }
    return (
      <div className="min-w-0 space-y-2">
        <SectionLabel>{label}</SectionLabel>

        <fieldset disabled={schema.readOnly === true || schema.disabled === true}>
          <VisualValueEditor
            schema={schema}
            value={
              value ??
              visualInitial(schema)
            }
            onChange={onChange}
          />
        </fieldset>

        {schema.description && (
          <p className="text-[11px] text-[#888]">
            {schema.description}
          </p>
        )}
      </div>
    )
  }

  return (
    <ExpressionEnabledDynamicField
      name={name}
      schema={schema}
      value={value}
      onChange={onChange}
    />
  )
}

function ExpressionEnabledDynamicField({
  name,
  schema,
  value,
  onChange,
}: {
  name: string
  schema?: FieldSchema
  value: unknown
  onChange: (value: unknown) => void
}) {
  const label = schema?.title ?? schema?.label ?? titleize(name)

  const type = schema?.type ?? (

    typeof value === 'number'

      ? 'number'

      : typeof value === 'boolean'

        ? 'boolean'

        : typeof value === 'object' && value !== null

          ? 'object'

          : 'string'

  )

  const fallback = defaultValue(schema)

  const effective = value ?? fallback

  const { mode, changeMode, reset } = useFieldMode(

    value,

    fallback,

    onChange,

  )

  const description = schema?.description && (

    <span className="mt-1 block text-[11px] leading-4 text-[#888] dark:text-[#b8bec7]">

      {schema.description}

    </span>

  )

  // Objects and arrays use their own JSON editor.

  if (type === 'object' || type === 'array') {

    return (

      <div>

        <JsonField

          label={label}

          value={effective ?? (type === 'array' ? [] : {})}
          schema={schema}

          onChange={onChange}

        />

        {description}

      </div>

    )

  }

  const showExpression = mode === 'expression'

  const toolbar = (

    <FieldToolbar

      label={label}

      mode={mode}

      onModeChange={changeMode}

      onReset={reset}

    />

  )

  const expressionControl = (

    <ExpressionEditor

      value={value}

      onChange={onChange}

      multiline={['prompt', 'system_prompt'].includes(name)}

    />

  )

  if (schema?.enum?.length) {

    return (

      <div className="group/field min-w-0">

        {toolbar}

        {showExpression ? expressionControl : (

          <div className="relative">

            <select

              aria-label={label}

              className={`${inputClass} appearance-none pr-10`}

              value={String(effective ?? '')}

              onChange={event => {

                onChange(

                  schema.enum?.find(

                    option => String(option) === event.target.value,

                  ) ?? event.target.value,

                )

              }}

            >

              <option value="">Choose…</option>

              {schema.enum.map(option => (

                <option key={String(option)} value={String(option)}>

                  {titleize(String(option))}

                </option>

              ))}

            </select>

            <ChevronDown

              size={16}

              className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-[#888]"

            />

          </div>

        )}

        {description}

      </div>

    )

  }

  if (type === 'boolean' || resolveWorkflowWidget(schema, effective) === 'boolean') {
    const left = schema?.boolean_align === 'left' || (schema?.boolean_align !== 'right' && resolveBooleanWidget(schema?.widget) === 'checkbox')
    const disabled = schema?.disabled === true || schema?.readOnly === true
    return <fieldset disabled={disabled} className="group/field min-w-0 disabled:opacity-60">
      <div className={`flex min-h-10 min-w-0 items-center gap-3 ${left ? '' : 'flex-row-reverse'}`}>
        {!showExpression && <BooleanControl widget={schema?.widget} label={label} checked={effective === true} onChange={onChange} disabled={disabled} />}
        <div className="min-w-0 flex-1">{toolbar}{description}</div>
      </div>
      {showExpression && <div className="mt-2">{expressionControl}</div>}
    </fieldset>
  }

  if (['prompt', 'system_prompt', 'image_urls'].includes(name)) {

    return (

      <div className="group/field min-w-0">

        {toolbar}

        {showExpression ? expressionControl : (

          <textarea

            rows={name === 'system_prompt' ? 3 : 4}

            aria-label={label}

            className={`${inputClass} resize-y`}

            value={String(effective ?? '')}

            placeholder={

              name === 'image_urls'

                ? 'e.g. https://example.com/image.jpeg'

                : name === 'prompt'

                  ? "What's in this image?"

                  : undefined

            }

            onChange={event => onChange(event.target.value)}

          />

        )}

        {description}

      </div>

    )

  }

  const numeric = type === 'number' || type === 'integer'

  return (

    <div className="group/field min-w-0">

      {toolbar}

      {showExpression ? expressionControl : (

        <input

          aria-label={label}

          type={numeric ? 'number' : 'text'}

          min={schema?.minimum}

          max={schema?.maximum}

          step={type === 'integer' ? 1 : undefined}

          className={inputClass}

          value={String(effective ?? '')}

          onChange={event => {

            if (numeric) {

              const raw = event.target.value

              onChange(raw === '' ? null : Number(raw))

            } else {

              onChange(event.target.value)

            }

          }}

        />

      )}

      {description}

    </div>

  )

}

export function ProviderModelField({

  provider,

  action,

  value,

  onChange,

}: {

  provider: 'OpenAI' | 'Gemini'

  action: string

  value: string

  onChange: (value: string) => void

}) {

  const options = provider === 'Gemini'

    ? modelsForGeminiAction(action)

    : modelsForOpenAIAction(action)

  const known = options.some(option => option.id === value)

  const [mode, setMode] = useState<'list' | 'custom'>(

    known ? 'list' : 'custom',

  )

  useEffect(() => {

    setMode(

      options.some(option => option.id === value)

        ? 'list'

        : 'custom',

    )

  }, [action, value])

  const selected = options.find(option => option.id === value)

  return (

    <div className="space-y-2">

      <SectionLabel>Model</SectionLabel>

      <div className="flex overflow-hidden rounded-lg border border-[#dedede] bg-white focus-within:border-[#9461fc] focus-within:ring-2 focus-within:ring-[#9461fc]/10 dark:border-[#374151] dark:bg-cl-dark-panel">

        <select

          aria-label="Model source"

          className="w-[112px] shrink-0 border-0 border-r border-[#e3e3e3] bg-[#fafafa] px-3 text-[12px] outline-none dark:border-[#374151] dark:bg-[#1f2937]"

          value={mode}

          onChange={event => {

            const next = event.target.value as 'list' | 'custom'

            setMode(next)

            if (next === 'list' && options.length > 0) {

              onChange(options[0].id)

            }

          }}

        >

          <option value="list">From list</option>

          <option value="custom">By model ID</option>

        </select>

        {mode === 'list' ? (

          <select

            aria-label={`${provider} model`}

            className="min-h-10 min-w-0 flex-1 border-0 bg-white px-3 py-2 text-[13px] outline-none dark:bg-cl-dark-panel dark:text-white"

            value={known ? value : options[0]?.id ?? ''}

            onChange={event => onChange(event.target.value)}

          >

            {options.map(option => (

              <option key={option.id} value={option.id}>

                {option.label}

              </option>

            ))}

          </select>

        ) : (

          <input

            aria-label={`Custom ${provider} model ID`}

            className="min-h-10 min-w-0 flex-1 border-0 bg-transparent px-3 py-2 font-mono text-[12px] outline-none dark:text-white"

            value={value}

            placeholder={

              provider === 'Gemini'

                ? 'Enter Gemini model ID'

                : 'Enter OpenAI model ID'

            }

            onChange={event => onChange(event.target.value)}

          />

        )}

      </div>

      <p className="text-[11px] leading-4 text-[#888] dark:text-[#b8bec7]">

        {selected?.description ??

          `Use an exact model ID available to the configured ${provider} API project.`}

      </p>

    </div>

  )

}

/** Schema-driven forms for settings and other fixed-value UI. */
export function DynamicForm({ schema, values, onChange, disabled = false, className = 'space-y-4' }: {
  schema: Record<string, FieldSchema>
  values: Record<string, unknown>
  onChange: (name: string, value: unknown) => void
  disabled?: boolean
  className?: string
}) {
  const scope = { ...Object.fromEntries(Object.entries(schema).map(([name, field]) => [name, field.default])), ...values }
  return <div className={className}>
    {Object.entries(schema).map(([name, original]) => {
      const field = resolveFieldSchema(original, scope) ?? original
      if (!matchesCondition(field.visible_if, scope)) return null
      const locked = disabled || field.disabled === true || field.readOnly === true || (!!field.disabled_if && matchesCondition(field.disabled_if, scope))
      return <fieldset key={name} disabled={locked} className="min-w-0 disabled:opacity-60">
        <DynamicField name={name} schema={{ ...field, allow_expression: field.allow_expression ?? false }} value={scope[name]} onChange={next => { if (!locked) onChange(name, next) }} />
      </fieldset>
    })}
  </div>
}

/** Translate stored form field definitions into the shared field schema. */
export function formFieldSchema(field: FormField): FieldSchema {
  const kind = field.type
  return {
    title: `${field.label || field.name}${field.required ? ' *' : ''}`,
    description: field.description,
    type: kind === 'checkbox' ? 'boolean' : kind === 'number' ? 'number' : isUploadType(kind) ? 'object' : 'string',
    widget: kind === 'checkbox' ? (field.widget ?? 'toggle') : kind === 'textarea' ? 'textarea' : kind === 'tags' ? 'tags' : kind === 'select' ? 'select' : isUploadType(kind) ? 'media_upload' : undefined,
    boolean_align: field.boolean_align,
    placeholder: field.placeholder,
    default: formDefault(field),
    format: ['email', 'url', 'date'].includes(kind) ? kind : undefined,
    options: kind === 'select' ? (field.options ?? []).map(normalizeOption) : undefined,
    media_kind: isUploadType(kind) ? kind : undefined,
    allow_expression: false,
  }
}

export function normalizeFormFieldValue(field: FormField, value: unknown): FormValue {
  if (field.type === 'checkbox') return value === true
  if (field.type === 'number') return typeof value === 'number' && Number.isFinite(value) ? value : null
  if (isUploadType(field.type)) return value && typeof value === 'object' ? value as FormValue : null
  return typeof value === 'string' ? value : ''
}
