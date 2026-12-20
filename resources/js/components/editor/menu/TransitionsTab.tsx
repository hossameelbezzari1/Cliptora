
import { useMemo, useState } from 'react'

import {
  ArrowLeftRight,
  Check,
  Pencil,
  Play,
  RotateCcw,
  Save,
  Search,
  Trash2,
  Layers3,
  Boxes,
  Plus,
} from 'lucide-react'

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
  LibraryItem,
  SmartLibraryModel,
} from '../library/useSmartLibrary'

import { TransitionPreview } from '../library/TransitionPreview'

import {
  defaultTransitionSettings,
  transitionGroups,
  transitionPayload,
  transitions,
  type TransitionDefinition,
  type TransitionSettings,
  type TransitionGroup,
} from '../library/transitionCatalog'

// ==================================================
// Types
// ==================================================

type Filter = 'All' | TransitionGroup

type TransitionDrawer =
  | 'settings'
  | 'custom'
  | 'saved'
  | null

// ==================================================
// Shared styles
// ==================================================

const cnInput = `
  w-full min-w-0

  rounded-lg

  border border-gray-300
  dark:border-white/10

  bg-gray-50
  dark:bg-[#121a26]

  px-2.5 py-2

  text-xs

  text-gray-700
  dark:text-gray-100

  outline-none

  placeholder:text-gray-400

  focus:border-violet-500
`

const cnButton = `
  inline-flex items-center justify-center gap-1.5

  rounded-lg

  border border-gray-300
  dark:border-white/10

  bg-gray-50
  dark:bg-white/[0.04]

  px-2.5 py-2.5

  text-[11px]

  text-gray-600
  dark:text-gray-300

  hover:bg-gray-100
  dark:hover:bg-white/[0.08]

  disabled:cursor-not-allowed
  disabled:opacity-40
`

const cnPurple = `
  inline-flex items-center justify-center gap-2

  rounded-lg

  bg-violet-600

  px-3 py-2.5

  text-xs font-semibold text-white

  transition-colors

  hover:bg-violet-700

  disabled:cursor-not-allowed
  disabled:opacity-40
`

const cnLabel = `
  text-[11px]
  text-gray-600
  dark:text-gray-300
`

// ==================================================
// Filters
// ==================================================

const filters: SearchFilterOption<Filter>[] = [
  {
    value: 'All',
    label: 'All',
    icon: <Layers3 size={14}/>,
  },

  ...transitionGroups.map(group => ({
    value: group,
    label: group,
    icon: <ArrowLeftRight size={14}/>,
  })),
]

// ==================================================
// Helpers
// ==================================================

const clamp = (
  value: number,
  min: number,
  max: number,
) => Math.min(max, Math.max(min, value))

const isEasing = (
  value: unknown,
): value is TransitionSettings['easing'] =>
  [
    'Linear',
    'Ease In',
    'Ease Out',
    'Ease In Out',
  ].includes(String(value))

const isBlend = (
  value: unknown,
): value is TransitionSettings['blend'] =>
  [
    'Normal',
    'Screen',
    'Multiply',
  ].includes(String(value))

// ==================================================
// Load saved settings
// ==================================================

function loadedSettings(
  item: LibraryItem,
  definition: TransitionDefinition,
): TransitionSettings {
  const raw = item.payload

  return {
    duration:
      typeof raw.duration === 'number'
        ? clamp(raw.duration, 0.1, 5)
        : definition.duration,

    easing:
      isEasing(raw.easing)
        ? raw.easing
        : 'Linear',

    blend:
      isBlend(raw.blend)
        ? raw.blend
        : 'Normal',

    intensity:
      typeof raw.intensity === 'number'
        ? clamp(raw.intensity, 0, 1)
        : 1,

    applyAudio:
      typeof raw.applyAudio === 'boolean'
        ? raw.applyAudio
        : true,
  }
}

// ==================================================
// Setting Slider
// ==================================================

