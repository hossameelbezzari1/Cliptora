
import { useMemo, useState } from 'react'

import {
  Film,
  Plus,
  Search,
  Layers3,
  Clock,
  CheckCircle2,
  XCircle,
  LoaderCircle,
  Monitor,
  Music,
  Download,
  Settings2,
} from 'lucide-react'

import { Drawer } from '../../ui/Drawer'

import {
  LibraryToolbar,
  type ToolbarAction,
} from '../../ui/LibraryToolbar'

import type {
  SearchFilterOption,
} from '../../ui/SearchFilter'

import { useEditor } from '../../../stores/editorStore'

import { formatTime } from '../../../lib/api'

// ==================================================
// Types
// ==================================================

type Filter =
  | 'All'
  | 'Pending'
  | 'Rendering'
  | 'Completed'
  | 'Failed'

type Format = 'mp4' | 'webm' | 'mov' | 'mp3'

type Resolution =
  | '480p'
  | '720p'
  | '1080p'
  | '1440p'
  | '2160p'

type FrameRate = 24 | 25 | 30 | 50 | 60

type Quality =
  | 'low'
  | 'medium'
  | 'high'
  | 'ultra'

type ExportConfig = {
  filename: string
  format: Format
  resolution: Resolution
  fps: FrameRate
  quality: Quality
  includeAudio: boolean
}

// ==================================================
// Default settings
// ==================================================

const defaults: ExportConfig = {
  filename: 'Final video',
  format: 'mp4',
  resolution: '1080p',
  fps: 30,
  quality: 'high',
  includeAudio: true,
}

