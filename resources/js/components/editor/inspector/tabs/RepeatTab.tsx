import type {
  InspectorTabProps,
} from '../inspectorTypes'

import {
  RepeatSettings,
} from '../RepeatSettings'

export function RepeatTab({
  clip,
  tracks,
}: InspectorTabProps) {
  return (
    <>
      <div className="mb-3">

        <h3 className="text-sm font-semibold text-gray-900 dark:text-white">
          Repeat / Linked Element
        </h3>

      </div>

      <RepeatSettings
        clip={clip}
        tracks={tracks}
      />
    </>
  )
}