function SettingSlider({
  label,
  value,
  min,
  max,
  step,
  unit,
  onChange,
}: {
  label: string
  value: number
  min: number
  max: number
  step: number
  unit?: string
  onChange: (value: number) => void
}) {
  return (
    <label
      className={`
        grid min-w-0

        grid-cols-[minmax(68px,1fr)_minmax(40px,1.3fr)_64px]

        items-center gap-2

        ${cnLabel}
      `}
    >
      <span>{label}</span>

      <input
        type="range"

        aria-label={label}

        min={min}
        max={max}
        step={step}

        value={value}

        onChange={event =>
          onChange(Number(event.target.value))
        }

        className="
          min-w-0 w-full
          accent-violet-600
        "
      />

      <span className="relative min-w-0">

        <input
          type="number"

          aria-label={`${label} exact value`}

          min={min}
          max={max}
          step={step}

          value={Number(value.toFixed(2))}

          onChange={event => {
            const next = Number(event.target.value)

            if (
              event.target.value !== '' &&
              Number.isFinite(next)
            ) {
              onChange(clamp(next, min, max))
            }
          }}

          className={`
            ${cnInput}
            px-1.5

            text-center
            tabular-nums
          `}
        />

        {unit && (
          <span
            className="
              pointer-events-none

              absolute right-1 top-1/2

              -translate-y-1/2

              text-[9px]
              text-gray-400
            "
          >
            {unit}
          </span>
        )}

      </span>
    </label>
  )
}

// ==================================================
// Transitions Tab
// ==================================================

