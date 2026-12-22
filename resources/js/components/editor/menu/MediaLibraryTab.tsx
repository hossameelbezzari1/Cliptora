
import {
  useMemo,
  useRef,
  useState,
  type DragEvent,
} from 'react'

import {
  AudioLines,
  Folder,
  FolderPlus,
  Grid2X2,
  Image as ImageIcon,
  List,
  Search,
  Trash2,
  Upload,
  Video,
  X,
  Layers3,
  SlidersHorizontal,
  Info,
  Pencil,
  Check,
} from 'lucide-react'

import { Alert } from '../../ui/Field'
import { Drawer } from '../../ui/Drawer'

import {
  LibraryToolbar,
  ToolbarActions,
  type ToolbarAction,
} from '../../ui/LibraryToolbar'

import type {
  SearchFilterOption,
} from '../../ui/SearchFilter'

import type { MediaAsset } from '../../../types/index'

import { useEditor } from '../../../stores/editorStore'

import { MediaAssetCard } from '../library/MediaAssetCard'
import { MediaDetailsPanel } from '../library/MediaDetailsPanel'
import { useMediaOrganization } from '../library/useMediaOrganization'

import {
  mediaDuration,
  mediaName,
  mediaSizeBytes,
  mediaTime,
} from '../library/mediaLibraryUtils'

// ==================================================
// Types
// ==================================================

type Filter =
  | 'all'
  | 'video'
  | 'image'
  | 'audio'

type Sort =
  | 'newest'
  | 'oldest'
  | 'name'
  | 'kind'
  | 'size'

type View = 'grid' | 'list'

type FolderSelection =
  | Filter
  | `folder:${string}`

type MediaDrawer =
  | 'folders'
  | 'details'
  | 'sort'
  | null

type MediaLibraryTabProps = {
  projectId: string
  media: MediaAsset[]
  onUpload: (
    files: FileList | null,
  ) => Promise<void>
  onAdd: (
    asset: MediaAsset,
  ) => Promise<void>
  busy: boolean
  error: unknown
}

// ==================================================
// Supported media
// ==================================================

const accept = [
  'video/mp4',
  'video/webm',
  'video/quicktime',

  'image/png',
  'image/jpeg',
  'image/webp',

  'audio/mpeg',
  'audio/wav',
  'audio/ogg',
  'audio/mp4',
  'audio/webm',
].join(',')

// ==================================================
// Filter options
// ==================================================

const filters: SearchFilterOption<Filter>[] = [
  {
    value: 'all',
    label: 'All',
    icon: <Layers3 size={14}/>,
  },
  {
    value: 'video',
    label: 'Video',
    icon: <Video size={14}/>,
  },
  {
    value: 'image',
    label: 'Image',
    icon: <ImageIcon size={14}/>,
  },
  {
    value: 'audio',
    label: 'Sound',
    icon: <AudioLines size={14}/>,
  },
]

// ==================================================
// Sort options
// ==================================================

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
    label: 'File name',
  },
  {
    value: 'kind',
    label: 'File type',
  },
  {
    value: 'size',
    label: 'Largest first',
  },
]

// ==================================================
// Shared styles
// ==================================================

const inputClass = `
  h-9 w-full min-w-0

  rounded-lg

  border border-gray-200
  dark:border-white/10

  bg-gray-50
  dark:bg-white/[0.035]

  px-2.5

  text-xs

  text-gray-800
  dark:text-gray-100

  outline-none

  placeholder:text-gray-400

  focus:border-violet-500
`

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

const primaryButton = `
  inline-flex

  items-center justify-center gap-2

  rounded-lg

  bg-violet-600

  px-3 py-2

  text-xs font-medium text-white

  transition-colors

  hover:bg-violet-700

  disabled:cursor-not-allowed
  disabled:opacity-40
`

// ==================================================
// Media Library
// ==================================================

