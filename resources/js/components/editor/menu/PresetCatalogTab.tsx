
import { useMemo, useState } from 'react'

import {
  Check,
  Clapperboard,
  Pencil,
  Play,
  RotateCcw,
  Save,
  SlidersHorizontal,
  Trash2,
  Layers3,
  Boxes,
  Plus,
  Search,
  type LucideIcon,
} from 'lucide-react'

import { animations, effects } from '../../../lib/catalog'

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

// ==================================================
// Types
// ==================================================

type PresetTab = 'effects' | 'animations'

type CatalogPreset =
  | (typeof effects)[number]
  | (typeof animations)[number]

type ParamValue = number | boolean | string

type ParamRecord = Record<string, ParamValue>

type PresetDrawer =
  | 'settings'
  | 'custom'
  | 'saved'
  | null

// ==================================================
// Constants
// ==================================================

const ASSETS = '/assets/cliptora-presets/'

const inputClass = `
  min-w-0 rounded-lg

  border border-gray-300
  dark:border-white/10

  bg-gray-50
  dark:bg-[#111721]

  px-2.5 py-2

  text-xs
  text-gray-700
  dark:text-gray-100

  outline-none

  placeholder:text-gray-400

  focus:border-violet-500
`

const gradientButton = `
  inline-flex items-center justify-center gap-2

  rounded-lg
  border border-violet-500

  bg-violet-600

  px-3 py-2.5

  text-[11px] font-semibold text-white

  transition-colors

  hover:bg-violet-700

  disabled:cursor-not-allowed
  disabled:opacity-40
`

const prettyName = (name: string) =>
  name
    .replace(/_/g, ' ')
    .replace(/\b\w/g, match => match.toUpperCase())

const clamp = (
  n: number,
  a: number,
  b: number,
) => Math.min(b, Math.max(a, n))

// ==================================================
// Preset thumbnails
// ==================================================

const EFFECT_THUMBNAILS: Record<string, string> = {
  // Color
  'brightness': 'brightness.webp',
  'contrast': 'contrast.webp',
  'saturation': 'saturation.webp',
  'exposure': 'exposure.webp',
  'temperature': 'temperature.webp',
  'tint': 'tint.webp',
  'hue': 'hue.webp',
  'gamma': 'gamma.webp',
  'vibrance': 'vibrance.webp',
  'curves': 'curves.webp',

  // Looks
  'black-and-white': 'black-and-white.webp',
  'sepia': 'sepia.webp',
  'vintage': 'vintage.webp',
  'cinematic-lut': 'cinematic-lut.webp',
  'film-grain': 'film-grain.webp',
  'vignette': 'vignette.webp',
  'glow': 'glow.webp',
  'bloom': 'bloom.webp',
  'light-leak': 'light-leak.webp',
  'sharpen': 'sharpen.webp',

  // Blur
  'gaussian-blur': 'gaussian-blur.webp',
  'motion-blur': 'motion-blur.webp',
  'radial-blur': 'radial-blur.webp',
  'pixelate': 'pixelate.webp',
  'mosaic': 'mosaic.webp',
  'lens-distortion': 'lens-distortion.webp',
  'chromatic-aberration': 'chromatic-aberration.webp',
  'rgb-glitch': 'rgb-glitch.webp',
  'vhs': 'vhs.webp',
  'scanlines': 'scanlines.webp',

  // Visual
  'chroma-key': 'chroma-key.webp',
  'edge-detect': 'edge-detect.webp',
  'posterize': 'posterize.webp',
  'invert': 'invert.webp',
  'mirror': 'mirror.webp',
  'ripple': 'ripple.webp',
  'wave': 'wave.webp',
  'drop-shadow': 'drop-shadow.webp',
  'outline': 'outline.webp',
  'noise': 'noise.webp',

  // Audio
  'volume': 'volume.webp',
  'fade-in': 'fade-in.webp',
  'fade-out': 'fade-out.webp',
  'equalizer': 'equalizer.webp',
  'high-pass': 'high-pass.webp',
  'low-pass': 'low-pass.webp',
  'compressor': 'compressor.webp',
  'limiter': 'limiter.webp',
  'reverb': 'reverb.webp',
  'noise-gate': 'noise-gate.webp',
}