const filters: SearchFilterOption<Filter>[] = [
  {
    value: 'All',
    label: 'All',
    icon: <Layers3 size={14}/>,
  },
  {
    value: 'Pending',
    label: 'Pending',
    icon: <Clock size={14}/>,
  },
  {
    value: 'Rendering',
    label: 'Rendering',
    icon: <LoaderCircle size={14}/>,
  },
  {
    value: 'Completed',
    label: 'Completed',
    icon: <CheckCircle2 size={14}/>,
  },
  {
    value: 'Failed',
    label: 'Failed',
    icon: <XCircle size={14}/>,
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

  focus:border-violet-500

  disabled:opacity-40
`

const labelClass = `
  flex min-w-0 flex-col gap-1.5

  text-[11px]

  text-gray-600
  dark:text-gray-300
`

const primaryButton = `
  inline-flex w-full

  items-center justify-center gap-2

  rounded-lg

  bg-violet-600

  px-3 py-2.5

  text-xs font-semibold text-white

  hover:bg-violet-700

  disabled:cursor-not-allowed
  disabled:opacity-40
`

// ==================================================
// Exports Tab
// ==================================================

export function ExportsTab({
  projectId,
}: {
  projectId: string
}) {
  const tracks = useEditor(state => state.tracks)

  const [search, setSearch] = useState('')

  const [filter, setFilter] =
    useState<Filter>('All')

  const [drawerOpen, setDrawerOpen] =
    useState(false)

  const [config, setConfig] =
    useState<ExportConfig>({ ...defaults })

  // ==================================================
  // Real timeline information
  // ==================================================

  const timeline = useMemo(() => {
    const visibleTracks = tracks.filter(
      track => !track.hidden,
    )

    const clips = visibleTracks.flatMap(
      track => track.clips,
    )

    const duration = clips.reduce(
      (maximum, clip) =>
        Math.max(
          maximum,
          clip.start + clip.duration,
        ),
      0,
    )

    return {
      duration,

      layers: visibleTracks.length,

      clips: clips.length,

      videos: clips.filter(
        clip => clip.type === 'video',
      ).length,

      images: clips.filter(
        clip => clip.type === 'image',
      ).length,

      audio: clips.filter(
        clip => clip.type === 'audio',
      ).length,

      texts: clips.filter(
        clip => clip.type === 'text',
      ).length,
    }
  }, [tracks])

  const audioOnly = config.format === 'mp3'

  const canConfigure =
    projectId !== 'unknown' &&
    timeline.clips > 0 &&
    timeline.duration > 0

  // ==================================================
  // Configuration
  // ==================================================

  function updateConfig<
    K extends keyof ExportConfig,
  >(
    key: K,
    value: ExportConfig[K],
  ) {
    setConfig(previous => ({
      ...previous,
      [key]: value,
    }))
  }

  function resetConfig() {
    setConfig({ ...defaults })
  }

  // ==================================================
  // Toolbar
  // ==================================================

  const toolbarActions: ToolbarAction[] = [
    {
      id: 'new',

      label: 'New export',

      icon: <Plus size={18}/>,

      accent: true,

      opensDrawer: true,

      active: drawerOpen,

      disabled: !canConfigure,

      onClick: () => setDrawerOpen(true),
    },
  ]

  // ==================================================
  // Render
  // ==================================================

  return (
    <section
      className="
        relative

        flex w-full min-w-0 min-h-0
        flex-1 flex-col

        overflow-y-auto overflow-x-hidden

        overscroll-contain

        text-xs

        text-gray-700
        dark:text-gray-100

        [scrollbar-width:thin]
        [scrollbar-color:var(--cl-scrollbar-thumb,#9ca3af)_transparent]
      "
    >

      {/* Shared toolbar */}

      <LibraryToolbar<Filter>
        search={search}

        onSearchChange={setSearch}

        placeholder="Search exports..."

        filter={{
          value: filter,
          onChange: setFilter,
          options: filters,
          defaultValue: 'All',
        }}

        count={0}

        countLabel="exports"

        actions={toolbarActions}

        disabled={drawerOpen}
      />

      {/* Export history */}

      <div
        className="
          min-w-0 flex-1

          px-2 pt-2 pb-4
        "
      >
        <div
          className="
            flex min-w-0 flex-col

            items-center justify-center

            gap-2

            px-3 py-14

            text-center
          "
        >
          {search || filter !== 'All' ? (
            <Search
              size={28}
              className="text-gray-400"
            />
          ) : (
            <Film
              size={30}
              className="text-gray-400"
            />
          )}

          <span
            className="
              text-xs font-medium

              text-gray-700
              dark:text-gray-300
            "
          >
            {search || filter !== 'All'
              ? 'No matching exports'
              : 'No exports available'}
          </span>

          <p
            className="
              max-w-xs

              text-[11px] leading-5

              text-gray-400
            "
          >
            Export history requires the
            Timeline Rendering API.
          </p>

          {search || filter !== 'All' ? (
            <button
              type="button"

              onClick={() => {
                setSearch('')
                setFilter('All')
              }}

              className="
                mt-2

                text-violet-600
                dark:text-violet-300

                hover:underline
              "
            >
              Clear filters
            </button>
          ) : (
            <button
              type="button"

              disabled={!canConfigure}

              onClick={() => setDrawerOpen(true)}

              className="
                mt-2

                inline-flex items-center gap-1.5

                text-violet-600
                dark:text-violet-300

                hover:underline

                disabled:opacity-40
              "
            >
              <Plus size={14}/>

              Configure export
            </button>
          )}
        </div>
      </div>

      {/* Shared Export Settings Drawer */}

      <Drawer
        open={drawerOpen}

        onClose={() => setDrawerOpen(false)}

        title="Export Video"

        description="Configure your project output"

        icon={<Film size={20}/>}

        side="right"

        size="md"

        footer={
          <div className="space-y-2">

            <button
              type="button"

              disabled

              title="Timeline rendering API is not implemented"

              className={primaryButton}
            >
              <Download size={15}/>

              Start Export
            </button>

            <p
              className="
                text-center text-[10px]

                text-gray-400
              "
            >
              Rendering engine connection required.
            </p>

          </div>
        }
      >

        <div className="flex min-w-0 flex-col gap-4">

          {/* Timeline summary */}

          <div
            className="
              rounded-xl

              border border-gray-200
              dark:border-white/10

              p-3
            "
          >
            <div className="mb-3 flex items-center gap-2">

              <Layers3
                size={15}
                className="text-violet-500"
              />

              <span className="text-xs font-semibold">
                Timeline Summary
              </span>

            </div>

            <div
              className="
                grid grid-cols-3 gap-3

                text-center
              "
            >
              {[
                {
                  label: 'Duration',
                  value: formatTime(timeline.duration),
                },
                {
                  label: 'Layers',
                  value: timeline.layers,
                },
                {
                  label: 'Clips',
                  value: timeline.clips,
                },
                {
                  label: 'Videos',
                  value: timeline.videos,
                },
                {
                  label: 'Images',
                  value: timeline.images,
                },
                {
                  label: 'Audio',
                  value: timeline.audio,
                },
              ].map(item => (
                <div key={item.label}>

                  <div
                    className="
                      text-sm font-semibold

                      tabular-nums
                    "
                  >
                    {item.value}
                  </div>

                  <div
                    className="
                      mt-1 text-[10px]

                      text-gray-400
                    "
                  >
                    {item.label}
                  </div>

                </div>
              ))}
            </div>
          </div>

          {/* Output settings */}

          <div className="flex items-center justify-between">

            <span
              className="
                flex items-center gap-2

                text-xs font-semibold
              "
            >
              <Settings2 size={15}/>

              Output Settings
            </span>

            <button
              type="button"

              onClick={resetConfig}

              className="
                text-[11px]

                text-violet-600
                dark:text-violet-300
              "
            >
              Reset
            </button>

          </div>

          {/* Filename */}

          <label className={labelClass}>

            File name

            <div className="relative">

              <input
                value={config.filename}

                onChange={event =>
                  updateConfig(
                    'filename',
                    event.target.value,
                  )
                }

                placeholder="Final video"

                className={`${inputClass} pr-16`}
              />

              <span
                className="
                  pointer-events-none

                  absolute right-3 top-1/2

                  -translate-y-1/2

                  text-gray-400
                "
              >
                .{config.format}
              </span>

            </div>

          </label>

          {/* Format */}

          <label className={labelClass}>

            Format

            <select
              value={config.format}

              onChange={event => {
                const format =
                  event.target.value as Format

                setConfig(previous => ({
                  ...previous,
                  format,

                  includeAudio:
                    format === 'mp3'
                      ? true
                      : previous.includeAudio,
                }))
              }}

              className={inputClass}
            >
              <option value="mp4">MP4</option>
              <option value="webm">WebM</option>
              <option value="mov">MOV</option>
              <option value="mp3">MP3 — Audio only</option>
            </select>

          </label>

          {/* Video configuration */}

          {!audioOnly && (
            <>

              <div
                className="
                  flex items-center gap-2

                  border-t border-gray-200
                  dark:border-white/10

                  pt-4

                  text-xs font-semibold
                "
              >
                <Monitor size={15}/>

                Video
              </div>

              <div className="grid grid-cols-2 gap-3">

                <label className={labelClass}>

                  Resolution

                  <select
                    value={config.resolution}

                    onChange={event =>
                      updateConfig(
                        'resolution',

                        event.target.value as Resolution,
                      )
                    }

                    className={inputClass}
                  >
                    <option value="480p">480p</option>
                    <option value="720p">720p HD</option>
                    <option value="1080p">1080p FHD</option>
                    <option value="1440p">1440p QHD</option>
                    <option value="2160p">4K UHD</option>
                  </select>

                </label>

                <label className={labelClass}>

                  Frame rate

                  <select
                    value={config.fps}

                    onChange={event =>
                      updateConfig(
                        'fps',

                        Number(
                          event.target.value,
                        ) as FrameRate,
                      )
                    }

                    className={inputClass}
                  >
                    {[24, 25, 30, 50, 60].map(fps => (
                      <option key={fps} value={fps}>
                        {fps} FPS
                      </option>
                    ))}
                  </select>

                </label>

              </div>

            </>
          )}

          {/* Quality */}

          <label className={labelClass}>

            Quality

            <select
              value={config.quality}

              onChange={event =>
                updateConfig(
                  'quality',

                  event.target.value as Quality,
                )
              }

              className={inputClass}
            >
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="ultra">Ultra</option>
            </select>

          </label>

          {/* Audio configuration */}

          <div
            className="
              flex items-center justify-between gap-2

              border-t border-gray-200
              dark:border-white/10

              pt-4
            "
          >
            <label
              htmlFor="export-audio"

              className="
                flex items-center gap-2

                text-xs font-medium
              "
            >
              <Music size={15}/>

              Include Audio
            </label>

            <input
              id="export-audio"

              type="checkbox"

              disabled={audioOnly}

              checked={
                audioOnly || config.includeAudio
              }

              onChange={event =>
                updateConfig(
                  'includeAudio',
                  event.target.checked,
                )
              }

              className="
                h-4 w-4

                accent-violet-600
              "
            />
          </div>

          {/* Output summary */}

          <div
            className="
              rounded-lg

              border border-gray-200
              dark:border-white/10

              bg-gray-50
              dark:bg-white/[0.025]

              p-3

              text-[11px]
            "
          >
            <div className="font-semibold">
              Output
            </div>

            <p className="mt-2 break-all">
              {config.filename.trim() || 'Final video'}
              .{config.format}
            </p>

            <p className="mt-1 text-gray-400">

              {audioOnly
                ? 'Audio only'
                : `${config.resolution} · ${config.fps} FPS`}

              {' · '}

              {config.quality}

              {' · '}

              {formatTime(timeline.duration)}

            </p>
          </div>

        </div>

      </Drawer>

    </section>
  )
}
