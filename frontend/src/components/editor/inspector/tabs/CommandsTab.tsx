import type {
  InspectorTabProps,
} from '../inspectorTypes'

import {
  ClipCommandsSection,
} from '../ClipCommandsSection'

export function CommandsTab({
  clip,
}: InspectorTabProps) {
  return (
    <ClipCommandsSection
      clipId={clip.client_id}
    />
  )
}