const ANIMATION_THUMBNAILS: Record<string, string> = {
  'fade-in': 'fade-in.webp',
  'fade-out': 'fade-out.webp',
  'slide-left': 'slide-left.webp',
  'slide-right': 'slide-right.webp',
  'zoom-in': 'zoom-in.webp',
  'zoom-out': 'zoom-out.webp',
  'rotate': 'rotate.webp',
  'bounce': 'bounce.webp',
}

function normalizePresetName(name: string): string {
  return name
    .trim()
    .toLowerCase()
    .replace(/&/g, ' and ')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
}

function thumbnail(
  name: string,
  group = '',
  kind: PresetTab = 'effects',
): string {
  const key = normalizePresetName(name)

  if (kind === 'effects') {
    const exact = EFFECT_THUMBNAILS[key]

    if (exact) {
      return `${ASSETS}${exact}`
    }
  }

  if (kind === 'animations') {
    const exact = ANIMATION_THUMBNAILS[key]

    if (exact) {
      return `${ASSETS}${exact}`
    }

    if (/fade-out|outro/.test(key))
      return `${ASSETS}fade-out.webp`

    if (/fade|opacity|appear/.test(key))
      return `${ASSETS}fade-in.webp`

    if (/slide-right|move-right/.test(key))
      return `${ASSETS}slide-right.webp`

    if (/slide|move/.test(key))
      return `${ASSETS}slide-left.webp`

    if (/zoom-out|scale-down|shrink/.test(key))
      return `${ASSETS}zoom-out.webp`

    if (/zoom|scale|grow/.test(key))
      return `${ASSETS}zoom-in.webp`

    if (/rotate|spin|turn/.test(key))
      return `${ASSETS}rotate.webp`

    if (/bounce|spring|elastic/.test(key))
      return `${ASSETS}bounce.webp`

    return `${ASSETS}fade-in.webp`
  }

  const category = normalizePresetName(group)

  if (category === 'color')
    return `${ASSETS}cinematic-lut.webp`

  if (category === 'looks')
    return `${ASSETS}vintage.webp`

  if (category === 'blur')
    return `${ASSETS}gaussian-blur.webp`

  if (category === 'visual')
    return `${ASSETS}outline.webp`

  if (category === 'audio')
    return `${ASSETS}volume.webp`

  return `${ASSETS}cinematic-lut.webp`
}

// ==================================================
// Default parameters
// ==================================================

function defaultValue(key: string): ParamValue {
  const lower = key.toLowerCase()

  if (
    /^(enabled|active|loop|reverse|mirror|repeat|visible)$/
      .test(lower)
  ) return true

  if (/quality/.test(lower))
    return 'Medium'

  if (/easing|ease/.test(lower))
    return 'Ease In Out'

  if (/direction/.test(lower))
    return 'Left'

  if (/duration/.test(lower))
    return 1

  if (/delay|offset|start/.test(lower))
    return 0

  if (/count|iterations/.test(lower))
    return 2

  if (/rotation|angle/.test(lower))
    return 0

  if (/speed/.test(lower))
    return 1

  return 0.5
}

// ==================================================
// Numeric parameter configuration
// ==================================================

function configFor(name: string): {
  min: number
  max: number
  step: number
} {
  const p = name.toLowerCase()

  if (/duration|delay|offset/.test(p))
    return {
      min: 0,
      max: 60,
      step: 0.05,
    }

  if (/rotation|angle/.test(p))
    return {
      min: -360,
      max: 360,
      step: 1,
    }

  if (/count|iterations/.test(p))
    return {
      min: 1,
      max: 100,
      step: 1,
    }

  if (/speed/.test(p))
    return {
      min: 0.1,
      max: 8,
      step: 0.1,
    }

  if (/scale/.test(p))
    return {
      min: 0,
      max: 4,
      step: 0.01,
    }

  return {
    min: 0,
    max: 1,
    step: 0.01,
  }
}

// ==================================================
// Setting
// ==================================================

