import type { ReactNode } from 'react'
import type { LucideIcon } from 'lucide-react'
import type { Clip } from '../../../types/index'
import type { useEditor } from '../../../stores/editorStore'

export type TabKey =
  | 'general'
  | 'transform'
  | 'media'
  | 'audio'
  | 'appearance'
  | 'effects'
  | 'animations'
  | 'repeat'
  | 'commands'
  | 'all'

export type Kind =
  | 'none'
  | 'image'
  | 'video'
  | 'audio'
  | 'text'
  | 'shape'
  | 'blur'

export type Tab = {
  id: TabKey
  label: string
  icon: LucideIcon
}

export type Tracks =
  ReturnType<typeof useEditor.getState>['tracks']

export type InspectorTabProps = {
  kind: Kind
  clip: Clip
  tracks: Tracks
  onAll: () => void
}

export type InspectorHeaderProps = {
  clip: Clip | null
  kind: Kind
  selectedTab: Tab
}

export type AllSettingsProps = {
  original: ReactNode
}