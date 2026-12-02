import type {
  InspectorTabProps,
} from '../inspectorTypes'

import {
  useInspectorFields,
} from '../useInspectorFields'

import {
  Group,
  RangeField,
  CheckField,
} from '../InspectorFields'

import {
  number,
  round,
} from '../inspectorUtils'

export function AudioTab(
  tabProps: InspectorTabProps,
) {
  const { kind } = tabProps

  const {
    props,
    locked,
    setProp,
    openAll,
  } = useInspectorFields(tabProps)

  return (
    <>
      <Group
        title="Sound"
        subtitle={
          kind === 'video'
            ? 'Audio from the selected video.'
            : 'Audio clip properties.'
        }
      >

        <RangeField
          label="Volume"
          min={0}
          max={100}
          value={round(number(props.volume, 1) * 100)}
          disabled={locked}
          onChange={value =>
            setProp(
              'volume',
              round(value / 100, 3),
            )
          }
        />

        <CheckField
          label="Mute this clip"
          checked={Boolean(props.audio_muted)}
          disabled={locked}
          onChange={checked =>
            setProp('audio_muted', checked)
          }
        />

      </Group>

      {openAll}
    </>
  )
}