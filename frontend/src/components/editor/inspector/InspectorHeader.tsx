import {
  AudioLines,
  Boxes,
  Film,
  Image as ImageIcon,
  Type,
  WandSparkles,
} from 'lucide-react'

import type {
  InspectorHeaderProps,
} from './inspectorTypes'

import {
  kindLabel,
} from './inspectorUtils'

export function InspectorHeader({
  clip,
  kind,
  selectedTab,
}: InspectorHeaderProps) {
  const CurrentIcon = selectedTab.icon

  const KindIcon =
    kind === 'blur'
      ? WandSparkles
      : kind === 'shape'
        ? Boxes
        : kind === 'video'
          ? Film
          : kind === 'image'
            ? ImageIcon
            : kind === 'audio'
              ? AudioLines
              : kind === 'text'
                ? Type
                : null

  return (
    <header
      className="
        sticky top-0 z-20

        flex h-11 min-w-0 shrink-0

        items-center gap-2

        border-b border-gray-300/40
        dark:border-white/[0.07]

        bg-white/85
        dark:bg-[#191a20]/85

        px-2.5

        backdrop-blur-xl
        backdrop-saturate-150
      "
    >

      <CurrentIcon
        size={17}

        strokeWidth={1.8}

        className="
          shrink-0

          text-violet-600
          dark:text-violet-400
        "
      />

      <div
        className="
          min-w-0 flex-1

          leading-tight
        "
      >

        <h2
          title={clip?.name || 'Clip Settings'}

          className="
            truncate

            text-[11px] font-semibold

            text-gray-800
            dark:text-gray-100
          "
        >
          {clip?.name || 'Clip Settings'}
        </h2>

        <p
          className="
            mt-0.5 truncate

            text-[9px]

            text-gray-500
            dark:text-gray-400
          "
        >
          {kindLabel(kind)}
          {' · '}
          {selectedTab.label}
        </p>

      </div>

      {clip && KindIcon && (
        <KindIcon
          size={15}

          strokeWidth={1.7}

          className="
            shrink-0

            text-gray-400
            dark:text-gray-500
          "
        />
      )}

    </header>
  )
}