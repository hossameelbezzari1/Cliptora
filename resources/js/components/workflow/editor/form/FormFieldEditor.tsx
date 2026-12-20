import { useEffect, useState } from 'react'
import { api } from '../../../../lib/api'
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

import { DynamicForm, useCollectionMove, type FieldSchema } from '../WorkflowNodeFields'
import { FormValueInput } from './FormValueInput'

import {
  FIELD_TYPES,
  isUploadType,
  createField, fieldError, readFields, readValues, uniqueName, updateFormField,
  buttonClass,
  inputClass,
  labelClass,
  normalizeOption,
  type FormField,
  type FormOptionCatalog,
  type FormOptionFilter,
  type FormFieldType,
} from './formTypes'

type Props = {
  field: FormField
  toggles: FormField[]
  fieldSchema?: Record<string, FieldSchema>
  dragHandle?: ReturnType<ReturnType<typeof useCollectionMove>['handle']>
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
  toggles,
  fieldSchema,
  dragHandle,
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
  const [controller] = Object.keys(field.disabled_if ?? {})

  const update = (
    changes: Partial<FormField>,
  ) => onChange({
    ...field,
    ...changes,
  })

  const setType = (
    type: FormFieldType | 'select_pickle' | 'select_database',
  ) => {
    const source = type === 'select_pickle' ? 'youtube_pickle_accounts' as const
      : type === 'select_database' ? { type: 'database' as const, table: '', label_column: '', value_column: '', filters: [] }
      : undefined
    const fieldType: FormFieldType = source ? 'select' : type as FormFieldType
    onChange({
      ...field,
      type: fieldType,
      default: fieldType === 'checkbox'
        ? false
        : null,
      options: fieldType === 'select' && !source
        ? ['Option 1']
        : undefined,
      option_source: source,
      widget: fieldType === 'checkbox' ? field.widget : undefined,
      boolean_align: fieldType === 'checkbox' ? field.boolean_align : undefined,
    })
  }

  const source = typeof field.option_source === 'object' ? field.option_source : undefined
  const mode = source ? 'database' : field.option_source === 'youtube_pickle_accounts' ? 'pickle' : 'manual'
  const [catalog, setCatalog] = useState<FormOptionCatalog>({})
  const [catalogError, setCatalogError] = useState('')
  const [catalogLoading, setCatalogLoading] = useState(false)
  useEffect(() => {
    if (!expanded || mode !== 'database') return
    let active = true
    setCatalogLoading(true)
    setCatalogError('')
    void api<{tables: FormOptionCatalog}>('/workflows/form-options/catalog').then(result => {
      if (active) setCatalog(result.tables)
    }).catch(() => {
      if (active) setCatalogError('Unable to load data sources.')
    }).finally(() => { if (active) setCatalogLoading(false) })
    return () => { active = false }
  }, [expanded, mode])
  const columns = catalog[source?.table ?? '']?.columns ?? []
  const updateSource = (changes: Partial<NonNullable<typeof source>>) => {
    if (source) update({ option_source: { ...source, ...changes }, default: null })
  }
  const changeFilter = (i: number, changes: Partial<FormOptionFilter>) => {
    if (source) updateSource({ filters: (source.filters ?? []).map((f, j) => i === j ? { ...f, ...changes } : f) })
  }

  return (
    <section className="min-w-0">
      <div className="flex min-w-0 items-center gap-2 py-2.5">
        {dragHandle && <button type="button" {...dragHandle} title="Drag to reorder" aria-label={`Move ${field.label || field.name}`} className="shrink-0 cursor-grab p-1 text-slate-400 active:cursor-grabbing"><GripVertical size={16}/></button>}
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
              {field.name} · {field.type}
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
          space-y-3 pb-3 pl-6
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
              value={field.option_source === 'youtube_pickle_accounts' ? 'select_pickle' : typeof field.option_source === 'object' ? 'select_database' : field.type}
              onChange={event =>
                setType(
                  event.target.value as FormFieldType | 'select_pickle' | 'select_database'
                )
              }
              className={inputClass}
            >
              {FIELD_TYPES.map(type => (
                <option key={type} value={type}>
                  {type === 'date' ? 'Date picker' : type.charAt(0).toUpperCase() + type.slice(1)}
                </option>
              ))}
              <option value="select_pickle">Select · YouTube .pkl accounts</option>
              <option value="select_database">Select · Database table</option>
            </select>
          </label>

          <DynamicForm
            schema={Object.fromEntries(Object.entries(fieldSchema ?? {}).filter(([name]) => ['widget', 'boolean_align', 'description'].includes(name)))}
            values={field}
            onChange={(name, value) => update({ [name]: value } as Partial<FormField>)}
            className="space-y-3"
          />

          {[
            'text',
            'textarea',
            'number',
            'email',
            'url',
            'tags',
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
            <div className="space-y-3">
              <label className="block space-y-1.5">
                <span className={labelClass}>Options Source</span>
                <select className={inputClass} value={mode} onChange={e => {
                  const next = e.target.value
                  update({ default: null, options: next === 'manual' ? [{ label: 'Option 1', value: 'option_1' }] : [],
                    option_source: next === 'database' ? { type: 'database', table: '', label_column: '', value_column: '', filters: [] } : next === 'pickle' ? 'youtube_pickle_accounts' : undefined })
                }}>
                  <option value="manual">Manual</option>
                  <option value="database">Database</option>
                  <option value="pickle">YouTube .pkl accounts</option>
                </select>
              </label>
              {mode === 'manual' && <>
                <div className="grid grid-cols-[1fr_1fr_32px] gap-2"><span className={labelClass}>Label</span><span className={labelClass}>Value</span><span /></div>
                {(field.options ?? []).map((raw, i) => {
                  const option = normalizeOption(raw)
                  const change = (changes: Partial<typeof option>) => {
                    const next = { ...option, ...changes }
                    update({ options: (field.options ?? []).map((o, j) => i === j ? next : o), default: field.default === option.value ? next.value : field.default })
                  }
                  return <div key={i} className="grid grid-cols-[1fr_1fr_32px] items-center gap-2">
                    <input className={inputClass} aria-label="Option label" value={option.label} onChange={e => change({ label: e.target.value })}/>
                    <input className={inputClass} aria-label="Option value" value={option.value} onChange={e => change({ value: e.target.value })}/>
                    <button type="button" className={buttonClass} aria-label="Remove option" onClick={() => update({ options: (field.options ?? []).filter((_, j) => i !== j), default: field.default === option.value ? null : field.default })}><Trash2 size={14}/></button>
                  </div>
                })}
                <button type="button" className={`${buttonClass} w-full`} onClick={() => update({ options: [...(field.options ?? []), { label: '', value: '' }] })}><Plus size={14}/> Add Option</button>
              </>}
              {source && <>
                <label className="block space-y-1.5"><span className={labelClass}>Table</span>
                  <select className={inputClass} disabled={catalogLoading} value={source.table} onChange={e => {
                    const table = e.target.value
                    const cols = catalog[table]?.columns ?? []
                    updateSource({ table, label_column: cols[0] ?? '', value_column: cols[0] ?? '', filters: [] })
                  }}><option value="">Select table</option>{Object.entries(catalog).map(([name, config]) => <option key={name} value={name}>{config.label}</option>)}</select>
                </label>
                {catalogLoading && <p className="text-xs text-slate-500">Loading tables...</p>}
                {catalogError && <p role="alert" className="text-xs text-red-500">{catalogError}</p>}
                <div className="grid grid-cols-2 gap-2">
                  {(['label_column', 'value_column'] as const).map(key => <label key={key} className="min-w-0 space-y-1.5"><span className={labelClass}>{key === 'label_column' ? 'Label Column' : 'Value Column'}</span><select className={inputClass} value={source[key]} onChange={e => updateSource({ [key]: e.target.value })}><option value="">Select column</option>{columns.map(c => <option key={c} value={c}>{c}</option>)}</select></label>)}
                </div>
                <div className="flex items-center justify-between"><span className={labelClass}>Filters</span><button type="button" className={buttonClass} disabled={!columns.length} onClick={() => updateSource({ filters: [...(source.filters ?? []), { column: columns[0] ?? '', operator: 'eq', value: '' }] })}><Plus size={14}/> Add Filter</button></div>
                {(source.filters ?? []).map((filter, i) => <div key={i} className="space-y-2">
                  <div className="flex gap-2"><select className={inputClass} value={filter.column} onChange={e => changeFilter(i, { column: e.target.value })}>{columns.map(c => <option key={c} value={c}>{c}</option>)}</select><button type="button" aria-label="Remove filter" className={buttonClass} onClick={() => updateSource({ filters: (source.filters ?? []).filter((_, j) => j !== i) })}><Trash2 size={14}/></button></div>
                  <div className="grid grid-cols-2 gap-2"><select className={inputClass} value={filter.operator} onChange={e => changeFilter(i, { operator: e.target.value as FormOptionFilter['operator'] })}><option value="eq">Equals</option><option value="ne">Not equals</option><option value="contains">Contains</option></select><input className={inputClass} value={filter.value} placeholder="Value" onChange={e => changeFilter(i, { value: e.target.value })}/></div>
                </div>)}
              </>}
            </div>
          )}

          {!isUploadType(field.type) && !field.option_source && <div className="space-y-1.5">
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

          {fieldSchema?.required && <DynamicForm schema={{ required: fieldSchema.required }} values={field} onChange={(_, value) => update({ required: value === true })} />}

          {(toggles.length > 0 || controller) && (
            <div className="flex items-end gap-2">
              <label className="min-w-0 flex-1 space-y-1.5">
                <span className={labelClass}>Enable when</span>
                <select
                  className={inputClass}
                  value={controller ?? ''}
                  onChange={event => {
                    const name = event.target.value
                    update({ disabled_if: name ? { [name]: false } : null })
                  }}
                >
                  <option value="">Always enabled</option>
                  {toggles.map(toggle => (
                    <option key={toggle.name} value={toggle.name}>{toggle.label || toggle.name}</option>
                  ))}
                </select>
              </label>
              {controller && (
                <select
                  aria-label="Required toggle state"
                  className={`${inputClass} !w-auto`}
                  value={field.disabled_if?.[controller] ? 'off' : 'on'}
                  onChange={event => update({ disabled_if: { [controller]: event.target.value === 'off' } })}
                >
                  <option value="on">is on</option>
                  <option value="off">is off</option>
                </select>
              )}
            </div>
          )}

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

/** Reusable collection widget for schemas containing user-defined form fields. */
export function FormFieldCollection({ name, values, valuesKey, title, addLabel, maxItems = 100, fieldSchema, collectionSchema, onChange }: {
  name: string; values: Record<string, unknown>; valuesKey?: string; title: string; addLabel: string; maxItems?: number;
  fieldSchema?: Record<string, FieldSchema>
  collectionSchema?: FieldSchema
  onChange: (patch: Record<string, unknown>) => void
}) {
  const fields = readFields(values[name])
  const toggles = fields.filter(field => field.type === 'checkbox')
  const testValues = readValues(valuesKey ? values[valuesKey] : undefined)
  const collection = useCollectionMove(fields.length, collectionSchema)
  const [expanded, setExpanded] = useState<number | null>(collection.ids[0] ?? null)

  const errors = fields.map(
    field => fieldError(field, fields),
  )

  const setFields = (
    next: FormField[],
  ) => onChange({ [name]: next })

  function updateField(index: number, next: FormField) {
    const previous = fields[index]
    const patch: Record<string, unknown> = { [name]: updateFormField(fields, index, next) }
    if (valuesKey && (previous.name !== next.name || previous.type !== next.type)) {
      const values = { ...testValues }
      delete values[previous.name]
      patch[valuesKey] = values
    }
    onChange(patch)
  }
  function removeField(index: number) {
    const patch: Record<string, unknown> = { [name]: updateFormField(fields, index) }
    if (valuesKey && fields[index]) {
      const values = { ...testValues }
      delete values[fields[index].name]
      patch[valuesKey] = values
    }
    const removedId = collection.ids[index]
    collection.remove(index)
    onChange(patch)
    if (expanded === removedId) setExpanded(null)
  }

  function addField() {
    if (fields.length >= maxItems) return

    collection.insert(fields.length)
    setFields([
      ...fields,
      createField(fields),
    ])

    setExpanded(collection.ids[fields.length])
  }

  function duplicateField(index: number) {
    if (fields.length >= maxItems) return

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

    collection.insert(index + 1)
    setFields(next)
    setExpanded(collection.ids[index + 1])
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

    if (!collection.move(index, destination)) return
    setFields(next)
  }

  return (
        <div className="space-y-3">

          <div className="
            flex items-center justify-between
          ">
            <span className="
              text-xs font-semibold
            ">
              {title}
            </span>

            <span className="
              text-[11px] text-slate-400
            ">
              {fields.length} / {maxItems}
            </span>
          </div>

          {fields.map((field, index) => (
            <div key={collection.ids[index]} {...collection.row(index, (from, to) => moveField(from, to - from))}>
            <FormFieldEditor
              dragHandle={collection.enabled ? collection.handle(index) : undefined}
              field={field}
              toggles={toggles.filter(toggle => toggle !== field)}
              fieldSchema={fieldSchema}
              index={index}
              count={fields.length}
              expanded={expanded === collection.ids[index]}
              error={errors[index]}
              onToggle={() =>
                setExpanded(
                  expanded === collection.ids[index]
                    ? null
                    : collection.ids[index],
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
            </div>
          ))}

          {fields.length === 0 && (
            <div className="
              py-4 text-center text-xs text-slate-400
            ">
              No fields configured.
            </div>
          )}

          <button
            type="button"
            disabled={fields.length >= maxItems}
            onClick={addField}
            className={`
              flex min-h-9 w-full items-center gap-2 text-xs text-slate-600 hover:text-violet-600 disabled:opacity-50 dark:text-slate-300
            `}
          >
            <Plus size={16} />
            {addLabel}
          </button>

        </div>
  )
}
