
import { useEffect, useMemo, useState } from 'react'
import { useParams } from 'react-router-dom'

import {
  Variable,
  Layers3,
  Folder,
  Film,
  CalendarClock,
  Monitor,
  Plus,
  Code2,
} from 'lucide-react'

import { api } from '../../../lib/api'
import { useEditor } from '../../../stores/editorStore'

import { Drawer } from '../../ui/Drawer'

import {
  LibraryToolbar,
  ToolbarActions,
  type ToolbarAction,
} from '../../ui/LibraryToolbar'

import type {
  SearchFilterOption,
} from '../../ui/SearchFilter'

import type {
  SmartLibraryModel,
} from '../library/useSmartLibrary'

import {
  DefaultVariablesTab,
  defaultVariables,
  filterDefaultVariables,
  type VariableFilter,
} from '../library/DefaultVariablesTab'

import { CreateVariableTab } from '../library/CreateVariableTab'
import { ExpressionTesterTab } from '../library/ExpressionTesterTab'
import { SavedVariablesTab } from '../library/SavedVariablesTab'

// ==================================================
// Types
// ==================================================

type VariableDrawer =
  | 'create'
  | 'expression'
  | 'saved'
  | null

// ==================================================
// Filters
// ==================================================

const filters: SearchFilterOption<VariableFilter>[] = [
  {
    value: 'All',
    label: 'All',
    icon: <Layers3 size={14}/>,
  },
  {
    value: 'Project',
    label: 'Project',
    icon: <Folder size={14}/>,
  },
  {
    value: 'Media',
    label: 'Media',
    icon: <Film size={14}/>,
  },
  {
    value: 'Date/Time',
    label: 'Date/Time',
    icon: <CalendarClock size={14}/>,
  },
  {
    value: 'System',
    label: 'System',
    icon: <Monitor size={14}/>,
  },
  {
    value: 'Custom',
    label: 'Custom',
    icon: <Variable size={14}/>,
  },
]

// ==================================================
// Drawer configuration
// ==================================================

const drawerConfig = {
  create: {
    title: 'Create Variable',
    description: 'Create and configure custom variables',
    icon: <Plus size={20}/>,
  },

  expression: {
    title: 'Expression Tester',
    description: 'Evaluate variables and expressions',
    icon: <Code2 size={20}/>,
  },

  saved: {
    title: 'Saved Variables',
    description: 'Manage your custom variables',
    icon: <Variable size={20}/>,
  },
}

// ==================================================
// Variables Tab
// ==================================================

