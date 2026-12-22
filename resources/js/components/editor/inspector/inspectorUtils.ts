import {
  AudioLines,
  Clapperboard,
  Film,
  Image as ImageIcon,
  Move,
  Palette,
  Repeat2,
  Settings2,
  SlidersHorizontal,
  Sparkles,
  TerminalSquare,
  Type,
  WandSparkles,
} from 'lucide-react'

import type { Clip } from '../../../types/index'
import type { Kind, Tab } from './inspectorTypes'

export const clamp = (
  value: number,
  min: number,
  max: number,
) => Math.min(max, Math.max(min, value))

export const number = (
  value: unknown,
  fallback = 0,
) =>
  typeof value === 'number' &&
  Number.isFinite(value)
    ? value
    : fallback

export const round = (
  value: number,
  digits = 2,
) =>
  Math.round(value * 10 ** digits) /
  10 ** digits

export function getKind(
  clip: Clip | null,
): Kind {
  if (!clip) return 'none'

  if (
    clip.type === 'image' ||
    clip.type === 'video' ||
    clip.type === 'audio'
  ) {
    return clip.type
  }

  const name = String(
    clip.props?.shape_kind ?? '',
  ).toLowerCase()

  if (!name) return 'text'

  return /blur|mosaic|pixel/.test(name)
    ? 'blur'
    : 'shape'
}

export function kindLabel(kind: Kind) {
  const labels: Record<Kind, string> = {
    none: 'No selection',
    image: 'Image',
    video: 'Video',
    audio: 'Audio',
    text: 'Text',
    shape: 'Shape',
    blur: 'Blur',
  }

  return labels[kind]
}

export function getTabs(kind: Kind): Tab[] {
  if (kind === 'none') {
    return [
      {
        id: 'all',
        label: 'Settings',
        icon: Settings2,
      },
    ]
  }

  const result: Tab[] = [
    {
      id: 'general',
      label: 'General',
      icon: SlidersHorizontal,
    },
    {
      id: 'transform',
      label: 'Transform',
      icon: Move,
    },
  ]

  if (kind === 'image' || kind === 'video') {
    result.push({
      id: 'media',

      label:
        kind === 'image'
          ? 'Image'
          : 'Video',

      icon:
        kind === 'image'
          ? ImageIcon
          : Film,
    })
  }

  if (kind === 'video' || kind === 'audio') {
    result.push({
      id: 'audio',
      label: 'Audio',
      icon: AudioLines,
    })
  }

  if (
    kind === 'text' ||
    kind === 'shape' ||
    kind === 'blur'
  ) {
    result.push({
      id: 'appearance',

      label:
        kind === 'blur'
          ? 'Blur'
          : kind === 'shape'
            ? 'Shape'
            : 'Text',

      icon:
        kind === 'blur'
          ? WandSparkles
          : kind === 'shape'
            ? Palette
            : Type,
    })
  }

  result.push(
    {
      id: 'effects',
      label: 'Effects',
      icon: Sparkles,
    },
    {
      id: 'animations',
      label: 'Animation',
      icon: Clapperboard,
    },
    {
      id: 'repeat',
      label: 'Repeat',
      icon: Repeat2,
    },
    {
      id: 'commands',
      label: 'Commands',
      icon: TerminalSquare,
    },
    {
      id: 'all',
      label: 'All settings',
      icon: Settings2,
    },
  )

  return result
}