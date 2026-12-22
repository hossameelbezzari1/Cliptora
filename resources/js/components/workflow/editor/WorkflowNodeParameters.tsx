import { useEffect, useState } from 'react'

import {
  Braces,
  Eye,
  FlaskConical,
  List,
} from 'lucide-react'

import { Tabs } from '../../ui/Tabs'
import { CodeEditor } from '../../ui/CodeEditor'

import {
  DynamicForm,
  matchesCondition,
  type FieldSchema,
} from './WorkflowNodeFields'

import { FormFieldCollection } from './form/FormFieldEditor'
import { formDraftPath } from './form/formDraft'

import {
  readFields,
  readValues,
  fieldError,
} from './form/formTypes'

import { FormSubmissionDialog } from '../runs/FormSubmissionDialog'
import type { WorkflowStudioState } from '../useWorkflowStudio'
import { getNodeUI } from '../nodeRegistry'
import { WorkflowSchemaParameters } from './WorkflowSchemaParameters'
import { WorkflowMediaField } from './WorkflowMediaField'

import {
  WorkflowDynamicParameters,
  type DynamicParameterSchema,
} from './WorkflowDynamicParameters'

/* =========================================
   Types
========================================= */

type Props = {
  activeTab?: string
  onTabChange?: (tab: string) => void
  studio: WorkflowStudioState
  inputValue?: unknown
  onManageCredentials?: () => void
  isManualTrigger: boolean
  hasAgentModel: boolean
}

type Panel = {
  widget: string

  fields_from?: string
  value_from?: string
  schema_from?: string

  title?: string
  description?: string

  editable?: boolean
  copyable?: boolean
  pasteable?: boolean
  formattable?: boolean
  validate?: boolean

  indent?: number
  height?: number

  apply_mode?: 'manual' | 'automatic'

  title_from?: string
  description_from?: string
  submit_label_from?: string
  enabled_from?: string
  return_tab?: string
}

type EditorTab = {
  id: string
  label: string
  icon?: string
  fields?: string[]
  panels?: Panel[]
}

type EditorField = FieldSchema & {
  values_key?: string
  fields_from?: string
}

type JsonPanelProps = {
  panel: Panel
  schema?: EditorField
  value: unknown
  onChange: (value: unknown) => void
}

/* =========================================
   Schema
========================================= */

function schemaProperties(
  value: unknown,
): Record<string, DynamicParameterSchema> {
  if (
    !value ||
    typeof value !== 'object' ||
    Array.isArray(value)
  ) {
    return {}
  }

  const properties = (
    value as Record<string, unknown>
  ).properties

  if (
    !properties ||
    typeof properties !== 'object' ||
    Array.isArray(properties)
  ) {
    return {}
  }

  return properties as Record<
    string,
    DynamicParameterSchema
  >
}

export function readEditorSchema(
  schema: unknown,
): {
  tabs: EditorTab[]
  execute_tab?: string
} {
  const editor = (
    schema as {
      editor?: {
        tabs?: EditorTab[]
        execute_tab?: string
      }
    } | undefined
  )?.editor

  const tabs = Array.isArray(editor?.tabs)
    ? editor.tabs.filter(
      tab =>
        typeof tab?.id === 'string' &&
        typeof tab.label === 'string',
    )
    : []

  return {
    tabs,
    execute_tab: editor?.execute_tab,
  }
}

/* =========================================
   Tab Icons
========================================= */

const tabIcons = {
  eye: Eye,
  list: List,
  braces: Braces,
  json: Braces,
  'flask-conical': FlaskConical,
}

/* =========================================
   Shared JSON Panel Binding
========================================= */

