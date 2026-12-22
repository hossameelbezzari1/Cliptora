
import { useMemo, useRef, useState } from 'react'

import {
  Captions,
  FileUp,
  Grid2X2,
  List,
  MoreVertical,
  Plus,
  Search,
  Sparkles,
  Star,
  Trash2,
  X,
  Layers3,
  FileText,
  ArrowDownWideNarrow,
  Copy,
} from 'lucide-react'

import { fileUrl } from '../../../lib/api'
import { useEditor } from '../../../stores/editorStore'

import type { MediaAsset } from '../../../types/index'

import { Drawer } from '../../ui/Drawer'

import {
  LibraryToolbar,
  ToolbarActions,
  type ToolbarAction,
} from '../../ui/LibraryToolbar'

import type {
  SearchFilterOption,
} from '../../ui/SearchFilter'

import { SubtitleEditorPanel } from '../library/SubtitleEditorPanel'
import { useSubtitlesLibrary } from '../library/useSubtitlesLibrary'

import {
  shortTime,
  type SubtitleCue,
  type SubtitleKind,
  type SubtitleStyle,
} from '../library/subtitleUtils'

// ==================================================
// Types
// ==================================================

type Filter =
  | 'All'
  | 'Drafts'
  | 'Auto Generated'
  | 'Imported'
  | 'Favorites'

type Sort =
  | 'newest'
  | 'oldest'
  | 'name'
  | 'duration'

type View = 'list' | 'grid'

type SubtitleDrawer =
  | 'editor'
  | 'new'
  | 'sort'
  | null

// ==================================================
// Filter options
// ==================================================

const filterOptions: SearchFilterOption<Filter>[] = [
  {
    value: 'All',
    label: 'All',
    icon: <Layers3 size={14}/>,
  },
  {
    value: 'Drafts',
    label: 'Drafts',
    icon: <FileText size={14}/>,
  },
  {
    value: 'Auto Generated',
    label: 'Auto Generated',
    icon: <Sparkles size={14}/>,
  },
  {
    value: 'Imported',
    label: 'Imported',
    icon: <FileUp size={14}/>,
  },
  {
    value: 'Favorites',
    label: 'Favorites',
    icon: <Star size={14}/>,
  },
]

const sortOptions: {
  value: Sort
  label: string
}[] = [
  {
    value: 'newest',
    label: 'Newest first',
  },
  {
    value: 'oldest',
    label: 'Oldest first',
  },
  {
    value: 'name',
    label: 'Name A–Z',
  },
  {
    value: 'duration',
    label: 'Longest first',
  },
]

// ==================================================
// Shared styles
// ==================================================

const iconButton = `
  inline-flex h-7 w-7 shrink-0

  items-center justify-center

  rounded-md

  border-0

  bg-transparent
  shadow-none

  text-gray-500
  dark:text-gray-400

  transition-colors

  hover:bg-gray-500/[0.07]
  dark:hover:bg-white/[0.07]

  hover:text-violet-600
  dark:hover:text-violet-300

  disabled:cursor-not-allowed
  disabled:opacity-40
`

const actionButton = `
  flex w-full min-w-0

  items-center gap-3

  rounded-lg

  border border-gray-200
  dark:border-white/10

  bg-transparent

  px-3 py-3

  text-left

  transition-colors

  hover:border-violet-400

  hover:bg-violet-500/[0.04]

  disabled:cursor-not-allowed
  disabled:opacity-40
`

// ==================================================
// Subtitle kind
// ==================================================

function kindLabel(kind: SubtitleKind): string {
  if (kind === 'auto')
    return 'Auto Generated'

  if (kind === 'imported')
    return 'Imported'

  if (kind === 'template')
    return 'Template'

  if (kind === 'manual')
    return 'Manual'

  return 'Draft'
}

