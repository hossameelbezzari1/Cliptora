import {
  AdaptiveInspectorPanel,
} from './AdaptiveInspectorPanel'

import {
  AllSettingsTab,
} from './tabs/AllSettingsTab'

export function InspectorPanel() {
  return (
    <AdaptiveInspectorPanel
      original={<AllSettingsTab/>}
    />
  )
}