function JsonPanel({
  panel,
  schema,
  value,
  onChange,
}: JsonPanelProps) {
  const indent = panel.indent ?? 2

  const serialized = JSON.stringify(
    value ??
    schema?.default ??
    (schema?.type === 'array' ? [] : {}),
    null,
    indent,
  )

  const [draft, setDraft] = useState(serialized)
  const [error, setError] = useState('')

  const readOnly = panel.editable === false

  const dirty = draft !== serialized

  useEffect(() => {
    setDraft(serialized)
    setError('')
  }, [serialized])

  function parse(text: string): unknown {
    const parsed: unknown = JSON.parse(text)

    if (panel.validate === false) {
      return parsed
    }

    if (
      schema?.type === 'array' &&
      !Array.isArray(parsed)
    ) {
      throw new Error('Expected a JSON array.')
    }

    if (
      schema?.type === 'object' &&
      (
        parsed === null ||
        typeof parsed !== 'object' ||
        Array.isArray(parsed)
      )
    ) {
      throw new Error('Expected a JSON object.')
    }

    if (
      schema?.type === 'string' &&
      typeof parsed !== 'string'
    ) {
      throw new Error('Expected a JSON string.')
    }

    if (
      schema?.type === 'number' &&
      typeof parsed !== 'number'
    ) {
      throw new Error('Expected a JSON number.')
    }

    if (
      schema?.type === 'boolean' &&
      typeof parsed !== 'boolean'
    ) {
      throw new Error('Expected a JSON boolean.')
    }

    if (
      Array.isArray(parsed) &&
      typeof schema?.maxItems === 'number' &&
      parsed.length > schema.maxItems
    ) {
      throw new Error(
        `Maximum ${schema.maxItems} items allowed.`,
      )
    }

    if (
      Array.isArray(parsed) &&
      schema?.items?.properties
    ) {
      const invalidItem = parsed.findIndex(
        item =>
          item === null ||
          typeof item !== 'object' ||
          Array.isArray(item),
      )

      if (invalidItem !== -1) {
        throw new Error(
          `Item ${invalidItem + 1} must be an object.`,
        )
      }
    }

    return parsed
  }

  function apply(text: string = draft) {
    if (readOnly) return

    try {
      const parsed = parse(text)

      onChange(parsed)

      setDraft(
        JSON.stringify(parsed, null, indent),
      )

      setError('')
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Invalid JSON.',
      )
    }
  }

  function updateDraft(text: string) {
    if (readOnly) return

    setDraft(text)

    try {
      const parsed = parse(text)

      setError('')

      if (panel.apply_mode === 'automatic') {
        onChange(parsed)
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Invalid JSON.',
      )
    }
  }

  function reset() {
    setDraft(serialized)
    setError('')
  }

  return (
    <div className="min-w-0 space-y-3">
      <CodeEditor
        value={draft}
        onChange={updateDraft}
        onSave={readOnly ? undefined : apply}

        language="json"
        languageLabel="JSON"

        label={panel.title ?? 'JSON'}
        description={panel.description}

        height={panel.height ?? 500}
        minHeight={200}
        maxHeight={900}
        tabSize={indent}

        readOnly={readOnly}

        showHeader
        showLanguage
        showLanguageSelector={false}

        showCopy={panel.copyable !== false}
        showEdit={!readOnly}
        showFormat={panel.formattable !== false}

        showWordWrap
        showLineNumbers
        showLineNumbersToggle
        showSearch
        showExpand
        showValidation
        showMoreActions

        autoIndent
        autoCloseBrackets

        storageKey="cliptora.workflow.json-editor"
      />

      {error && (
        <p
          role="alert"
          className="text-xs text-red-600 dark:text-red-400"
        >
          {error}
        </p>
      )}

      {!readOnly &&
        panel.apply_mode !== 'automatic' && (
          <div
            className="
              flex items-center justify-between gap-3
              border-t border-black/10 pt-3
              dark:border-white/10
            "
          >
            <span
              className={`
                text-xs
                ${error
                  ? 'text-red-600 dark:text-red-400'
                  : dirty
                    ? 'text-amber-600 dark:text-amber-400'
                    : 'text-emerald-600 dark:text-emerald-400'
                }
              `}
            >
              {error
                ? 'Invalid JSON'
                : dirty
                  ? 'Unsaved changes'
                  : 'All changes applied'}
            </span>

            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={!dirty}
                onClick={reset}
                className="
                  rounded-lg px-3 py-2 text-xs font-medium
                  text-neutral-600
                  hover:bg-black/5
                  disabled:opacity-40
                  dark:text-neutral-300
                  dark:hover:bg-white/5
                "
              >
                Reset
              </button>

              <button
                type="button"
                disabled={!dirty || Boolean(error)}
                onClick={() => apply()}
                className="
                  rounded-lg bg-neutral-900
                  px-4 py-2 text-xs font-medium text-white
                  hover:bg-neutral-700
                  disabled:cursor-not-allowed
                  disabled:opacity-40
                  dark:bg-white dark:text-neutral-900
                "
              >
                Apply JSON
              </button>
            </div>
          </div>
        )}
    </div>
  )
}