function Setting({
  name,
  value,
  onChange,
}: {
  name: string
  value: ParamValue
  onChange: (value: ParamValue) => void
}) {
  const label = prettyName(name)

  // Boolean

  if (typeof value === 'boolean') {
    return (
      <label
        className="
          flex min-h-9 min-w-0
          items-center justify-between gap-3

          text-[11px]
          text-gray-600
          dark:text-gray-300
        "
      >
        <span>{label}</span>

        <input
          type="checkbox"
          aria-label={label}
          className="
            h-4 w-4 shrink-0
            accent-violet-600
          "
          checked={value}
          onChange={event =>
            onChange(event.target.checked)
          }
        />
      </label>
    )
  }

  // String

  if (typeof value === 'string') {
    const options =
      /quality/i.test(name)
        ? ['Low', 'Medium', 'High', 'Ultra']
        : /easing|ease/i.test(name)
          ? [
              'Linear',
              'Ease In',
              'Ease Out',
              'Ease In Out',
            ]
          : /direction/i.test(name)
            ? ['Left', 'Right', 'Up', 'Down']
            : [value]

    const availableOptions = options.includes(value)
      ? options
      : [value, ...options]

    return (
      <label
        className="
          flex min-w-0 flex-col gap-1.5

          text-[11px]
          text-gray-600
          dark:text-gray-300
        "
      >
        <span>{label}</span>

        <select
          className={`${inputClass} w-full`}
          aria-label={label}
          value={value}
          onChange={event =>
            onChange(event.target.value)
          }
        >
          {availableOptions.map(option => (
            <option
              key={option}
              value={option}
            >
              {option}
            </option>
          ))}
        </select>
      </label>
    )
  }

  // Numeric

  const { min, max, step } = configFor(name)

  const nextValue = (n: number) =>
    onChange(
      Number(
        clamp(n, min, max).toFixed(3),
      ),
    )

  return (
    <div
      className="
        grid min-w-0 min-h-9

        grid-cols-[minmax(60px,1fr)_minmax(40px,1.3fr)_64px]

        items-center gap-2

        text-[11px]
      "
    >
      <label
        title={label}
        className="
          min-w-0 truncate

          text-gray-600
          dark:text-gray-300
        "
      >
        {label}
      </label>

      <input
        type="range"
        aria-label={`${label} slider`}

        value={clamp(value, min, max)}

        min={min}
        max={max}
        step={step}

        onChange={event =>
          nextValue(Number(event.target.value))
        }

        className="
          min-w-0 w-full
          accent-violet-600
        "
      />

      <input
        type="number"
        aria-label={`${label} value`}

        value={value}

        min={min}
        max={max}
        step={step}

        onChange={event => {
          if (event.target.value === '') return

          const n = Number(event.target.value)

          if (Number.isFinite(n)) {
            nextValue(n)
          }
        }}

        className={`
          ${inputClass}

          w-full px-1.5

          text-center
          tabular-nums
        `}
      />
    </div>
  )
}

// ==================================================
// Preset Picture
// ==================================================

function PresetPicture({
  name,
  group,
  kind,
  className = '',
}: {
  name: string
  group?: string
  kind: PresetTab
  className?: string
}) {
  return (
    <div
      className={`
        relative overflow-hidden

        bg-gradient-to-br
        from-[#243853]
        via-[#273a5a]
        to-[#111827]

        ${className}
      `}
    >
      <img
        src={thumbnail(name, group, kind)}
        alt=""
        draggable={false}
        loading="lazy"
        className="h-full w-full object-cover"
      />
    </div>
  )
}

// ==================================================
// Transparent icon button
// ==================================================

function IconButton({
  icon: Icon,
  title,
  onClick,
  disabled = false,
  danger = false,
}: {
  icon: LucideIcon
  title: string
  onClick: () => void
  disabled?: boolean
  danger?: boolean
}) {
  return (
    <button
      type="button"
      title={title}
      aria-label={title}

      disabled={disabled}

      onClick={onClick}

      className={`
        inline-flex h-7 w-7 shrink-0

        items-center justify-center

        rounded-md

        border-0
        bg-transparent
        shadow-none

        transition-colors

        focus-visible:outline
        focus-visible:outline-violet-500

        disabled:cursor-not-allowed
        disabled:opacity-35

        ${
          danger
            ? `
              text-gray-400

              hover:text-red-600
              dark:hover:text-red-400
            `
            : `
              text-gray-500
              dark:text-gray-400

              hover:text-violet-600
              dark:hover:text-violet-300
            `
        }
      `}
    >
      <Icon size={15}/>
    </button>
  )
}

// ==================================================
// Preset Catalog
// ==================================================

