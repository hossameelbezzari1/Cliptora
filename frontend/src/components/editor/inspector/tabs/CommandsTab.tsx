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
    <>
      <div className="mb-3">

        <h3 className="text-sm font-semibold text-gray-900 dark:text-white">
          Commands / Automation
        </h3>

      </div>

      <ClipCommandsSection
        clipId={clip.client_id}
      />
    </>
  )
}