/* =========================================
   Schema Tabs
========================================= */

function SchemaTabs({
  studio,
  activeTab,
  onTabChange,
}: Pick<
  Props,
  'studio' | 'activeTab' | 'onTabChange'
>) {
  const {
    selected,
    selectedCatalog,
    updateSelectedSetting,
    updateSelectedSettings,
  } = studio

  const editor = readEditorSchema(
    selectedCatalog?.parameters_schema,
  )

  const [localTab, setLocalTab] = useState('')

  if (!selected || !editor.tabs.length) {
    return null
  }

  const values = selected.settings

  const properties = schemaProperties(
    selectedCatalog?.parameters_schema,
  ) as Record<string, EditorField>

  const tab =
    editor.tabs.find(
      item => item.id === (activeTab || localTab),
    ) ?? editor.tabs[0]

  const changeTab = (id: string) => {
    setLocalTab(id)
    onTabChange?.(id)
  }

  const dialogSettings = (panel: Panel) => ({
    ...values,

    fields:
      values[panel.fields_from ?? 'fields'],

    form_title:
      values[panel.title_from ?? 'form_title'],

    form_description:
      values[
      panel.description_from ??
      'form_description'
      ],

    submit_label:
      values[panel.submit_label_from ?? 'submit_label'],
  })

  return (
    <div className="min-w-0 space-y-4">
      <Tabs
        items={editor.tabs.map(item => ({
          value: item.id,
          label: item.label,
          icon:
            tabIcons[
            item.icon as keyof typeof tabIcons
            ],
        }))}
        value={tab.id}
        onChange={changeTab}
        variant="underline"
      />

      {/* Schema Fields */}

      {(tab.fields ?? []).map(name => {
        const field = properties[name]

        if (
          !field ||
          !matchesCondition(
            field.visible_if,
            values,
          )
        ) {
          return null
        }

        if (
          field.widget === 'form_field_collection'
        ) {
          return (
            <FormFieldCollection
              key={name}
              name={name}
              values={values}
              valuesKey={field.values_key}
              title={field.title ?? name}
              addLabel={field.add_label ?? 'Add item'}
              maxItems={field.maxItems}
              fieldSchema={field.items?.properties}
              collectionSchema={field}
              onChange={updateSelectedSettings}
            />
          )
        }

        if (
          field.widget === 'submission_values'
        ) {
          return (
            <FormSubmissionDialog
              key={name}
              embedded
              valuesOnly
              projectId={studio.projectId ?? 0}
              settings={{
                ...values,
                fields:
                  values[
                  field.fields_from ?? 'fields'
                  ],
              }}
              controlledValues={readValues(
                values[name],
              )}
              onValuesChange={next =>
                updateSelectedSetting(name, next)
              }
              working={studio.working}
              onClose={() => { }}
              onSubmit={async () => { }}
            />
          )
        }

        return (
          <DynamicForm
            key={name}
            schema={{
              [name]: field,
            }}
            values={values}
            onChange={updateSelectedSetting}
          />
        )
      })}

      {/* Schema Panels */}

      {editor.tabs.flatMap(section =>
        (section.panels ?? []).map(
          (panel, index) => {
            const key = `${section.id}:${index}`

            /* JSON / CodeEditor */

            if (
              panel.widget === 'json_editor' ||
              panel.widget === 'json' ||
              panel.widget === 'code'
            ) {
              const name = panel.value_from

              if (!name) {
                return null
              }

              return (
                <div
                  key={key}
                  hidden={section.id !== tab.id}
                >
                  <JsonPanel
                    panel={panel}
                    schema={
                      properties[
                      panel.schema_from ?? name
                      ]
                    }
                    value={values[name]}
                    onChange={next =>
                      updateSelectedSetting(
                        name,
                        next,
                      )
                    }
                  />
                </div>
              )
            }

            /* Submission Form */

            if (
              panel.widget === 'submission_form'
            ) {
              if (section.id !== tab.id) return null
              const settings = dialogSettings(panel)
              const draftPath = formDraftPath(studio.projectId, studio.activeId, selected.id)

              const fields = readFields(
                settings.fields,
              )

              const invalid = fields.some(field =>
                Boolean(
                  fieldError(field, fields),
                ),
              )

              return (
                <div
                  key={key}
                  hidden={section.id !== tab.id}
                >
                  <FormSubmissionDialog
                    key={(draftPath ?? selected.id) + JSON.stringify(fields)}
                    draftPath={draftPath}
                    embedded
                    projectId={
                      studio.projectId ?? 0
                    }
                    settings={settings}
                    working={
                      studio.working ||
                      values[
                      panel.enabled_from ??
                      'enabled'
                      ] === false ||
                      invalid
                    }
                    onClose={() =>
                      changeTab(
                        panel.return_tab ??
                        editor.tabs[0].id,
                      )
                    }
                    onSubmit={async next => {
                      await studio.executeFormStep(
                        selected.id,
                        next,
                      )
                    }}
                  />
                </div>
              )
            }

            return null
          },
        ),
      )}
    </div>
  )
}