export function VariablesTab({
  library,
}: {
  library: SmartLibraryModel
}) {
  const { id } = useParams()

  const media = useEditor(state => state.media)

  // ==================================================
  // Project metadata
  // ==================================================

  const [projectMetadata, setProjectMetadata] =
    useState<Record<string, unknown> | null>(null)

  useEffect(() => {
    setProjectMetadata(null)

    if (!id || !/^\d+$/.test(id)) return

    let cancelled = false

    void api<Record<string, unknown>>(
      `/projects/${id}`,
    )
      .then(project => {
        if (!cancelled) {
          setProjectMetadata(project)
        }
      })
      .catch(() => {
        // Keep the existing context when metadata
        // is unavailable.
      })

    return () => {
      cancelled = true
    }
  }, [id])

  // ==================================================
  // Project context
  // ==================================================

  const projectContext = useMemo(() => {
    const base = library.context

    const meta = projectMetadata

    const selectedMedia = media.find(
      asset =>
        String(asset.id) ===
        String(library.selected?.media_id ?? ''),
    )

    const rawMedia = selectedMedia as unknown as
      Record<string, unknown> | undefined

    const fileName = String(
      rawMedia?.original_filename ??
      rawMedia?.file_name ??
      rawMedia?.filename ??
      rawMedia?.name ??
      '',
    )

    const numberOr = (
      raw: unknown,
      fallback: number,
    ) =>
      typeof raw === 'number' &&
      Number.isFinite(raw)
        ? raw
        : fallback

    const stringOr = (
      raw: unknown,
      fallback: string,
    ) =>
      typeof raw === 'string'
        ? raw
        : fallback

    const width = numberOr(
      meta?.width,
      base['project.width'],
    )

    const height = numberOr(
      meta?.height,
      base['project.height'],
    )

    return {
      ...base,

      'project.title': stringOr(
        meta?.title ?? meta?.name,
        base['project.title'],
      ),

      'project.description': stringOr(
        meta?.description,
        base['project.description'],
      ),

      'project.created_at': stringOr(
        meta?.created_at,
        base['project.created_at'],
      ),

      'project.updated_at': stringOr(
        meta?.updated_at,
        base['project.updated_at'],
      ),

      'project.width': width,

      'project.height': height,

      'project.resolution': `${width}\u00D7${height}`,

      'project.fps': numberOr(
        meta?.fps,
        base['project.fps'],
      ),

      'media.file_name':
        fileName || base['media.file_name'],

      'media.extension':
        fileName.includes('.')
          ? fileName.split('.').pop() ?? ''
          : base['media.extension'],
    }
  }, [
    library.context,
    library.selected?.media_id,
    media,
    projectMetadata,
  ])

  const model: SmartLibraryModel = {
    ...library,
    context: projectContext,
  }

  // ==================================================
  // Search and filters
  // ==================================================

  const [search, setSearch] = useState('')

  const [savedSearch, setSavedSearch] = useState('')

  const [filter, setFilter] =
    useState<VariableFilter>('All')

  // ==================================================
  // Drawer state
  // ==================================================

  const [activeDrawer, setActiveDrawer] =
    useState<VariableDrawer>(null)

  const [expressionOpen, setExpressionOpen] =
    useState(true)

  const currentDrawer = activeDrawer
    ? drawerConfig[activeDrawer]
    : null

  // ==================================================
  // Counts
  // ==================================================

  const savedVariables = library.all.filter(
    item => item.kind === 'variable',
  )

  const savedCount = savedVariables.length

  const visibleDefaults = filterDefaultVariables(
    search,
    filter,
  ).length

  const visibleSaved = savedVariables.filter(item => {
    const value = item.payload.value

    const displayed =
      value === null || value === undefined
        ? ''
        : typeof value === 'object'
          ? JSON.stringify(value)
          : String(value)

    const searchable = `
      ${item.name}
      ${displayed}
      ${String(item.payload.type ?? '')}
    `.toLowerCase()

    return searchable.includes(
      search.trim().toLowerCase(),
    )
  }).length

  const visibleCount =
    filter === 'Custom'
      ? visibleSaved
      : filter === 'All'
        ? visibleDefaults + visibleSaved
        : visibleDefaults

  // ==================================================
  // Drawer handlers
  // ==================================================

  const closeDrawer = () => {
    setActiveDrawer(null)
  }

  const openCreateDrawer = () => {
    setActiveDrawer('create')
  }

  const openExpressionDrawer = () => {
    setExpressionOpen(true)
    setActiveDrawer('expression')
  }

  const openSavedDrawer = () => {
    setSavedSearch(search)
    setActiveDrawer('saved')
  }

  const useReference = (reference: string) => {
    library.setExpression(reference)
    setExpressionOpen(true)
    setActiveDrawer('expression')
  }

  const testVariable = (name: string) => {
    useReference(`{{${name}}}`)
  }

  // ==================================================
  // Shared toolbar actions
  // ==================================================

  const toolbarActions: ToolbarAction[] = [
    {
      id: 'create',

      label: 'Create Variable',

      icon: <Plus size={17}/>,

      active: activeDrawer === 'create',

      opensDrawer: true,

      onClick: openCreateDrawer,
    },

    {
      id: 'expression',

      label: 'Expression Tester',

      icon: <Code2 size={16}/>,

      active: activeDrawer === 'expression',

      opensDrawer: true,

      onClick: openExpressionDrawer,
    },

    {
      id: 'saved',

      label: `Saved Variables (${savedCount})`,

      icon: <Variable size={17}/>,

      active: activeDrawer === 'saved',
      accent: true,

      opensDrawer: true,
      separatorBefore: true,

      onClick: openSavedDrawer,
    },
  ]

  // Drawer shortcuts switch the current view
  // instead of opening a second drawer.

  const drawerActions: ToolbarAction[] =
    toolbarActions.map(action => ({
      ...action,
      opensDrawer: false,
    }))

  // ==================================================
  // Render
  // ==================================================

  return (
    <section
      className="
        cl-vars
        relative

        flex w-full min-w-0 min-h-0
        flex-1 flex-col

        overflow-y-auto
        overflow-x-hidden

        overscroll-contain

        text-gray-900
        dark:text-white

        [scrollbar-width:thin]
        [scrollbar-color:var(--cl-scrollbar-thumb,#9ca3af)_transparent]
      "
      data-layout="single"
    >

      {/* Shared toolbar */}

      <LibraryToolbar<VariableFilter>
        search={search}
        onSearchChange={setSearch}

        placeholder="Search variables..."

        filter={{
          value: filter,
          onChange: setFilter,
          options: filters,
          defaultValue: 'All',
        }}

        count={visibleCount}
        countLabel="matching variables"

        actions={toolbarActions}

        disabled={activeDrawer !== null}
      />

      {/* Variables content */}

      <div
        className="
          relative z-0
          min-w-0 flex-1
          px-2 pt-1 pb-3
        "
      >

        {/* Built-in variables */}

        {filter !== 'Custom' && (
          <DefaultVariablesTab
            library={model}
            search={search}
            category={filter}
            onUse={useReference}
          />
        )}

        {/* Custom variables */}

        {(
          filter === 'Custom' ||
          (filter === 'All' && savedCount > 0)
        ) && (
          <SavedVariablesTab
            library={model}
            search={search}

            onTest={testVariable}
            onEditCopy={openCreateDrawer}

            compact
          />
        )}

      </div>

      {/* Variables drawer */}

      <Drawer
        open={activeDrawer !== null}
        onClose={closeDrawer}

        title={currentDrawer?.title}
        description={currentDrawer?.description}
        icon={currentDrawer?.icon}

        side="right"

        size={
          activeDrawer === 'expression'
            ? 'lg'
            : 'md'
        }

        closeOnEscape
        closeOnBackdrop

        actions={
          <ToolbarActions
            actions={drawerActions}
          />
        }

        footer={
          <div
            className="
              flex items-center
              justify-between gap-2

              text-[11px]
              text-gray-500
              dark:text-gray-400
            "
          >
            <span>
              {defaultVariables.length} built-in variables
            </span>

            <span>
              {savedCount} custom variables
            </span>
          </div>
        }
      >

        <div className="flex w-full min-w-0 flex-col gap-3">

          {/* Create variable */}

          {activeDrawer === 'create' && (
            <CreateVariableTab
              library={model}
            />
          )}

          {/* Expression tester */}

          {activeDrawer === 'expression' && (
            <ExpressionTesterTab
              library={model}

              open={expressionOpen}

              setOpen={setExpressionOpen}
            />
          )}

          {/* Saved variables */}

          {activeDrawer === 'saved' && (
            <>

              <LibraryToolbar
                search={savedSearch}
                onSearchChange={setSavedSearch}

                placeholder="Search saved variables..."

                topOffset={-16}
              />

              <SavedVariablesTab
                library={model}

                search={savedSearch}

                onTest={testVariable}
                onEditCopy={openCreateDrawer}

                compact
              />

            </>
          )}

        </div>

      </Drawer>

    </section>
  )
}
