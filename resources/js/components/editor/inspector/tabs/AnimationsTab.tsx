import type {
  InspectorTabProps,
} from '../inspectorTypes'

import {
  PresetStackTab,
} from './PresetStackTab'

export function AnimationsTab(
  props: InspectorTabProps,
) {
  return (
    <PresetStackTab
      {...props}
      isEffect={false}
    />
  )
}