/* =========================================
   Workflow Node Parameters
========================================= */

export function WorkflowNodeParameters({
  studio,
  activeTab,
  onTabChange,
  inputValue,
  onManageCredentials,
  hasAgentModel,
}: Props) {
  const {
    selected,
    selectedCatalog,
    updateSelectedSetting,
  } = studio

  if (!selected) {
    return null
  }

  const editor = readEditorSchema(
    selectedCatalog?.parameters_schema,
  )

  if (editor.tabs.length) {
    return (
      <SchemaTabs
        key={selected.id}
        studio={studio}
        activeTab={activeTab}
        onTabChange={onTabChange}
      />
    )
  }

  /* Node-specific Parameters */

  const CustomParameters =
    getNodeUI(selected.type)?.Parameters

  if (
    CustomParameters &&
    selected.type !== 'ai.agent'
  ) {
    return (
      <CustomParameters
        key={selected.id}
        node={selected}
        catalog={selectedCatalog}
        studio={studio}
        inputValue={inputValue}
        onChange={updateSelectedSetting}
        hasAgentModel={hasAgentModel}
        onManageCredentials={onManageCredentials}
      />
    )
  }

  const properties = schemaProperties(
    selectedCatalog?.parameters_schema,
  )

  const mediaInputs = (
    selectedCatalog?.inputs ?? []
  ).filter(
    input => input.type === 'media',
  )

  const usesDynamicCollection =
    selected.type !== 'ai.agent' &&
    Object.values(properties).some(
      field => field.widget === 'collection',
    )

  const usesGenericMedia =
    selected.type !== 'ai.agent' &&
    mediaInputs.length > 0

  if (
    usesGenericMedia ||
    usesDynamicCollection
  ) {
    return (
      <div className="space-y-5 pb-6">
        {mediaInputs.map(input => (
          <WorkflowMediaField
            key={`${selected.id}:${input.name}`}
            input={input}
            studio={studio}
          />
        ))}

        <WorkflowDynamicParameters
          key={`${selected.id}:schema`}
          schema={properties}
          values={selected.settings}
          inputData={inputValue}
          exclude={['source_id']}
          onChange={updateSelectedSetting}
        />
      </div>
    )
  }

  return (
    <WorkflowSchemaParameters
      key={selected.id}
      node={selected}
      catalog={selectedCatalog}
      studio={studio}
      inputValue={inputValue}
      onChange={updateSelectedSetting}
      hasAgentModel={hasAgentModel}
      onManageCredentials={onManageCredentials}
    />
  )
}