export function PresetCatalogTab({
  library,
  tab,
}: {
  library: SmartLibraryModel
  tab: PresetTab
}) {
  const {
    search,
    setSearch,

    name,
    setName,

    selected,
    busy,

    save,
    all,
    refresh,
    apply,
    remove,
  } = library

  const isEffect = tab === 'effects'

  const singular = isEffect
    ? 'effect'
    : 'animation'

  const plural = isEffect
    ? 'Effects'
    : 'Animations'

  const presets: CatalogPreset[] =
    isEffect ? effects : animations

  const kind =
    isEffect ? 'effect' : 'animation'

  // ==================================================
  // State
  // ==================================================

  const [category, setCategory] =
    useState('All')

  const [selectedKey, setSelectedKey] =
    useState<string | null>(null)

  const [paramValues, setParamValues] =
    useState<Record<string, ParamRecord>>({})

  const [selectedSaved, setSelectedSaved] =
    useState<LibraryItem | null>(null)

  const [customClone, setCustomClone] =
    useState<LibraryItem | null>(null)

  const [activeDrawer, setActiveDrawer] =
    useState<PresetDrawer>(null)

  const [savedSearch, setSavedSearch] =
    useState('')

  // ==================================================
  // Categories
  // ==================================================

  const categories = useMemo(
    () => [
      ...new Set(
        presets.map(entry => entry.group),
      ),
    ],
    [presets],
  )

  const activeCategory =
    categories.includes(category)
      ? category
      : 'All'

  const filterOptions: SearchFilterOption<string>[] =
    useMemo(
      () => [
        {
          value: 'All',
          label: 'All',
          icon: <Layers3 size={14}/>,
        },

        ...categories.map(group => ({
          value: group,
          label: group,

          icon: isEffect
            ? <SlidersHorizontal size={14}/>
            : <Clapperboard size={14}/>,
        })),
      ],
      [categories, isEffect],
    )

  // ==================================================
  // Catalog filtering
  // ==================================================

  const query = search.trim().toLowerCase()

  const filtered = presets.filter(entry =>
    (
      activeCategory === 'All' ||
      entry.group === activeCategory
    ) &&
    `${entry.name} ${entry.group} ${entry.engine}`
      .toLowerCase()
      .includes(query),
  )

  // ==================================================
  // Selected preset
  // ==================================================

  const presetKey = (preset: CatalogPreset) =>
    `${preset.kind}:${preset.group}:${preset.name}`

  const chosen =
    presets.find(
      entry => presetKey(entry) === selectedKey,
    ) ??
    filtered.find(entry =>
      isEffect
        ? /blur/i.test(entry.name)
        : /fade.?in/i.test(entry.name),
    ) ??
    filtered[0]

  const chosenKey = chosen
    ? presetKey(chosen)
    : ''

  const currentParams: ParamRecord = chosen
    ? Object.fromEntries(
        chosen.parameters.map(parameter => [
          parameter,

          paramValues[chosenKey]?.[parameter] ??
            defaultValue(parameter),
        ]),
      )
    : {}

  // ==================================================
  // Saved presets
  // ==================================================

  const savedPresets = all.filter(item =>
    item.kind === kind &&
    item.payload.preset_type !== 'transition' &&
    item.parent_id === null,
  )

  const savedQuery =
    savedSearch.trim().toLowerCase()

  const saved = savedPresets.filter(item =>
    item.name.toLowerCase().includes(savedQuery),
  )

  // ==================================================
  // Parameter handlers
  // ==================================================

  const setParameter = (
    parameter: string,
    value: ParamValue,
  ) => {
    if (!chosenKey) return

    setParamValues(state => ({
      ...state,

      [chosenKey]: {
        ...(state[chosenKey] ?? {}),
        [parameter]: value,
      },
    }))
  }

  const resetParameters = () => {
    setParamValues(state => {
      const next = { ...state }

      delete next[chosenKey]

      return next
    })
  }

  // ==================================================
  // Drawer handlers
  // ==================================================

  const closeDrawer = () => {
    setActiveDrawer(null)
  }

  const openSettings = (
    preset: CatalogPreset,
  ) => {
    setSelectedKey(presetKey(preset))

    setSelectedSaved(null)
    setCustomClone(null)

    setActiveDrawer('settings')
  }

  const openCustomDrawer = () => {
    setCustomClone(null)
    setSelectedSaved(null)

    setActiveDrawer('custom')
  }

  const openSavedDrawer = () => {
    setSavedSearch(search)

    setActiveDrawer('saved')
  }

  // ==================================================
  // Edit a saved preset as a copy
  // ==================================================

  const editCopy = (item: LibraryItem) => {
    const source = presets.find(
      entry => entry.name === item.name,
    )

    if (source) {
      const key = presetKey(source)

      setCategory('All')
      setSearch('')
      setSelectedKey(key)

      const parameters =
        item.payload.parameters

      if (
        parameters &&
        typeof parameters === 'object' &&
        !Array.isArray(parameters)
      ) {
        const config = Object.fromEntries(
          Object.entries(parameters).filter(
            (entry): entry is [string, ParamValue] =>
              typeof entry[1] === 'number' ||
              typeof entry[1] === 'string' ||
              typeof entry[1] === 'boolean',
          ),
        )

        setParamValues(state => ({
          ...state,
          [key]: config,
        }))
      }

      setSelectedSaved(item)

      setName(`${item.name} copy`)

      setCustomClone(null)

      setActiveDrawer('settings')

      return
    }

    setName(`${item.name} copy`)

    setSelectedSaved(null)
    setCustomClone(item)

    setActiveDrawer('custom')
  }

  // ==================================================
  // Save catalog preset
  // ==================================================

  const saveConfiguredPreset = () => {
    if (!chosen || busy) return

    const presetName = selectedSaved
      ? name.trim()
      : chosen.name

    if (!presetName) return

    void save(
      chosen.kind,
      presetName,
      {
        ...chosen,

        name: presetName,

        parameters: currentParams,
      },
      null,
    )
  }

  // ==================================================
  // Save custom preset
  // ==================================================

  const saveCustomPreset = () => {
    const presetName = name.trim()

    if (
      busy ||
      !presetName ||
      (!selected && !customClone)
    ) {
      return
    }

    void save(
      kind,
      presetName,

      customClone
        ? {
            ...customClone.payload,
            name: presetName,
          }
        : {
            name: presetName,

            stack: isEffect
              ? selected?.props?.effect_stack ?? []
              : selected?.props?.animation_stack ?? [],
          },

      null,
    )
  }

  // ==================================================
  // Toolbar actions
  // ==================================================

  const toolbarActions: ToolbarAction[] = [
    {
      id: 'custom',

      label: `Save custom ${singular}`,

      icon: <Plus size={17}/>,

      active: activeDrawer === 'custom',

      opensDrawer: true,

      onClick: openCustomDrawer,
    },

    {
      id: 'saved',

      label: `Saved ${plural} (${savedPresets.length})`,

      icon: <Boxes size={16}/>,

      active: activeDrawer === 'saved',

      accent: true,

      opensDrawer: true,

      separatorBefore: true,

      onClick: openSavedDrawer,
    },
  ]

  // ==================================================
  // Drawer configuration
  // ==================================================

  const drawerConfig = {
    settings: {
      title: chosen?.name ?? 'Preset settings',

      description: chosen
        ? `${chosen.group} Â· ${chosen.engine}`
        : 'Configure preset parameters',

      icon: isEffect
        ? <SlidersHorizontal size={20}/>
        : <Clapperboard size={20}/>,
    },

    custom: {
      title: `Save Custom ${isEffect ? 'Effect' : 'Animation'}`,

      description:
        'Create a reusable preset from clip settings',

      icon: <Plus size={20}/>,
    },

    saved: {
      title: `Saved ${plural}`,

      description:
        'Manage and apply your saved presets',

      icon: <Boxes size={20}/>,
    },
  }

  const currentDrawer = activeDrawer
    ? drawerConfig[activeDrawer]
    : null

  const drawerActions: ToolbarAction[] = [
    ...toolbarActions.map(action => ({
      ...action,
      opensDrawer: false,
    })),
  ]

  if (activeDrawer === 'settings') {
    drawerActions.unshift({
      id: 'reset',

      label: 'Reset parameters',

      icon: <RotateCcw size={15}/>,

      disabled: !chosen,

      onClick: resetParameters,
    })
  }

  // ==================================================
  // Render
  // ==================================================

  return (
    <section
      className="
        cl-preset-root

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
        .cl-preset-root .cl-preset-card-grid {
          display: grid;
          grid-template-columns:
            repeat(
              auto-fill,
              minmax(min(100%, 110px), 1fr)
            );

          gap: 9px;
        }

        .cl-preset-root .cl-preset-card {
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
              #fff,
              #17202b
            );

          text-align: left;

          transition:
            background .15s,
            border-color .15s;
        }

        .cl-preset-root .cl-preset-card:hover {
          border-color: #8e63d9;

          background:
            light-dark(
              #f4f0fb,
              #1c2634
            );
        }

        .cl-preset-root
        .cl-preset-card[aria-pressed="true"] {
          border-color: #a477fa;

          background:
            light-dark(
              #f1ebfa,
              #262035
            );
        }

        .cl-preset-root
        .cl-preset-card:focus-visible {
          outline: 2px solid #a477fa;
          outline-offset: 2px;
        }

        @container (max-width: 300px) {
          .cl-preset-root .cl-preset-card-grid {
            grid-template-columns:
              repeat(2, minmax(0, 1fr));

            gap: 7px;
          }
        }

        @container (min-width: 460px) {
          .cl-preset-root .cl-preset-card-grid {
            grid-template-columns:
              repeat(4, minmax(0, 1fr));
          }
        }
      `}</style>

      {/* ==========================================
          SHARED LIBRARY TOOLBAR
      ========================================== */}

      <LibraryToolbar<string>
        search={search}
        onSearchChange={setSearch}

        placeholder={
          isEffect
            ? 'Search effects...'
            : 'Search animations...'
        }

        filter={{
          value: activeCategory,

          onChange: setCategory,

          options: filterOptions,

          defaultValue: 'All',
        }}

        count={filtered.length}

        countLabel={
          isEffect
            ? 'effects'
            : 'animations'
        }

        actions={toolbarActions}

        disabled={activeDrawer !== null}
      />

      {/* ==========================================
          CATALOG CONTENT
      ========================================== */}

      <div
        className="
          relative z-0

          min-w-0
          flex-1

          px-2 pt-2 pb-4
        "
      >

        {/* Preset grid */}

        <div
          className="cl-preset-card-grid"
          aria-label={`${tab} catalog`}
        >
          {filtered.map(entry => {
            const key = presetKey(entry)

            const selectedCard =
              key === selectedKey

            return (
              <button
                key={key}

                type="button"

                title={`Configure ${entry.name}`}

                aria-pressed={selectedCard}

                aria-haspopup="dialog"

                onClick={() =>
                  openSettings(entry)
                }

                className="cl-preset-card"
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
                  <PresetPicture
                    name={entry.name}
                    group={entry.group}
                    kind={tab}

                    className="h-full w-full"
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
                    {isEffect
                      ? <SlidersHorizontal size={12}/>
                      : <Clapperboard size={12}/>
                    }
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
                    title={`${entry.group} Â· ${entry.engine}`}

                    className="
                      mt-0.5 truncate

                      text-[10px]

                      text-gray-500
                      dark:text-gray-400
                    "
                  >
                    {entry.group} Â· {entry.engine}
                  </div>
                </div>

              </button>
            )
          })}
        </div>

        {/* Empty catalog */}

        {filtered.length === 0 && (
          <div
            className="
              flex flex-col
              items-center justify-center gap-2

              py-10 px-3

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
              No presets found
            </span>

            <span
              className="
                text-[10px]

                text-gray-400
              "
            >
              Try another category or search term.
            </span>

            {(search || activeCategory !== 'All') && (
              <button
                type="button"

                onClick={() => {
                  setSearch('')
                  setCategory('All')
                }}

                className="
                  mt-1

                  bg-transparent

                  text-[11px]
                  font-medium

                  text-violet-600
                  dark:text-violet-300

                  hover:underline
                "
              >
                Clear filters
              </button>
            )}
          </div>
        )}

        {/* Preview information */}

        {filtered.length > 0 && (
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
              Thumbnail images are illustrative.
              Preview and export rendering depend
              on your engine.
            </span>
          </p>
        )}

      </div>

      {/* ==========================================
          SHARED PRESETS DRAWER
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
              flex min-w-0 items-center
              justify-between gap-2

              text-[10px]

              text-gray-500
              dark:text-gray-400
            "
          >
            <span>
              {presets.length} built-in presets
            </span>

            <span>
              {savedPresets.length} saved presets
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
              PRESET SETTINGS
          ====================================== */}

          {activeDrawer === 'settings' && chosen && (
            <>

              {/* Preset preview */}

              <PresetPicture
                name={chosen.name}

                group={chosen.group}

                kind={tab}

                className="
                  w-full

                  aspect-video

                  rounded-xl
                "
              />

              {/* Preset information */}

              <div
                className="
                  flex min-w-0 flex-col gap-1
                "
              >
                <div
                  className="
                    flex flex-wrap
                    items-center gap-2
                  "
                >
                  <span
                    className="
                      text-sm
                      font-semibold

                      text-gray-900
                      dark:text-white
                    "
                  >
                    {chosen.name}
                  </span>

                  <span
                    className="
                      text-[10px]

                      text-violet-600
                      dark:text-violet-300
                    "
                  >
                    {chosen.group}
                  </span>

                  <span
                    className="
                      text-[10px]

                      text-gray-500
                      dark:text-gray-400
                    "
                  >
                    {chosen.engine}
                  </span>
                </div>

                <p
                  className="
                    text-[11px] leading-5

                    text-gray-500
                    dark:text-gray-400
                  "
                >
                  {isEffect
                    ? 'Adjust the effect parameters and save a reusable preset.'
                    : 'Adjust motion and timing and save an animation preset.'
                  }
                </p>

                {selectedSaved && (
                  <p
                    className="
                      text-[10px]

                      text-violet-600
                      dark:text-violet-300
                    "
                  >
                    Editing a copy of "
                    {selectedSaved.name}".
                    The original remains unchanged.
                  </p>
                )}
              </div>

              {/* Parameters */}

              <div
                className="
                  flex min-w-0 flex-col gap-3

                  border-t border-gray-200/70
                  dark:border-white/[0.07]

                  pt-3
                "
              >

                {/* Custom copy name */}

                {selectedSaved && (
                  <label
                    className="
                      flex min-w-0 flex-col gap-1.5

                      text-[11px]

                      text-gray-600
                      dark:text-gray-300
                    "
                  >
                    Preset name

                    <input
                      aria-label="New preset name"

                      value={name}

                      onChange={event =>
                        setName(event.target.value)
                      }

                      placeholder="New preset name"

                      className={`${inputClass} w-full`}
                    />
                  </label>
                )}

                {chosen.parameters.length > 0
                  ? chosen.parameters.map(parameter => (
                      <Setting
                        key={parameter}

                        name={parameter}

                        value={currentParams[parameter]}

                        onChange={value =>
                          setParameter(parameter, value)
                        }
                      />
                    ))
                  : (
                    <p
                      className="
                        text-[11px]

                        text-gray-500
                        dark:text-gray-400
                      "
                    >
                      This preset has no adjustable
                      parameters.
                    </p>
                  )
                }

              </div>

              {/* Save preset */}

              <button
                type="button"

                disabled={
                  busy ||
                  (
                    Boolean(selectedSaved) &&
                    !name.trim()
                  )
                }

                onClick={saveConfiguredPreset}

                className={`${gradientButton} w-full`}
              >
                <Save size={15}/>

                {busy
                  ? 'Saving...'
                  : 'Save preset to library'
                }
              </button>

            </>
          )}

          {/* ======================================
              CREATE CUSTOM PRESET
          ====================================== */}

          {activeDrawer === 'custom' && (
            <>

              <div
                className="
                  flex min-w-0 flex-col gap-3
                "
              >

                <p
                  className="
                    text-[11px] leading-5

                    text-gray-500
                    dark:text-gray-400
                  "
                >
                  Save the current {singular} stack
                  from your selected clip as a
                  reusable preset.
                </p>

                {customClone && (
                  <p
                    className="
                      text-[11px]

                      text-violet-600
                      dark:text-violet-300
                    "
                  >
                    Creating a copy of "
                    {customClone.name}".
                    The original remains unchanged.
                  </p>
                )}

                <label
                  className="
                    flex min-w-0 flex-col gap-1.5

                    text-[11px]

                    text-gray-600
                    dark:text-gray-300
                  "
                >
                  Preset name

                  <input
                    value={name}

                    onChange={event =>
                      setName(event.target.value)
                    }

                    placeholder={`My custom ${singular}`}

                    className={`${inputClass} w-full`}
                  />
                </label>

                {!selected && !customClone && (
                  <div
                    className="
                      flex items-start gap-2

                      border-y border-gray-200
                      dark:border-white/10

                      py-3

                      text-[11px]

                      text-gray-500
                      dark:text-gray-400
                    "
                  >
                    <Clapperboard
                      size={16}
                      className="shrink-0"
                    />

                    <span>
                      Select a clip in the Timeline
                      to save its settings.
                    </span>
                  </div>
                )}

                <button
                  type="button"

                  disabled={
                    busy ||
                    !name.trim() ||
                    (!selected && !customClone)
                  }

                  onClick={saveCustomPreset}

                  className={`${gradientButton} w-full`}
                >
                  <Save size={15}/>

                  {busy
                    ? 'Saving...'
                    : 'Save custom preset'
                  }
                </button>

              </div>

            </>
          )}

          {/* ======================================
              SAVED PRESETS
          ====================================== */}

          {activeDrawer === 'saved' && (
            <>

              {/* Shared saved search toolbar */}

              <LibraryToolbar
                search={savedSearch}

                onSearchChange={setSavedSearch}

                placeholder={`Search saved ${tab}...`}

                count={saved.length}

                countLabel="saved presets"

                topOffset={-16}

                actions={[
                  {
                    id: 'refresh',

                    label: 'Refresh saved presets',

                    icon: <RotateCcw size={14}/>,

                    disabled: busy,

                    onClick: () => void refresh(),
                  },
                ]}
              />

              {/* Saved presets list */}

              <div
                className="
                  min-w-0

                  divide-y divide-gray-200/80
                  dark:divide-white/[0.07]
                "
              >
                {saved.map(item => {
                  const matching = presets.find(
                    entry => entry.name === item.name,
                  )

                  const group =
                    typeof item.payload.group === 'string'
                      ? item.payload.group
                      : matching?.group ?? ''

                  const engine =
                    typeof item.payload.engine === 'string'
                      ? item.payload.engine
                      : matching?.engine ?? ''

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

                      {/* Thumbnail */}

                      <PresetPicture
                        name={item.name}

                        group={group}

                        kind={tab}

                        className="
                          h-10 w-14
                          shrink-0

                          rounded-md
                        "
                      />

                      {/* Information */}

                      <span className="min-w-0 flex-1">

                        <span
                          title={item.name}

                          className="
                            block truncate

                            text-[11px]
                            font-semibold

                            text-gray-700
                            dark:text-gray-200
                          "
                        >
                          {item.name}
                        </span>

                        <span
                          className="
                            mt-0.5 block truncate

                            text-[10px]

                            text-gray-500
                            dark:text-gray-400
                          "
                        >
                          {
                            [group, engine]
                              .filter(Boolean)
                              .join(' Â· ') ||
                            'Custom preset'
                          }
                        </span>

                      </span>

                      {/* Apply */}

                      <IconButton
                        icon={Play}

                        title={
                          selected
                            ? `Apply ${item.name} to selected clip`
                            : 'Select a clip in Timeline to apply'
                        }

                        disabled={!selected || busy}

                        onClick={() =>
                          apply(item)
                        }
                      />

                      {/* Edit copy */}

                      <IconButton
                        icon={Pencil}

                        title="Edit a copy"

                        disabled={busy}

                        onClick={() =>
                          editCopy(item)
                        }
                      />

                      {/* Delete */}

                      <IconButton
                        icon={Trash2}

                        title={`Delete ${item.name}`}

                        danger

                        disabled={busy}

                        onClick={() =>
                          void remove(item)
                        }
                      />

                    </div>
                  )
                })}
              </div>

              {/* Empty saved list */}

              {saved.length === 0 && (
                <div
                  className="
                    flex flex-col

                    items-center justify-center gap-2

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
                      ? 'No matching saved presets'
                      : `No saved ${tab} yet`
                    }
                  </span>

                  {!savedSearch && (
                    <button
                      type="button"

                      onClick={openCustomDrawer}

                      className="
                        inline-flex items-center gap-1.5

                        bg-transparent

                        text-[11px]
                        font-medium

                        text-violet-600
                        dark:text-violet-300
                      "
                    >
                      <Plus size={14}/>

                      Create custom preset
                    </button>
                  )}
                </div>
              )}

            </>
          )}

        </div>

      </Drawer>

    </section>
  )
}