export function MediaLibraryTab({
  projectId,
  media,
  onUpload,
  onAdd,
  busy,
  error,
}: MediaLibraryTabProps) {
  const fileInput =
    useRef<HTMLInputElement>(null)

  const {
    folders,
    assignments,
    tags,

    createFolder,
    renameFolder,
    deleteFolder,

    setFolder,
    addTag,
    removeTag,
  } = useMediaOrganization(projectId)

  // ==================================================
  // State
  // ==================================================

  const [filter, setFilter] =
    useState<Filter>('all')

  const [folder, setSelectedFolder] =
    useState<FolderSelection>('all')

  const [query, setQuery] =
    useState('')

  const [sort, setSort] =
    useState<Sort>('newest')

  const [view, setView] =
    useState<View>('grid')

  const [selectedId, setSelectedId] =
    useState<number | null>(null)

  const [activeDrawer, setActiveDrawer] =
    useState<MediaDrawer>(null)

  const [folderInput, setFolderInput] =
    useState('')

  const [creating, setCreating] =
    useState(false)

  const [editingFolderId, setEditingFolderId] =
    useState<string | null>(null)

  const [editingFolderName, setEditingFolderName] =
    useState('')

  // ==================================================
  // Current folder
  // ==================================================

  const selectedFolder =
    folder.startsWith('folder:')
      ? folders.find(
          item =>
            item.id === folder.slice(7),
        )
      : null

  const folderLabel =
    selectedFolder?.name ??
    (
      folder !== 'all'
        ? `${folder[0].toUpperCase()}${folder.slice(1)}`
        : ''
    )

  // ==================================================
  // Search, filter and sort
  // ==================================================

  const shown = useMemo(() => {
    const search = query
      .trim()
      .toLowerCase()

    return media
      .filter(asset => {

        // Media type

        if (
          filter !== 'all' &&
          asset.kind !== filter
        ) {
          return false
        }

        // Custom folder

        if (
          folder.startsWith('folder:') &&
          assignments[String(asset.id)] !==
            folder.slice(7)
        ) {
          return false
        }

        // Built-in folder

        if (
          folder === 'video' ||
          folder === 'image' ||
          folder === 'audio'
        ) {
          if (asset.kind !== folder) {
            return false
          }
        }

        // Search name, kind and tags

        const searchable = [
          mediaName(asset),

          asset.kind,

          (
            tags[String(asset.id)] ?? []
          ).join(' '),
        ]
          .join(' ')
          .toLowerCase()

        return (
          !search ||
          searchable.includes(search)
        )
      })

      .sort((a, b) => {
        switch (sort) {
          case 'name':
            return mediaName(a).localeCompare(
              mediaName(b),
            )

          case 'kind':
            return a.kind.localeCompare(b.kind)

          case 'oldest':
            return mediaTime(a) - mediaTime(b)

          case 'size':
            return (
              (mediaSizeBytes(b) ?? 0) -
              (mediaSizeBytes(a) ?? 0)
            )

          default:
            return mediaTime(b) - mediaTime(a)
        }
      })
  }, [
    media,
    filter,
    folder,
    query,
    sort,
    assignments,
    tags,
  ])

  // ==================================================
  // Selected asset
  // ==================================================

  const selected =
    media.find(
      asset => asset.id === selectedId,
    ) ??
    shown[0] ??
    media[0] ??
    null

  // ==================================================
  // Media counters
  // ==================================================

  const counts = useMemo(() => ({
    all: media.length,

    video: media.filter(
      asset => asset.kind === 'video',
    ).length,

    image: media.filter(
      asset => asset.kind === 'image',
    ).length,

    audio: media.filter(
      asset => asset.kind === 'audio',
    ).length,
  }), [media])

  const hasFilters =
    filter !== 'all' ||
    folder !== 'all' ||
    query.trim() !== ''

  // ==================================================
  // Drawer handlers
  // ==================================================

  function closeDrawer() {
    setActiveDrawer(null)
  }

  function openFolders() {
    setActiveDrawer('folders')
  }

  function openDetails() {
    if (!selected) return

    setActiveDrawer('details')
  }

  function selectAsset(asset: MediaAsset) {
    setSelectedId(asset.id)

    setActiveDrawer('details')
  }

  // ==================================================
  // Filter handlers
  // ==================================================

  function resetFilters() {
    setFilter('all')
    setSelectedFolder('all')
    setQuery('')
  }

  function chooseFilter(value: Filter) {
    setSelectedFolder('all')

    setFilter(value)
  }

  function chooseFolder(
    value: FolderSelection,
  ) {
    setSelectedFolder(value)

    setFilter('all')

    setActiveDrawer(null)
  }

  // ==================================================
  // Upload
  // ==================================================

  function openUpload() {
    if (busy) return

    fileInput.current?.click()
  }

  async function uploadFiles(
    files: FileList | null,
  ) {
    if (!files || !files.length) return

    await onUpload(files)
  }

  // ==================================================
  // Drag media into Timeline
  // ==================================================

  function doDrag(
    event: DragEvent<HTMLElement>,
    asset: MediaAsset,
  ) {
    useEditor.getState().startDrag({
      kind: 'media',

      mediaId: asset.id,

      duration:
        mediaDuration(asset) ?? 5,
    })

    event.dataTransfer.setData(
      'application/x-cliptora',

      `media:${asset.id}`,
    )

    event.dataTransfer.setData(
      'text/plain',

      `cliptora:media:${asset.id}`,
    )

    event.dataTransfer.effectAllowed =
      'copy'
  }

  // ==================================================
  // Folder handlers
  // ==================================================

  function submitFolder() {
    const name = folderInput.trim()

    if (!name) return

    createFolder(name)

    setFolderInput('')
    setCreating(false)
  }

  function startRenameFolder(
    id: string,
    name: string,
  ) {
    setEditingFolderId(id)

    setEditingFolderName(name)
  }

  function cancelRenameFolder() {
    setEditingFolderId(null)

    setEditingFolderName('')
  }

  function submitRenameFolder() {
    const name =
      editingFolderName.trim()

    if (!editingFolderId || !name) {
      return
    }

    renameFolder(
      editingFolderId,
      name,
    )

    cancelRenameFolder()
  }

  function removeFolder(
    id: string,
    name: string,
  ) {
    const confirmed = window.confirm(
      `Delete folder "${name}"? Media files will not be deleted.`,
    )

    if (!confirmed) return

    deleteFolder(id)

    if (folder === `folder:${id}`) {
      setSelectedFolder('all')
    }

    if (editingFolderId === id) {
      cancelRenameFolder()
    }
  }

  // ==================================================
  // Folder navigation item
  // ==================================================

  function navItem(
    value: FolderSelection,
    label: string,
    count: number,
    Icon: typeof Folder,
    color: string,
  ) {
    const active = folder === value

    return (
      <button
        key={value}

        type="button"

        aria-pressed={active}

        onClick={() =>
          chooseFolder(value)
        }

        className={`
          flex w-full min-w-0

          flex-1 items-center gap-2

          rounded-lg

          px-2.5 py-2.5

          text-left text-[11px]

          transition-colors

          ${
            active
              ? `
                bg-violet-500/10

                text-violet-700
                dark:text-violet-300
              `
              : `
                text-gray-600
                dark:text-gray-300

                hover:bg-gray-500/[0.05]
                dark:hover:bg-white/[0.05]
              `
          }
        `}
      >

        <Icon
          size={16}

          className={`
            shrink-0

            ${color}
          `}
        />

        <span
          className="
            min-w-0 flex-1

            truncate
          "
        >
          {label}
        </span>

        <span
          className="
            shrink-0

            px-1

            text-[10px]

            tabular-nums

            text-gray-500
            dark:text-gray-400
          "
        >
          {count}
        </span>

        {active && (
          <Check
            size={13}

            className="
              shrink-0

              text-violet-500
            "
          />
        )}

      </button>
    )
  }

  // ==================================================
  // Shared toolbar actions
  // ==================================================

  const toolbarActions: ToolbarAction[] = [
    {
      id: 'sort',

      label: 'Sort media',

      icon: <SlidersHorizontal size={15}/>,

      active: activeDrawer === 'sort',

      opensDrawer: true,

      onClick: () =>
        setActiveDrawer('sort'),
    },

    {
      id: 'view',

      label:
        view === 'grid'
          ? 'List view'
          : 'Grid view',

      icon:
        view === 'grid'
          ? <List size={16}/>
          : <Grid2X2 size={15}/>,

      onClick: () =>
        setView(previous =>
          previous === 'grid'
            ? 'list'
            : 'grid',
        ),
    },

    {
      id: 'folders',

      label: 'Media folders',

      icon: <Folder size={17}/>,

      active: activeDrawer === 'folders',

      opensDrawer: true,

      separatorBefore: true,

      onClick: openFolders,
    },

    {
      id: 'details',

      label: 'Media details',

      icon: <Info size={16}/>,

      active: activeDrawer === 'details',

      opensDrawer: true,

      disabled: !selected,

      onClick: openDetails,
    },

    {
      id: 'upload',

      label:
        busy
          ? 'Uploading media...'
          : 'Upload media',

      icon: (
        <Upload
          size={17}

          className={
            busy ? 'animate-pulse' : ''
          }
        />
      ),

      accent: true,

      separatorBefore: true,

      disabled: busy,

      onClick: openUpload,
    },
  ]

  // ==================================================
  // Drawer configuration
  // ==================================================

  const drawerConfig = {
    folders: {
      title: 'Media Folders',

      description:
        'Organize your project assets',

      icon: <Folder size={20}/>,
    },

    details: {
      title: selected
        ? mediaName(selected)
        : 'Media Details',

      description:
        'Preview and manage media properties',

      icon: <Info size={20}/>,
    },

    sort: {
      title: 'Sort Media',

      description:
        'Change the order of your assets',

      icon: <SlidersHorizontal size={20}/>,
    },
  }

  const currentDrawer =
    activeDrawer
      ? drawerConfig[activeDrawer]
      : null

  const drawerActions: ToolbarAction[] = [
    {
      id: 'folders',

      label: 'Media folders',

      icon: <Folder size={16}/>,

      active: activeDrawer === 'folders',

      onClick: openFolders,
    },

    {
      id: 'details',

      label: 'Media details',

      icon: <Info size={16}/>,

      active: activeDrawer === 'details',

      disabled: !selected,

      onClick: openDetails,
    },

    {
      id: 'upload',

      label: 'Upload media',

      icon: <Upload size={16}/>,

      accent: true,

      separatorBefore: true,

      disabled: busy,

      onClick: openUpload,
    },
  ]

  // ==================================================
  // Render
  // ==================================================

  return (
    <section
      className="
        cl-media-library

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
          LOCAL GRID STYLES
      ========================================== */}

      <style>{`
        .cl-media-library
        .cl-media-assets-grid {
          display: grid;

          grid-template-columns:
            repeat(
              auto-fill,
              minmax(min(100%, 120px), 1fr)
            );

          align-content: start;

          gap: 8px;
        }

        @container (max-width:300px) {
          .cl-media-library
          .cl-media-assets-grid {
            grid-template-columns:
              repeat(2,minmax(0,1fr));

            gap: 6px;
          }
        }

        @container (min-width:460px) {
          .cl-media-library
          .cl-media-assets-grid {
            grid-template-columns:
              repeat(4,minmax(0,1fr));
          }
        }

        @container (min-width:650px) {
          .cl-media-library
          .cl-media-assets-grid {
            grid-template-columns:
              repeat(5,minmax(0,1fr));
          }
        }
      `}</style>

      {/* ==========================================
          HIDDEN FILE INPUT
      ========================================== */}

      <input
        ref={fileInput}

        type="file"

        accept={accept}

        multiple

        hidden

        onChange={event => {
          const files =
            event.currentTarget.files

          void uploadFiles(files)

          event.currentTarget.value = ''
        }}
      />

      {/* ==========================================
          SHARED LIBRARY TOOLBAR
      ========================================== */}

      <LibraryToolbar<Filter>
        search={query}

        onSearchChange={setQuery}

        placeholder="Search media..."

        filter={{
          value: filter,

          onChange: chooseFilter,

          options: filters,

          defaultValue: 'all',
        }}

        count={shown.length}

        countLabel="media assets"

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

        {/* API error */}

        {Boolean(error) && (
          <div className="mb-3">
            <Alert error={error}/>
          </div>
        )}

        {/* Upload status */}

        {busy && (
          <div
            role="status"

            className="
              mb-2

              flex min-w-0 items-center gap-2

              px-2 py-2

              text-[11px]

              text-violet-600
              dark:text-violet-300
            "
          >

            <Upload
              size={14}

              className="animate-pulse"
            />

            Uploading media...

          </div>
        )}

        {/* Selected folder */}

        {folder !== 'all' && (
          <div
            className="
              mb-2 flex min-w-0

              items-center gap-2

              border-b border-gray-200/70
              dark:border-white/[0.07]

              px-1 pb-2

              text-[11px]
            "
          >

            <Folder
              size={14}

              className="
                shrink-0

                text-violet-500
              "
            />

            <span
              className="
                min-w-0 flex-1

                truncate

                text-gray-600
                dark:text-gray-300
              "
            >
              {folderLabel}
            </span>

            <button
              type="button"

              title="Clear folder filter"

              aria-label="Clear folder filter"

              onClick={() =>
                setSelectedFolder('all')
              }

              className={iconButton}
            >
              <X size={13}/>
            </button>

          </div>
        )}

        {/* ======================================
            MEDIA ASSETS
        ====================================== */}

        {shown.length > 0 && (
          <div
            aria-label="Media assets"

            className={
              view === 'grid'
                ? 'cl-media-assets-grid'
                : 'flex min-w-0 flex-col gap-1.5'
            }
          >
            {shown.map(asset => (
              <MediaAssetCard
                key={asset.id}

                media={asset}

                selected={
                  selected?.id === asset.id
                }

                view={view}

                onSelect={() =>
                  selectAsset(asset)
                }

                onAdd={() =>
                  void onAdd(asset)
                }

                onDragStart={event =>
                  doDrag(event, asset)
                }

                onDragEnd={() =>
                  useEditor
                    .getState()
                    .startDrag(null)
                }
              />
            ))}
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

            {hasFilters ? (
              <Search
                size={28}

                className="text-gray-400"
              />
            ) : (
              <ImageIcon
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
              {media.length
                ? 'No matching media'
                : 'No media imported yet'}
            </span>

            <span
              className="
                max-w-xs

                text-[11px] leading-5

                text-gray-400
              "
            >
              {media.length
                ? 'Try another search or filter.'
                : 'Import videos, images or audio files to start editing.'}
            </span>

            {hasFilters && (
              <button
                type="button"

                onClick={resetFilters}

                className="
                  mt-2

                  text-[11px] font-medium

                  text-violet-600
                  dark:text-violet-300

                  hover:underline
                "
              >
                Clear filters
              </button>
            )}

            {!media.length && (
              <button
                type="button"

                disabled={busy}

                onClick={openUpload}

                className="
                  mt-2

                  inline-flex items-center gap-1.5

                  text-[11px] font-medium

                  text-violet-600
                  dark:text-violet-300

                  hover:underline

                  disabled:opacity-40
                "
              >
                <Upload size={15}/>

                Upload media
              </button>
            )}

            {media.length > 0 && !hasFilters && (
              <p className="text-[10px] text-gray-400">
                Check the media types returned by the API.
              </p>
            )}

          </div>
        )}

        {/* Footer information */}

        {shown.length > 0 && (
          <p
            className="
              mt-4 px-1

              text-[10px] leading-4

              text-gray-400
              dark:text-gray-500
            "
          >
            Drag to Timeline · Click + to append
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

              items-center justify-between gap-2

              text-[10px]

              text-gray-500
              dark:text-gray-400
            "
          >
            <span>
              {media.length} media assets
            </span>

            <span>
              {folders.length} folders
            </span>
          </div>
        }
      >

        {/* ======================================
            FOLDERS DRAWER
        ====================================== */}

        {activeDrawer === 'folders' && (
          <div
            className="
              flex min-w-0

              flex-col gap-4
            "
          >

            {/* Built-in folders */}

            <div className="min-w-0">

              <div
                className="
                  mb-2 px-2

                  text-[11px] font-semibold

                  text-gray-700
                  dark:text-gray-200
                "
              >
                Library
              </div>

              <nav
                aria-label="Media categories"

                className="space-y-0.5"
              >

                {navItem(
                  'all',
                  'All media',
                  counts.all,
                  Folder,
                  'text-violet-500',
                )}

                {navItem(
                  'video',
                  'Videos',
                  counts.video,
                  Video,
                  'text-violet-500',
                )}

                {navItem(
                  'image',
                  'Images',
                  counts.image,
                  ImageIcon,
                  'text-emerald-500',
                )}

                {navItem(
                  'audio',
                  'Audio',
                  counts.audio,
                  AudioLines,
                  'text-amber-500',
                )}

              </nav>

            </div>

            {/* Custom folders header */}

            <div
              className="
                flex min-w-0

                items-center justify-between

                border-t border-gray-200/70
                dark:border-white/[0.07]

                px-2 pt-3
              "
            >

              <span
                className="
                  text-[11px] font-semibold

                  text-gray-700
                  dark:text-gray-200
                "
              >
                My folders
              </span>

              <button
                type="button"

                title="New folder"

                aria-label="New folder"

                aria-expanded={creating}

                onClick={() =>
                  setCreating(previous => !previous)
                }

                className={iconButton}
              >
                <FolderPlus size={17}/>
              </button>

            </div>

            {/* Create folder form */}

            {creating && (
              <form
                className="
                  flex min-w-0

                  items-center gap-2
                "

                onSubmit={event => {
                  event.preventDefault()

                  submitFolder()
                }}
              >

                <input
                  autoFocus

                  maxLength={80}

                  value={folderInput}

                  placeholder="Folder name"

                  aria-label="Folder name"

                  onChange={event =>
                    setFolderInput(
                      event.target.value,
                    )
                  }

                  className={inputClass}
                />

                <button
                  type="submit"

                  disabled={!folderInput.trim()}

                  className={primaryButton}
                >
                  <Check size={14}/>
                </button>

                <button
                  type="button"

                  title="Cancel"

                  aria-label="Cancel"

                  onClick={() => {
                    setCreating(false)
                    setFolderInput('')
                  }}

                  className={iconButton}
                >
                  <X size={15}/>
                </button>

              </form>
            )}

            {/* Custom folders */}

            <div className="min-w-0 space-y-1">

              {folders.map(item => {

                const count =
                  media.filter(
                    asset =>
                      assignments[String(asset.id)] ===
                      item.id,
                  ).length

                const isEditing =
                  editingFolderId === item.id

                return (
                  <div
                    key={item.id}

                    className="
                      group flex min-w-0

                      items-center gap-1
                    "
                  >

                    {isEditing ? (
                      <form
                        className="
                          flex min-w-0 flex-1

                          items-center gap-1
                        "

                        onSubmit={event => {
                          event.preventDefault()

                          submitRenameFolder()
                        }}
                      >

                        <input
                          autoFocus

                          maxLength={80}

                          value={editingFolderName}

                          aria-label="Rename folder"

                          onChange={event =>
                            setEditingFolderName(
                              event.target.value,
                            )
                          }

                          onKeyDown={event => {
                            if (event.key === 'Escape') {
                              event.stopPropagation()

                              cancelRenameFolder()
                            }
                          }}

                          className={inputClass}
                        />

                        <button
                          type="submit"

                          title="Save folder name"

                          aria-label="Save folder name"

                          disabled={
                            !editingFolderName.trim()
                          }

                          className={iconButton}
                        >
                          <Check
                            size={15}

                            className="text-emerald-500"
                          />
                        </button>

                        <button
                          type="button"

                          title="Cancel rename"

                          aria-label="Cancel rename"

                          onClick={cancelRenameFolder}

                          className={iconButton}
                        >
                          <X size={15}/>
                        </button>

                      </form>
                    ) : (
                      <>

                        {navItem(
                          `folder:${item.id}`,

                          item.name,

                          count,

                          Folder,

                          'text-sky-500',
                        )}

                        <button
                          type="button"

                          title={`Rename ${item.name}`}

                          aria-label={`Rename ${item.name}`}

                          onClick={() =>
                            startRenameFolder(
                              item.id,
                              item.name,
                            )
                          }

                          className={iconButton}
                        >
                          <Pencil size={13}/>
                        </button>

                        <button
                          type="button"

                          title={`Delete ${item.name}`}

                          aria-label={`Delete ${item.name}`}

                          onClick={() =>
                            removeFolder(
                              item.id,
                              item.name,
                            )
                          }

                          className={`
                            ${iconButton}

                            hover:!text-rose-500
                          `}
                        >
                          <Trash2 size={13}/>
                        </button>

                      </>
                    )}

                  </div>
                )
              })}

              {folders.length === 0 && (
                <div
                  className="
                    flex min-w-0

                    flex-col

                    items-center justify-center

                    gap-2

                    px-3 py-8

                    text-center
                  "
                >

                  <Folder
                    size={28}

                    className="text-gray-400"
                  />

                  <span
                    className="
                      text-xs

                      text-gray-600
                      dark:text-gray-300
                    "
                  >
                    No custom folders
                  </span>

                  <span
                    className="
                      text-[10px]

                      text-gray-400
                    "
                  >
                    Create folders to organize your assets.
                  </span>

                  <button
                    type="button"

                    onClick={() =>
                      setCreating(true)
                    }

                    className="
                      mt-1

                      inline-flex items-center gap-1.5

                      text-[11px]

                      text-violet-600
                      dark:text-violet-300
                    "
                  >
                    <FolderPlus size={14}/>

                    Create folder
                  </button>

                </div>
              )}

            </div>

          </div>
        )}

        {/* ======================================
            MEDIA DETAILS DRAWER
        ====================================== */}

        {activeDrawer === 'details' && (
          <MediaDetailsPanel
            key={selected?.id ?? 'none'}

            media={selected}

            folders={folders}

            folderId={
              selected
                ? assignments[String(selected.id)] ?? ''
                : ''
            }

            tags={
              selected
                ? tags[String(selected.id)] ?? []
                : []
            }

            onFolder={value => {
              if (selected) {
                setFolder(
                  selected.id,
                  value,
                )
              }
            }}

            onAddTag={value => {
              if (selected) {
                addTag(
                  selected.id,
                  value,
                )
              }
            }}

            onRemoveTag={value => {
              if (selected) {
                removeTag(
                  selected.id,
                  value,
                )
              }
            }}

            onAdd={() => {
              if (selected) {
                void onAdd(selected)
              }
            }}
          />
        )}

        {/* ======================================
            SORT DRAWER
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

                aria-pressed={
                  sort === option.value
                }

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