export function TransitionsTab({
  library,
}: {
  library: SmartLibraryModel
}) {
  const {
    search,
    setSearch,

    all,
    selected,
    tracks,

    busy,

    refresh,
    remove,
    save,
  } = library

  // ==================================================
  // State
  // ==================================================

  const [filter, setFilter] =
    useState<Filter>('All')

  const [chosenId, setChosenId] =
    useState('cross-fade')

  const [settings, setSettings] =
    useState<TransitionSettings>(() =>
      defaultTransitionSettings(transitions[0]),
    )

  const [progress, setProgress] =
    useState(0)

  const [customName, setCustomName] =
    useState('')

  const [message, setMessage] =
    useState('')

  const [savedSearch, setSavedSearch] =
    useState('')

  const [activeDrawer, setActiveDrawer] =
    useState<TransitionDrawer>(null)

  // ==================================================
  // Active transition
  // ==================================================

  const activeEntry =
    transitions.find(
      item => item.id === chosenId,
    ) ?? transitions[0]

  // ==================================================
  // Catalog filtering
  // ==================================================

  const query = search
    .trim()
    .toLowerCase()

  const shown = useMemo(
    () => transitions.filter(item =>
      (
        filter === 'All' ||
        item.group === filter
      ) &&
      `${item.name} ${item.group}`
        .toLowerCase()
        .includes(query),
    ),
    [filter, query],
  )

  // ==================================================
  // Saved transitions
  // ==================================================

  const savedTransitions = all.filter(item =>
    item.kind === 'effect' &&
    item.payload.preset_type === 'transition' &&
    item.parent_id === null,
  )

  const saved = savedTransitions.filter(item =>
    item.name
      .toLowerCase()
      .includes(savedSearch.trim().toLowerCase()),
  )

  // ==================================================
  // Detect adjacent clips
  // ==================================================

  const cut = useMemo(() => {
    if (
      !selected ||
      (
        selected.type !== 'video' &&
        selected.type !== 'image'
      )
    ) {
      return null
    }

    const track = tracks.find(track =>
      track.clips.some(
        clip =>
          clip.client_id === selected.client_id,
      ),
    )

    if (
      !track ||
      track.locked ||
      selected.locked
    ) {
      return null
    }

    const end =
      selected.start + selected.duration

    const neighbor = [...track.clips]
      .filter(clip =>
        clip.client_id !== selected.client_id &&
        (
          clip.type === 'video' ||
          clip.type === 'image'
        ),
      )
      .sort((a, b) =>
        Math.abs(a.start - end) -
        Math.abs(b.start - end),
      )[0]

    if (
      !neighbor ||
      Math.abs(neighbor.start - end) > 0.15 ||
      neighbor.locked
    ) {
      return null
    }

    return {
      outgoing: selected,
      incoming: neighbor,
    }
  }, [selected, tracks])

  // ==================================================
  // Drawer handlers
  // ==================================================

  const closeDrawer = () => {
    setActiveDrawer(null)
  }

  const openSettings = () => {
    setActiveDrawer('settings')
  }

  const openCustomDrawer = () => {
    setActiveDrawer('custom')
  }

  const openSavedDrawer = () => {
    setSavedSearch(search)
    setActiveDrawer('saved')
  }

  // ==================================================
  // Transition selection
  // ==================================================

  const select = (
    entry: TransitionDefinition,
  ) => {
    setChosenId(entry.id)

    setSettings(
      defaultTransitionSettings(entry),
    )

    setProgress(0)
    setMessage('')

    setActiveDrawer('settings')
  }

  const patchSetting = <
    K extends keyof TransitionSettings,
  >(
    key: K,
    value: TransitionSettings[K],
  ) => {
    setSettings(previous => ({
      ...previous,
      [key]: value,
    }))
  }

  const resetSettings = () => {
    setSettings(
      defaultTransitionSettings(activeEntry),
    )

    setProgress(0)
    setMessage('')
  }

  // ==================================================
  // Load saved transition
  // ==================================================

  const selectSaved = (
    item: LibraryItem,
  ) => {
    const reference = String(
      item.payload.transition_id ??
      'cross-fade',
    )

    const entry =
      transitions.find(
        item => item.id === reference,
      ) ?? transitions[0]

    setChosenId(entry.id)

    setSettings(
      loadedSettings(item, entry),
    )

    setProgress(0)

    setMessage(
      `Loaded "${item.name}". The saved preset remains unchanged.`,
    )

    setActiveDrawer('settings')
  }

  // ==================================================
  // Edit copy
  // ==================================================

  const editCopy = (
    item: LibraryItem,
  ) => {
    selectSaved(item)

    setCustomName(`${item.name} copy`)

    setActiveDrawer('custom')
  }

  // ==================================================
  // Attach transition to selected cut
  // ==================================================

  const attach = (
    name: string,
    entry: TransitionDefinition,
    config: TransitionSettings,
  ) => {
    if (!cut) {
      setMessage(
        'Select a visual clip directly followed by another visual clip on the same unlocked layer.',
      )

      return
    }

    const state = useEditor.getState()

    const metadata = {
      ...transitionPayload(entry, config),

      name,

      from_clip_id:
        cut.outgoing.client_id,

      to_clip_id:
        cut.incoming.client_id,
    }

    const stack =
      cut.outgoing.props?.effect_stack ?? []

    const remaining = stack.filter(element =>
      element.preset_type !== 'transition' ||
      element.to_clip_id !==
        cut.incoming.client_id,
    )

    state.patchProps(
      cut.outgoing.client_id,
      {
        effect_stack: [
          ...remaining,
          metadata,
        ],
      },
    )

    setMessage(
      `Settings attached to the cut: ${cut.outgoing.name} → ${cut.incoming.name}. Rendering requires engine support.`,
    )
  }

  // ==================================================
  // Save handlers
  // ==================================================

  const savePreset = () => {
    if (busy) return

    void save(
      'effect',

      activeEntry.name,

      transitionPayload(
        activeEntry,
        settings,
      ),

      null,
    )
  }

  const saveCustom = () => {
    const name = customName.trim()

    if (busy || !name) return

    void save(
      'effect',

      name,

      transitionPayload(
        activeEntry,
        settings,
      ),

      null,
    )
  }

  // ==================================================
  // Shared toolbar actions
  // ==================================================

  const toolbarActions: ToolbarAction[] = [
    {
      id: 'custom',

      label: 'Save custom transition',

      icon: <Plus size={17}/>,

      active: activeDrawer === 'custom',

      opensDrawer: true,

      onClick: openCustomDrawer,
    },

    {
      id: 'saved',

      label:
        `Saved Transitions (${savedTransitions.length})`,

      icon: <Boxes size={16}/>,

      active: activeDrawer === 'saved',

      accent: true,

      separatorBefore: true,

      opensDrawer: true,

      onClick: openSavedDrawer,
    },
  ]

  // ==================================================
  // Drawer configuration
  // ==================================================

  const drawerConfig = {
    settings: {
      title: activeEntry.name,

      description:
        `${activeEntry.group} · Transition settings`,

      icon: <ArrowLeftRight size={20}/>,
    },

    custom: {
      title: 'Save Custom Transition',

      description:
        'Save a reusable transition preset',

      icon: <Plus size={20}/>,
    },

    saved: {
      title: 'Saved Transitions',

      description:
        'Manage your saved transition presets',

      icon: <Boxes size={20}/>,
    },
  }

  const currentDrawer = activeDrawer
    ? drawerConfig[activeDrawer]
    : null

  const drawerActions: ToolbarAction[] = [
    {
      id: 'settings',

      label: 'Transition settings',

      icon: <ArrowLeftRight size={16}/>,

      active: activeDrawer === 'settings',

      onClick: openSettings,
    },

    {
      id: 'reset',

      label: 'Reset transition settings',

      icon: <RotateCcw size={15}/>,

      onClick: resetSettings,
    },

    ...toolbarActions.map(action => ({
      ...action,
      opensDrawer: false,
    })),
  ]

  // ==================================================
  // Render
  // ==================================================

  return (
    <section
      className="
        cl-transitions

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
          CATALOG STYLES
      ========================================== */}

      <style>{`
        .cl-transitions-card-grid {
          display: grid;

          grid-template-columns:
            repeat(
              auto-fill,
              minmax(min(100%,110px),1fr)
            );

          gap: 9px;
        }

        .cl-transitions-card {
          min-width: 0;
          overflow: hidden;

          border-radius: 9px;

          border:
            1px solid light-dark(
              #dfe3e8,
              #2e3b4b
            );

          background:
            light-dark(
              #ffffff,
              #17202b
            );

          text-align: left;

          transition:
            border-color .15s,
            background .15s;
        }

        .cl-transitions-card:hover {
          border-color: #8e63d9;

          background:
            light-dark(
              #f4f0fb,
              #1c2634
            );
        }

        .cl-transitions-card[aria-pressed="true"] {
          border-color: #a477fa;

          background:
            light-dark(
              #f1ebfa,
              #262035
            );
        }

        .cl-transitions-card:focus-visible {
          outline: 2px solid #a477fa;
          outline-offset: 2px;
        }

        @container (max-width:300px) {
          .cl-transitions-card-grid {
            grid-template-columns:
              repeat(2,minmax(0,1fr));

            gap: 7px;
          }
        }

        @container (min-width:460px) {
          .cl-transitions-card-grid {
            grid-template-columns:
              repeat(4,minmax(0,1fr));
          }
        }
      `}</style>

      {/* ==========================================
          SHARED LIBRARY TOOLBAR
      ========================================== */}

      <LibraryToolbar<Filter>
        search={search}

        onSearchChange={setSearch}

        placeholder="Search transitions..."

        filter={{
          value: filter,

          onChange: setFilter,

          options: filters,

          defaultValue: 'All',
        }}

        count={shown.length}

        countLabel="transitions"

        actions={toolbarActions}

        disabled={activeDrawer !== null}
      />

      {/* ==========================================
          TRANSITION CATALOG
      ========================================== */}

      <div
        className="
          relative z-0

          min-w-0 flex-1

          px-2 pt-2 pb-4
        "
      >

        <div
          className="cl-transitions-card-grid"

          aria-label="Transition catalog"
        >
          {shown.map(entry => (
            <button
              key={entry.id}

              type="button"

              title={`Configure ${entry.name}`}

              aria-pressed={
                activeEntry.id === entry.id
              }

              aria-haspopup="dialog"

              onClick={() => select(entry)}

              className="cl-transitions-card"
            >

              {/* Thumbnail */}

              <div
                className="
                  relative w-full

                  aspect-[1.44]

                  overflow-hidden

                  bg-[#1b202a]
                "
              >
                <img
                  src={entry.thumbnail}

                  alt=""

                  loading="lazy"

                  draggable={false}

                  className="
                    h-full w-full

                    object-cover
                  "
                />

                <span
                  className="
                    absolute left-1.5 top-1.5

                    rounded-md

                    bg-black/25

                    backdrop-blur-md

                    p-1

                    text-white/90
                  "
                >
                  <ArrowLeftRight size={12}/>
                </span>

                <span
                  className="
                    absolute bottom-1.5 right-1.5

                    rounded-md

                    bg-black/40

                    backdrop-blur-md

                    px-1.5 py-0.5

                    text-[9px]

                    font-medium

                    text-white
                  "
                >
                  {entry.duration.toFixed(1)}s
                </span>

              </div>

              {/* Card information */}

              <div
                className="
                  min-w-0

                  border-t border-gray-200/70
                  dark:border-white/[0.07]

                  px-2 py-2
                "
              >
                <div
                  title={entry.name}

                  className="
                    truncate

                    text-[11px]
                    font-semibold
                  "
                >
                  {entry.name}
                </div>

                <div
                  title={entry.group}

                  className="
                    mt-0.5 truncate

                    text-[10px]

                    text-gray-500
                    dark:text-gray-400
                  "
                >
                  {entry.group}
                </div>
              </div>

            </button>
          ))}
        </div>

        {/* Empty state */}

        {shown.length === 0 && (
          <div
            className="
              flex flex-col

              items-center justify-center

              gap-2

              px-3 py-10

              text-center
            "
          >
            <Search
              size={24}

              className="text-gray-400"
            />

            <span
              className="
                text-xs

                text-gray-600
                dark:text-gray-300
              "
            >
              No transitions found
            </span>

            <span
              className="
                text-[10px]

                text-gray-400
              "
            >
              Try another search or category.
            </span>

            <button
              type="button"

              onClick={() => {
                setSearch('')
                setFilter('All')
              }}

              className="
                mt-1

                bg-transparent

                text-[11px] font-medium

                text-violet-600
                dark:text-violet-300

                hover:underline
              "
            >
              Clear filters
            </button>

          </div>
        )}

        {/* Preview information */}

        {shown.length > 0 && (
          <p
            className="
              mt-4 flex items-start gap-1.5

              text-[10px] leading-4

              text-gray-400
              dark:text-gray-500
            "
          >
            <Check
              size={12}

              className="mt-0.5 shrink-0"
            />

            <span>
              Transition previews are illustrative.
              Timeline and export rendering require
              engine support.
            </span>
          </p>
        )}

      </div>

      {/* ==========================================
          SHARED TRANSITIONS DRAWER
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
              {transitions.length} built-in transitions
            </span>

            <span>
              {savedTransitions.length} saved
            </span>
          </div>
        }
      >

        <div
          className="
            flex w-full min-w-0
            flex-col gap-4
          "
        >

          {/* ======================================
              TRANSITION SETTINGS
          ====================================== */}

          {activeDrawer === 'settings' && (
            <>

              {/* Live transition preview */}

              <div
                className="
                  min-w-0

                  overflow-hidden

                  rounded-xl
                "
              >
                <TransitionPreview
                  entry={activeEntry}

                  settings={settings}

                  progress={progress}

                  onProgress={setProgress}
                />
              </div>

              {/* Transition information */}

              <div
                className="
                  flex min-w-0

                  items-start gap-3
                "
              >
                <img
                  src={activeEntry.thumbnail}

                  alt=""

                  className="
                    h-14 w-20

                    shrink-0

                    rounded-lg

                    object-cover
                  "
                />

                <div className="min-w-0 flex-1">

                  <h3
                    className="
                      truncate

                      text-sm font-semibold

                      text-gray-900
                      dark:text-white
                    "
                  >
                    {activeEntry.name}
                  </h3>

                  <div
                    className="
                      mt-1 flex flex-wrap gap-2

                      text-[10px]
                    "
                  >
                    <span
                      className="
                        text-violet-600
                        dark:text-violet-300
                      "
                    >
                      {activeEntry.group}
                    </span>

                    <span
                      className="
                        text-gray-500
                        dark:text-gray-400
                      "
                    >
                      CSS Preview
                    </span>
                  </div>

                  <p
                    className="
                      mt-2

                      text-[11px] leading-5

                      text-gray-500
                      dark:text-gray-400
                    "
                  >
                    {activeEntry.description}
                  </p>

                </div>
              </div>

              {/* Settings form */}

              <div
                className="
                  flex min-w-0

                  flex-col gap-3

                  border-t border-gray-200/70
                  dark:border-white/[0.07]

                  pt-4
                "
              >

                <SettingSlider
                  label="Duration"

                  value={settings.duration}

                  min={0.1}
                  max={5}
                  step={0.05}

                  onChange={value =>
                    patchSetting(
                      'duration',
                      value,
                    )
                  }
                />

                {/* Easing */}

                <label
                  className={`
                    grid min-w-0

                    grid-cols-[minmax(70px,1fr)_minmax(0,1.7fr)]

                    items-center gap-2

                    ${cnLabel}
                  `}
                >
                  Easing

                  <select
                    value={settings.easing}

                    onChange={event =>
                      patchSetting(
                        'easing',

                        event.target.value as
                          TransitionSettings['easing'],
                      )
                    }

                    className={cnInput}
                  >
                    {([
                      'Linear',
                      'Ease In',
                      'Ease Out',
                      'Ease In Out',
                    ] as const).map(value => (
                      <option
                        key={value}

                        value={value}
                      >
                        {value}
                      </option>
                    ))}
                  </select>
                </label>

                {/* Blend mode */}

                <label
                  className={`
                    grid min-w-0

                    grid-cols-[minmax(70px,1fr)_minmax(0,1.7fr)]

                    items-center gap-2

                    ${cnLabel}
                  `}
                >
                  Blend Mode

                  <select
                    value={settings.blend}

                    onChange={event =>
                      patchSetting(
                        'blend',

                        event.target.value as
                          TransitionSettings['blend'],
                      )
                    }

                    className={cnInput}
                  >
                    {([
                      'Normal',
                      'Screen',
                      'Multiply',
                    ] as const).map(value => (
                      <option
                        key={value}

                        value={value}
                      >
                        {value}
                      </option>
                    ))}
                  </select>
                </label>

                {/* Intensity */}

                <SettingSlider
                  label="Intensity"

                  value={settings.intensity}

                  min={0}
                  max={1}
                  step={0.05}

                  onChange={value =>
                    patchSetting(
                      'intensity',
                      value,
                    )
                  }
                />

                {/* Apply audio */}

                <label
                  className={`
                    flex min-w-0

                    items-center justify-between gap-2

                    ${cnLabel}
                  `}
                >
                  Apply to audio

                  <input
                    type="checkbox"

                    checked={settings.applyAudio}

                    onChange={event =>
                      patchSetting(
                        'applyAudio',

                        event.target.checked,
                      )
                    }

                    className="
                      h-4 w-4

                      accent-violet-600
                    "
                  />
                </label>

              </div>

              {/* Transition actions */}

              <div
                className="
                  flex min-w-0 flex-col gap-2

                  border-t border-gray-200/70
                  dark:border-white/[0.07]

                  pt-4
                "
              >

                <button
                  type="button"

                  disabled={busy}

                  onClick={savePreset}

                  className={`${cnPurple} w-full`}
                >
                  <Save size={15}/>

                  {busy
                    ? 'Saving...'
                    : 'Save preset to library'
                  }
                </button>

                <button
                  type="button"

                  disabled={!cut || busy}

                  title={
                    !cut
                      ? 'Select two adjacent visual clips on the same unlocked layer'
                      : 'Attach transition to cut'
                  }

                  onClick={() =>
                    attach(
                      activeEntry.name,
                      activeEntry,
                      settings,
                    )
                  }

                  className={`${cnButton} w-full`}
                >
                  <ArrowLeftRight size={14}/>

                  Attach to selected cut
                </button>

                <p
                  className="
                    text-[10px] leading-4

                    text-gray-500
                    dark:text-gray-400
                  "
                >
                  {cut
                    ? `${cut.outgoing.name} → ${cut.incoming.name}`
                    : 'Select a visual clip directly followed by another visual clip on the same unlocked layer.'
                  }
                </p>

              </div>

            </>
          )}

          {/* ======================================
              SAVE CUSTOM TRANSITION
          ====================================== */}

          {activeDrawer === 'custom' && (
            <>

              <div className="min-w-0">

                <TransitionPreview
                  entry={activeEntry}

                  settings={settings}

                  progress={progress}

                  onProgress={setProgress}
                />

              </div>

              <div
                className="
                  flex min-w-0

                  items-center gap-3

                  border-b border-gray-200/70
                  dark:border-white/[0.07]

                  pb-3
                "
              >
                <img
                  src={activeEntry.thumbnail}

                  alt=""

                  className="
                    h-12 w-16

                    shrink-0

                    rounded-md

                    object-cover
                  "
                />

                <div className="min-w-0 flex-1">

                  <div
                    className="
                      truncate

                      text-xs font-medium
                    "
                  >
                    {activeEntry.name}
                  </div>

                  <div
                    className="
                      mt-1

                      text-[10px]

                      text-gray-500
                      dark:text-gray-400
                    "
                  >
                    {activeEntry.group}
                    {' · '}
                    {settings.duration.toFixed(2)}s
                  </div>

                </div>

              </div>

              <p
                className="
                  text-[11px] leading-5

                  text-gray-500
                  dark:text-gray-400
                "
              >
                Save the currently configured
                transition as a reusable preset.
              </p>

              <label
                className={`
                  flex min-w-0 flex-col gap-1.5

                  ${cnLabel}
                `}
              >
                Preset name

                <input
                  value={customName}

                  placeholder="My custom transition"

                  onChange={event =>
                    setCustomName(event.target.value)
                  }

                  className={cnInput}
                />
              </label>

              <button
                type="button"

                disabled={
                  busy ||
                  !customName.trim()
                }

                onClick={saveCustom}

                className={`${cnPurple} w-full`}
              >
                <Save size={15}/>

                {busy
                  ? 'Saving...'
                  : 'Save custom transition'
                }
              </button>

              <button
                type="button"

                onClick={openSettings}

                className={`${cnButton} w-full`}
              >
                <ArrowLeftRight size={14}/>

                Configure transition
              </button>

            </>
          )}

          {/* ======================================
              SAVED TRANSITIONS
          ====================================== */}

          {activeDrawer === 'saved' && (
            <>

              <LibraryToolbar
                search={savedSearch}

                onSearchChange={setSavedSearch}

                placeholder="Search saved transitions..."

                count={saved.length}

                countLabel="saved transitions"

                topOffset={-16}

                actions={[
                  {
                    id: 'refresh',

                    label: 'Refresh saved transitions',

                    icon: <RotateCcw size={14}/>,

                    disabled: busy,

                    onClick: () => void refresh(),
                  },
                ]}
              />

              <div
                className="
                  min-w-0

                  divide-y divide-gray-200/80
                  dark:divide-white/[0.07]
                "
              >
                {saved.map(item => {
                  const preset =
                    transitions.find(
                      entry =>
                        entry.id ===
                          item.payload.transition_id,
                    ) ?? transitions[0]

                  const presetSettings =
                    loadedSettings(item, preset)

                  const rowActions: ToolbarAction[] = [
                    {
                      id: 'preview',

                      label: `Preview ${item.name}`,

                      icon: <Play size={14}/>,

                      disabled: busy,

                      onClick: () =>
                        selectSaved(item),
                    },

                    {
                      id: 'edit',

                      label: `Edit a copy of ${item.name}`,

                      icon: <Pencil size={14}/>,

                      disabled: busy,

                      onClick: () =>
                        editCopy(item),
                    },

                    {
                      id: 'delete',

                      label: `Delete ${item.name}`,

                      icon: (
                        <Trash2
                          size={14}

                          className="
                            hover:text-rose-500
                          "
                        />
                      ),

                      disabled: busy,

                      onClick: () =>
                        void remove(item),
                    },
                  ]

                  return (
                    <div
                      key={item.id}

                      className="
                        flex min-w-0

                        items-center gap-2

                        bg-transparent

                        px-1 py-2.5

                        transition-colors

                        hover:bg-gray-500/[0.035]
                        dark:hover:bg-white/[0.035]
                      "
                    >
                      <img
                        src={preset.thumbnail}

                        alt=""

                        className="
                          h-10 w-14

                          shrink-0

                          rounded-md

                          object-cover
                        "
                      />

                      <div className="min-w-0 flex-1">

                        <div
                          title={item.name}

                          className="
                            truncate

                            text-[11px]

                            font-semibold

                            text-gray-700
                            dark:text-gray-200
                          "
                        >
                          {item.name}
                        </div>

                        <div
                          className="
                            mt-0.5 truncate

                            text-[10px]

                            text-gray-500
                            dark:text-gray-400
                          "
                        >
                          {preset.group}
                          {' · '}
                          {presetSettings.duration.toFixed(2)}s
                        </div>

                      </div>

                      <ToolbarActions
                        actions={rowActions}
                      />

                    </div>
                  )
                })}
              </div>

              {/* Empty saved transitions */}

              {saved.length === 0 && (
                <div
                  className="
                    flex flex-col

                    items-center justify-center

                    gap-2

                    px-3 py-8

                    text-center
                  "
                >
                  {savedSearch
                    ? (
                      <Search
                        size={24}

                        className="text-gray-400"
                      />
                    )
                    : (
                      <Boxes
                        size={24}

                        className="text-gray-400"
                      />
                    )
                  }

                  <span
                    className="
                      text-xs

                      text-gray-600
                      dark:text-gray-300
                    "
                  >
                    {savedSearch
                      ? 'No matching transitions'
                      : 'No saved transitions yet'
                    }
                  </span>

                  {!savedSearch && (
                    <button
                      type="button"

                      onClick={openCustomDrawer}

                      className="
                        inline-flex items-center gap-1.5

                        bg-transparent

                        text-[11px] font-medium

                        text-violet-600
                        dark:text-violet-300
                      "
                    >
                      <Plus size={14}/>

                      Create custom transition
                    </button>
                  )}

                </div>
              )}

            </>
          )}

          {/* ======================================
              STATUS MESSAGE
          ====================================== */}

          {message && (
            <div
              role="status"

              className="
                flex min-w-0

                items-start gap-2

                border-t border-gray-200/70
                dark:border-white/[0.07]

                pt-3

                text-[11px] leading-5

                text-gray-600
                dark:text-gray-300
              "
            >
              <Check
                size={14}

                className="
                  mt-0.5 shrink-0

                  text-violet-500
                "
              />

              <span>{message}</span>
            </div>
          )}

        </div>

      </Drawer>

    </section>
  )
}