function kindClass(kind: SubtitleKind): string {
  if (kind === 'auto')
    return `
      bg-violet-500/10
      text-violet-600
      dark:text-violet-300
    `

  if (kind === 'imported')
    return `
      bg-amber-500/10
      text-amber-700
      dark:text-amber-300
    `

  if (kind === 'template')
    return `
      bg-emerald-500/10
      text-emerald-700
      dark:text-emerald-300
    `

  if (kind === 'manual')
    return `
      bg-sky-500/10
      text-sky-700
      dark:text-sky-300
    `

  return `
    bg-gray-500/10
    text-gray-600
    dark:text-gray-300
  `
}

// ==================================================
// Subtitle thumbnail
// ==================================================

function SubtitleThumbnail({
  asset,
  className = '',
}: {
  asset?: MediaAsset
  className?: string
}) {
  return (
    <div
      className={`
        relative shrink-0

        overflow-hidden

        bg-[#172234]

        ${className}
      `}
    >
      {asset?.kind === 'image' ? (
        <img
          src={fileUrl(asset.id)}
          alt=""
          loading="lazy"
          draggable={false}
          className="h-full w-full object-cover"
        />
      ) : asset?.kind === 'video' ? (
        <video
          src={fileUrl(asset.id)}
          preload="metadata"
          muted
          playsInline
          className="h-full w-full object-cover"
        />
      ) : (
        <div
          className="
            grid h-full w-full

            place-items-center

            bg-gradient-to-br

            from-[#172845]
            to-[#271840]
          "
        >
          <Captions
            size={24}
            className="text-violet-300/80"
          />
        </div>
      )}

      <span
        className="
          absolute bottom-1 left-1

          rounded-md

          bg-black/30

          backdrop-blur-md

          p-1

          text-white
        "
      >
        <Captions size={12}/>
      </span>
    </div>
  )
}

// ==================================================
// Subtitles Tab
// ==================================================

export function SubtitlesTab({
  projectId,
  media,
}: {
  projectId: string
  media: MediaAsset[]
}) {
  const library = useSubtitlesLibrary(projectId)

  const upload = useRef<HTMLInputElement>(null)

  // ==================================================
  // State
  // ==================================================

  const [search, setSearch] =
    useState('')

  const [filter, setFilter] =
    useState<Filter>('All')

  const [sort, setSort] =
    useState<Sort>('newest')

  const [view, setView] =
    useState<View>('list')

  const [activeDrawer, setActiveDrawer] =
    useState<SubtitleDrawer>(null)

  const [message, setMessage] =
    useState('')

  const [pending, setPending] =
    useState(false)

  const [openMenuId, setOpenMenuId] =
    useState<string | null>(null)

  const selected = library.selected

  // ==================================================
  // Search, filter and sort
  // ==================================================

  const shown = useMemo(() => {
    const query = search.trim().toLowerCase()

    const docs = library.docs.filter(doc => {
      if (
        filter === 'Drafts' &&
        !['draft', 'manual'].includes(doc.kind)
      ) {
        return false
      }

      if (
        filter === 'Auto Generated' &&
        doc.kind !== 'auto'
      ) {
        return false
      }

      if (
        filter === 'Imported' &&
        doc.kind !== 'imported'
      ) {
        return false
      }

      if (
        filter === 'Favorites' &&
        !doc.favorite
      ) {
        return false
      }

      const text = [
        doc.title,
        doc.language,
        doc.tags.join(' '),

        doc.cues
          .map(cue => cue.text)
          .join(' '),
      ]
        .join(' ')
        .toLowerCase()

      return !query || text.includes(query)
    })

    docs.sort((a, b) => {
      if (sort === 'oldest')
        return a.updatedAt - b.updatedAt

      if (sort === 'name')
        return a.title.localeCompare(b.title)

      if (sort === 'duration') {
        const durationA = Math.max(
          0,
          ...a.cues.map(cue => cue.end),
        )

        const durationB = Math.max(
          0,
          ...b.cues.map(cue => cue.end),
        )

        return durationB - durationA
      }

      return b.updatedAt - a.updatedAt
    })

    return docs
  }, [
    library.docs,
    search,
    filter,
    sort,
  ])

  // ==================================================
  // Drawer handlers
  // ==================================================

  const closeDrawer = () => {
    setActiveDrawer(null)
  }

  const openNewDrawer = () => {
    setOpenMenuId(null)
    setActiveDrawer('new')
  }

  const openEditor = (id: string) => {
    library.setSelectedId(id)

    setOpenMenuId(null)
    setActiveDrawer('editor')
  }

  // ==================================================
  // Create subtitle
  // ==================================================

  function newDocument() {
    library.create()

    setFilter('All')
    setSearch('')
    setMessage('')
    setOpenMenuId(null)

    setActiveDrawer('editor')
  }

  // ==================================================
  // Import subtitle
  // ==================================================

  async function importDocument(
    file: File | null,
  ) {
    if (!file) return

    setPending(true)
    setMessage('')
    setOpenMenuId(null)

    try {
      await library.importFile(file)

      setFilter('All')
      setSearch('')

      setActiveDrawer('editor')
    } catch (error) {
      setMessage(
        error instanceof Error
          ? error.message
          : 'Could not import this file.',
      )
    } finally {
      setPending(false)

      if (upload.current) {
        upload.current.value = ''
      }
    }
  }

  // ==================================================
  // Add subtitle cue to timeline
  // ==================================================

  function addCueToTimeline(
    cue: SubtitleCue,
    style: SubtitleStyle,
  ): string {
    try {
      const state = useEditor.getState()

      const beforeIds = new Set(
        state.tracks
          .flatMap(track => track.clips)
          .map(clip => clip.client_id),
      )

      state.addTextClipAt(
        null,
        cue.start,
        'top',
      )

      const next = useEditor.getState()

      const created = next.tracks
        .flatMap(track => track.clips)
        .find(clip =>
          !beforeIds.has(clip.client_id) &&
          clip.type === 'text',
        )

      if (!created) {
        return `
          The Timeline could not place this cue.
          Check the layer limit or available space.
        `.trim()
      }

      next.patchClip(
        created.client_id,
        {
          name:
            `Subtitle — ${cue.text.slice(0, 32)}`,

          text: cue.text,

          color: style.textColor,

          start: cue.start,

          duration: Math.max(
            0.1,
            cue.end - cue.start,
          ),
        },
      )

      next.patchProps(
        created.client_id,
        {
          x: 5,

          y:
            style.position === 'top'
              ? 6
              : style.position === 'middle'
                ? 44
                : 81,

          width: 90,
          height: 15,
        },
      )

      next.selectClip(created.client_id)
      next.setPlayhead(cue.start)

      return `
        Subtitle text clip added to Timeline.
        It will save with the normal Timeline autosave.
      `.trim()
    } catch (error) {
      return error instanceof Error
        ? `Timeline: ${error.message}`
        : 'Could not add the cue to Timeline.'
    }
  }

  // ==================================================
  // Toolbar actions
  // ==================================================

  const toolbarActions: ToolbarAction[] = [
    {
      id: 'sort',

      label: 'Sort subtitles',

      icon: <ArrowDownWideNarrow size={15}/>,

      active: activeDrawer === 'sort',

      opensDrawer: true,

      onClick: () => {
        setOpenMenuId(null)
        setActiveDrawer('sort')
      },
    },

    {
      id: 'view',

      label:
        view === 'list'
          ? 'Grid view'
          : 'List view',

      icon:
        view === 'list'
          ? <Grid2X2 size={15}/>
          : <List size={16}/>,

      onClick: () => {
        setOpenMenuId(null)

        setView(previous =>
          previous === 'list'
            ? 'grid'
            : 'list',
        )
      },
    },

    {
      id: 'new',

      label: 'New subtitle',

      icon: <Plus size={17}/>,

      active: activeDrawer === 'new',

      separatorBefore: true,

      opensDrawer: true,

      disabled: pending,

      onClick: openNewDrawer,
    },

    {
      id: 'import',

      label: 'Import SRT / VTT',

      icon: <FileUp size={16}/>,

      disabled: pending,

      onClick: () => upload.current?.click(),
    },

    {
      id: 'editor',

      label: 'Subtitle editor',

      icon: <Captions size={17}/>,

      accent: true,

      separatorBefore: true,

      opensDrawer: true,

      active: activeDrawer === 'editor',

      disabled: !selected,

      onClick: () => setActiveDrawer('editor'),
    },
  ]

  // ==================================================
  // Drawer configuration
  // ==================================================

  const drawerConfig = {
    editor: {
      title: selected?.title || 'Subtitle Editor',

      description:
        'Edit subtitle cues and styles',

      icon: <Captions size={20}/>,
    },

    new: {
      title: 'New Subtitle',

      description:
        'Create or import subtitles',

      icon: <Plus size={20}/>,
    },

    sort: {
      title: 'Sort Subtitles',

      description:
        'Change the document order',

      icon: <ArrowDownWideNarrow size={20}/>,
    },
  }

  const currentDrawer = activeDrawer
    ? drawerConfig[activeDrawer]
    : null

  const drawerActions: ToolbarAction[] =
    toolbarActions
      .filter(action =>
        ['new', 'import', 'editor']
          .includes(action.id),
      )
      .map(action => ({
        ...action,
        opensDrawer: false,
      }))

  // ==================================================
  // Render
  // ==================================================

  return (
    <section
      className="
        cl-subtitles-root

        relative

        flex w-full min-w-0 min-h-0
        flex-1 flex-col

        overflow-y-auto
        overflow-x-hidden

        overscroll-contain

        text-xs

        text-gray-700
        dark:text-gray-100

        [scrollbar-width:thin]

        [scrollbar-color:var(--cl-scrollbar-thumb,#9ca3af)_transparent]
      "

      style={{
        containerType: 'inline-size',
      }}
    >

      {/* ==========================================
          LOCAL STYLES
      ========================================== */}

      <style>{`
        .cl-subtitles-root .cl-subtitle-grid {
          display: grid;

          grid-template-columns:
            repeat(
              auto-fill,
              minmax(min(100%, 130px), 1fr)
            );

          gap: 9px;
        }

        .cl-subtitles-root .cl-subtitle-card {
          min-width: 0;

          border: 1px solid
            light-dark(#dfe3e8, #2e3b4b);

          border-radius: 9px;

          background:
            light-dark(#ffffff, #17202b);

          transition:
            border-color .15s,
            background .15s;
        }

        .cl-subtitles-root
        .cl-subtitle-card:hover {
          border-color: #8e63d9;
        }

        .cl-subtitles-root
        .cl-subtitle-card[data-selected="true"] {
          border-color: #a477fa;

          background:
            light-dark(#f1ebfa, #262035);
        }

        .cl-subtitles-root
        .cl-subtitle-list-row {
          min-width: 0;

          display: flex;

          align-items: center;

          gap: 8px;

          padding: 8px 2px;

          border-bottom:
            1px solid
            light-dark(#e5e7eb, #ffffff0d);

          transition: background .15s;
        }

        .cl-subtitles-root
        .cl-subtitle-list-row:hover {
          background:
            light-dark(#00000005, #ffffff05);
        }

        .cl-subtitles-root
        .cl-subtitle-list-row[data-selected="true"] {
          background:
            light-dark(#8b5cf60b, #8b5cf612);
        }

        @container (max-width:300px) {
          .cl-subtitles-root .cl-subtitle-grid {
            grid-template-columns:
              repeat(2,minmax(0,1fr));

            gap: 7px;
          }
        }

        @container (min-width:460px) {
          .cl-subtitles-root .cl-subtitle-grid {
            grid-template-columns:
              repeat(3,minmax(0,1fr));
          }
        }

        @container (min-width:650px) {
          .cl-subtitles-root .cl-subtitle-grid {
            grid-template-columns:
              repeat(4,minmax(0,1fr));
          }
        }
      `}</style>

      {/* ==========================================
          HIDDEN FILE INPUT
      ========================================== */}

      <input
        ref={upload}

        type="file"

        accept=".srt,.vtt,text/vtt,application/x-subrip"

        className="hidden"

        onChange={event =>
          void importDocument(
            event.target.files?.[0] ?? null,
          )
        }
      />

      {/* ==========================================
          SHARED LIBRARY TOOLBAR
      ========================================== */}

      <LibraryToolbar<Filter>
        search={search}

        onSearchChange={setSearch}

        placeholder="Search subtitles..."

        filter={{
          value: filter,

          onChange: setFilter,

          options: filterOptions,

          defaultValue: 'All',
        }}

        count={shown.length}

        countLabel="subtitles"

        actions={toolbarActions}

        disabled={activeDrawer !== null}
      />

      {/* ==========================================
          CONTENT
      ========================================== */}

      <div
        className="
          relative z-0

          min-w-0 flex-1

          px-2 pt-2 pb-4
        "
      >

        {/* Storage error */}

        {library.storageError && (
          <div
            role="alert"

            className="
              mb-3

              rounded-lg

              border border-amber-500/20

              bg-amber-500/[0.06]

              px-3 py-2

              text-[11px]

              text-amber-700
              dark:text-amber-300
            "
          >
            {library.storageError}
          </div>
        )}

        {/* Message */}

        {message && (
          <div
            role="alert"

            className="
              mb-3 flex min-w-0

              items-start gap-2

              rounded-lg

              border border-rose-500/20

              bg-rose-500/[0.05]

              px-3 py-2

              text-[11px]

              text-rose-700
              dark:text-rose-300
            "
          >
            <span className="min-w-0 flex-1">
              {message}
            </span>

            <button
              type="button"

              aria-label="Dismiss message"

              onClick={() => setMessage('')}

              className={iconButton}
            >
              <X size={13}/>
            </button>
          </div>
        )}

        {/* Import status */}

        {pending && (
          <p
            role="status"

            className="
              px-2 py-3

              text-[11px]

              text-violet-600
              dark:text-violet-300
            "
          >
            Importing subtitle file...
          </p>
        )}

        {/* ======================================
            SUBTITLE DOCUMENTS
        ====================================== */}

        {shown.length > 0 && (
          <div
            className={
              view === 'grid'
                ? 'cl-subtitle-grid'
                : 'flex flex-col'
            }

            aria-label="Subtitle documents"
          >
            {shown.map(doc => {
              const asset = media.find(
                item => item.id === doc.mediaId,
              )

              const length = Math.max(
                0,
                ...doc.cues.map(cue => cue.end),
              )

              const isSelected =
                selected?.id === doc.id

              const menuOpen =
                openMenuId === doc.id

              return (
                <div
                  key={doc.id}

                  data-selected={isSelected}

                  className={`
                    group relative min-w-0

                    ${
                      view === 'grid'
                        ? 'cl-subtitle-card'
                        : 'cl-subtitle-list-row'
                    }
                  `}
                >

                  {/* Document button */}

                  <button
                    type="button"

                    title={`Edit ${doc.title}`}

                    aria-label={`Edit ${doc.title}`}

                    aria-pressed={isSelected}

                    aria-haspopup="dialog"

                    onClick={() =>
                      openEditor(doc.id)
                    }

                    className={`
                      flex min-w-0

                      flex-1

                      text-left

                      ${
                        view === 'grid'
                          ? 'w-full flex-col'
                          : 'items-center gap-2'
                      }
                    `}
                  >

                    <SubtitleThumbnail
                      asset={asset}

                      className={
                        view === 'grid'
                          ? 'aspect-[1.44] w-full rounded-t-[8px]'
                          : 'h-12 w-[72px] rounded-md'
                      }
                    />

                    {/* Document information */}

                    <div
                      className={`
                        min-w-0 flex-1

                        ${
                          view === 'grid'
                            ? 'w-full border-t border-gray-200/70 dark:border-white/[0.07] px-2 py-2'
                            : ''
                        }
                      `}
                    >

                      <div
                        title={
                          doc.title ||
                          'Untitled subtitles'
                        }

                        className="
                          truncate

                          text-[11px]

                          font-semibold

                          text-gray-800
                          dark:text-gray-100
                        "
                      >
                        {doc.title ||
                          'Untitled subtitles'}
                      </div>

                      <div
                        className="
                          mt-1 flex min-w-0

                          flex-wrap items-center

                          gap-1

                          text-[10px]

                          text-gray-500
                          dark:text-gray-400
                        "
                      >

                        <span
                          className={`
                            rounded

                            px-1 py-0.5

                            ${kindClass(doc.kind)}
                          `}
                        >
                          {kindLabel(doc.kind)}
                        </span>

                        <span>
                          {doc.language}
                        </span>

                      </div>

                      <div
                        className="
                          mt-1 truncate

                          text-[10px]

                          tabular-nums

                          text-gray-400
                          dark:text-gray-500
                        "
                      >
                        {doc.cues.length} cues
                        {' · '}
                        {shortTime(length)}
                      </div>

                      {view === 'list' && (
                        <div
                          className="
                            mt-0.5 truncate

                            text-[10px]

                            text-gray-400
                            dark:text-gray-500
                          "
                        >
                          {new Date(
                            doc.updatedAt,
                          ).toLocaleDateString()}
                        </div>
                      )}

                    </div>

                  </button>

                  {/* ==================================
                      DOCUMENT ACTIONS
                  ================================== */}

                  <div
                    className={`
                      relative

                      flex shrink-0

                      items-center gap-0.5

                      ${
                        view === 'grid'
                          ? 'justify-end border-t border-gray-200/60 dark:border-white/[0.06] px-1 py-1'
                          : 'self-start'
                      }
                    `}
                  >

                    {/* Favorite */}

                    <button
                      type="button"

                      title={
                        doc.favorite
                          ? 'Remove favorite'
                          : 'Add favorite'
                      }

                      aria-label={
                        doc.favorite
                          ? 'Remove favorite'
                          : 'Add favorite'
                      }

                      aria-pressed={doc.favorite}

                      onClick={() =>
                        library.update(
                          doc.id,
                          {
                            favorite: !doc.favorite,
                          },
                        )
                      }

                      className={`
                        ${iconButton}

                        ${
                          doc.favorite
                            ? '!text-amber-500'
                            : 'hover:!text-amber-500'
                        }
                      `}
                    >
                      <Star
                        size={15}

                        fill={
                          doc.favorite
                            ? 'currentColor'
                            : 'none'
                        }
                      />
                    </button>

                    {/* More actions */}

                    <button
                      type="button"

                      title="Subtitle actions"

                      aria-label="Subtitle actions"

                      aria-expanded={menuOpen}

                      onClick={() =>
                        setOpenMenuId(
                          menuOpen
                            ? null
                            : doc.id,
                        )
                      }

                      className={iconButton}
                    >
                      <MoreVertical size={15}/>
                    </button>

                    {/* Context menu */}

                    {menuOpen && (
                      <>
                        <button
                          type="button"

                          aria-label="Close subtitle actions"

                          className="
                            fixed inset-0 z-20

                            cursor-default

                            bg-transparent
                          "

                          onClick={() =>
                            setOpenMenuId(null)
                          }
                        />

                        <div
                          className="
                            absolute right-0 top-full

                            z-30 mt-1

                            min-w-36

                            rounded-lg

                            border border-gray-200
                            dark:border-white/10

                            bg-white/95
                            dark:bg-[#1b2430]/95

                            backdrop-blur-xl

                            p-1

                            shadow-lg
                          "
                        >

                          <button
                            type="button"

                            className="
                              flex w-full

                              items-center gap-2

                              rounded-md

                              px-2 py-2

                              text-left text-[11px]

                              hover:bg-gray-500/10
                            "

                            onClick={() => {
                              library.duplicate(doc.id)

                              setOpenMenuId(null)
                            }}
                          >
                            <Copy size={13}/>

                            Duplicate
                          </button>

                          <button
                            type="button"

                            className="
                              flex w-full

                              items-center gap-2

                              rounded-md

                              px-2 py-2

                              text-left text-[11px]

                              text-rose-600
                              dark:text-rose-400

                              hover:bg-rose-500/10
                            "

                            onClick={() => {
                              library.remove(doc.id)

                              setOpenMenuId(null)
                            }}
                          >
                            <Trash2 size={13}/>

                            Delete
                          </button>

                        </div>
                      </>
                    )}

                  </div>

                </div>
              )
            })}
          </div>
        )}

        {/* ======================================
            EMPTY STATE
        ====================================== */}

        {shown.length === 0 && (
          <div
            className="
              flex min-w-0

              flex-col

              items-center justify-center

              gap-2

              px-3 py-14

              text-center
            "
          >

            {library.docs.length > 0 ? (
              <Search
                size={26}
                className="text-gray-400"
              />
            ) : (
              <Captions
                size={30}
                className="text-gray-400"
              />
            )}

            <span
              className="
                text-xs font-medium

                text-gray-600
                dark:text-gray-300
              "
            >
              {library.docs.length
                ? 'No matching subtitles'
                : 'No subtitles yet'}
            </span>

            <span
              className="
                max-w-xs

                text-[11px] leading-5

                text-gray-400
              "
            >
              {library.docs.length
                ? 'Try another search or filter.'
                : 'Create a subtitle document or import an SRT/VTT file.'}
            </span>

            {library.docs.length > 0 ? (
              <button
                type="button"

                onClick={() => {
                  setFilter('All')
                  setSearch('')
                }}

                className="
                  mt-1

                  text-[11px]

                  text-violet-600
                  dark:text-violet-300

                  hover:underline
                "
              >
                Clear filters
              </button>
            ) : (
              <div
                className="
                  mt-2 flex flex-wrap

                  items-center justify-center

                  gap-3
                "
              >

                <button
                  type="button"

                  onClick={newDocument}

                  className="
                    inline-flex items-center gap-1.5

                    text-[11px] font-medium

                    text-violet-600
                    dark:text-violet-300

                    hover:underline
                  "
                >
                  <Plus size={14}/>

                  Create subtitles
                </button>

                <button
                  type="button"

                  disabled={pending}

                  onClick={() =>
                    upload.current?.click()
                  }

                  className="
                    inline-flex items-center gap-1.5

                    text-[11px]

                    text-gray-500
                    dark:text-gray-400

                    hover:text-violet-500

                    disabled:opacity-40
                  "
                >
                  <FileUp size={14}/>

                  Import
                </button>

              </div>
            )}

          </div>
        )}

        {/* Local storage information */}

        {shown.length > 0 && (
          <p
            className="
              mt-4 px-1

              text-[10px]

              text-gray-400
              dark:text-gray-500
            "
          >
            Saved locally per project
          </p>
        )}

      </div>

      {/* ==========================================
          SHARED DRAWER
      ========================================== */}

      <Drawer
        open={activeDrawer !== null}

        onClose={closeDrawer}

        title={currentDrawer?.title}

        description={currentDrawer?.description}

        icon={currentDrawer?.icon}

        side="right"

        size="md"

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
              flex min-w-0

              items-center justify-between

              gap-2

              text-[10px]

              text-gray-500
              dark:text-gray-400
            "
          >

            <span>
              {library.docs.length} documents
            </span>

            <span>
              {
                library.docs.filter(
                  doc => doc.favorite,
                ).length
              } favorites
            </span>

          </div>
        }
      >

        {/* ======================================
            SUBTITLE EDITOR
        ====================================== */}

        {activeDrawer === 'editor' && (
          <div
            className="
              flex min-h-[420px] min-w-0

              flex-1 flex-col
            "
          >
            <SubtitleEditorPanel
              library={library}

              media={media}

              onAddCueToTimeline={
                addCueToTimeline
              }
            />
          </div>
        )}

        {/* ======================================
            NEW SUBTITLE
        ====================================== */}

        {activeDrawer === 'new' && (
          <div
            className="
              flex w-full min-w-0

              flex-col gap-3
            "
          >

            {/* Manual subtitles */}

            <button
              type="button"

              onClick={newDocument}

              className={actionButton}
            >

              <Plus
                size={21}

                className="
                  shrink-0

                  text-violet-500
                "
              />

              <span className="min-w-0 flex-1">

                <span
                  className="
                    block

                    text-xs font-semibold
                  "
                >
                  Create manual subtitles
                </span>

                <span
                  className="
                    mt-1 block

                    text-[10px] leading-4

                    text-gray-500
                    dark:text-gray-400
                  "
                >
                  Write and edit subtitle cues manually.
                </span>

              </span>

            </button>

            {/* Import subtitles */}

            <button
              type="button"

              disabled={pending}

              onClick={() =>
                upload.current?.click()
              }

              className={actionButton}
            >

              <FileUp
                size={21}

                className="
                  shrink-0

                  text-violet-500
                "
              />

              <span className="min-w-0 flex-1">

                <span
                  className="
                    block

                    text-xs font-semibold
                  "
                >
                  Import subtitle file
                </span>

                <span
                  className="
                    mt-1 block

                    text-[10px] leading-4

                    text-gray-500
                    dark:text-gray-400
                  "
                >
                  Supported formats: SRT and VTT.
                </span>

              </span>

            </button>

            {/* Automatic subtitle generation */}

            <button
              type="button"

              disabled

              title="No verified transcription API in current project"

              className={actionButton}
            >

              <Sparkles
                size={21}

                className="
                  shrink-0

                  text-gray-400
                "
              />

              <span className="min-w-0 flex-1">

                <span
                  className="
                    block

                    text-xs font-semibold
                  "
                >
                  Auto Generate
                </span>

                <span
                  className="
                    mt-1 block

                    text-[10px] leading-4

                    text-gray-500
                    dark:text-gray-400
                  "
                >
                  Transcription API required.
                </span>

              </span>

            </button>

            {message && (
              <p
                role="alert"

                className="
                  text-[11px]

                  text-rose-600
                  dark:text-rose-400
                "
              >
                {message}
              </p>
            )}

          </div>
        )}

        {/* ======================================
            SORT DOCUMENTS
        ====================================== */}

        {activeDrawer === 'sort' && (
          <div
            className="
              flex min-w-0

              flex-col

              divide-y divide-gray-200/70
              dark:divide-white/[0.07]
            "
          >
            {sortOptions.map(option => (
              <button
                key={option.value}

                type="button"

                aria-pressed={sort === option.value}

                onClick={() => {
                  setSort(option.value)

                  closeDrawer()
                }}

                className="
                  flex w-full min-w-0

                  items-center gap-3

                  px-2 py-3

                  text-left text-xs

                  hover:bg-gray-500/[0.04]
                  dark:hover:bg-white/[0.04]
                "
              >

                <span
                  className={`
                    flex h-4 w-4 shrink-0

                    items-center justify-center

                    rounded-full

                    border

                    ${
                      sort === option.value
                        ? 'border-violet-500'
                        : 'border-gray-300 dark:border-gray-600'
                    }
                  `}
                >
                  {sort === option.value && (
                    <span
                      className="
                        h-2 w-2

                        rounded-full

                        bg-violet-500
                      "
                    />
                  )}
                </span>

                <span className="min-w-0 flex-1">
                  {option.label}
                </span>

              </button>
            ))}
          </div>
        )}

      </Drawer>

    </section>
  )
}
