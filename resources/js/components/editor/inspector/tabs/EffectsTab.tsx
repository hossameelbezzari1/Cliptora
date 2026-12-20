import type {
  InspectorTabProps,
} from '../inspectorTypes'

import {
  PresetStackTab,
} from './PresetStackTab'

export function EffectsTab(
  props: InspectorTabProps,
) {
  return (
    <PresetStackTab
      {...props}
      isEffect={true}
    />
  )
}