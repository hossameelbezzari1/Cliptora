import { useEditor } from '../../../../stores/editorStore'

import type {
  InspectorTabProps,
} from '../inspectorTypes'

import {
  useInspectorFields,
} from '../useInspectorFields'

import {
  Group,
  CheckField,
  mutedStyle,
  secondaryButton,
} from '../InspectorFields'

import {
  kindLabel,
  number,
} from '../inspectorUtils'

export function MediaTab(
  tabProps: InspectorTabProps,
) {
  const { kind, clip } = tabProps

  const {
    patchProps,
    setPlayhead,
    setPreviewTool,
    props,
    locked,
    setProp,
    numericProp,
    openAll,
  } = useInspectorFields(tabProps)

  return (
    <>
      <Group
        title={`${kindLabel(kind)} source`}
        subtitle="Non-destructive editing: original media is unchanged."
      >

        <p className={`${mutedStyle} break-all`}>
          Media ID: {clip.media_id ?? 'None'}
        </p>

        <button
          type="button"
          className={`${secondaryButton} w-full`}
          disabled={locked || !clip.media_id}
          onClick={() => {
            useEditor
              .getState()
              .selectClip(clip.client_id)

            setPreviewTool('crop')

            setPlayhead(
              clip.start +
              Math.min(0.03, clip.duration / 4),
            )
          }}
        >
          Crop in Preview
        </button>

      </Group>

      <Group
        title="Crop"
        subtitle="Percent of the image or video dimension removed from each edge."
      >

        <div className="cl-inspector-pair grid min-w-0 grid-cols-1 gap-2">

          {numericProp('Left', 'crop_left', 0, {
            min: 0,
            max: Math.max(0, 95 - number(props.crop_right)),
            step: 0.5,
            unit: '%',
          })}

          {numericProp('Right', 'crop_right', 0, {
            min: 0,
            max: Math.max(0, 95 - number(props.crop_left)),
            step: 0.5,
            unit: '%',
          })}

          {numericProp('Top', 'crop_top', 0, {
            min: 0,
            max: Math.max(0, 95 - number(props.crop_bottom)),
            step: 0.5,
            unit: '%',
          })}

          {numericProp('Bottom', 'crop_bottom', 0, {
            min: 0,
            max: Math.max(0, 95 - number(props.crop_top)),
            step: 0.5,
            unit: '%',
          })}

        </div>

        <button
          type="button"
          className={secondaryButton}
          disabled={locked}
          onClick={() =>
            patchProps(clip.client_id, {
              crop_left: 0,
              crop_right: 0,
              crop_top: 0,
              crop_bottom: 0,
            })
          }
        >
          Reset crop
        </button>

      </Group>

      {kind === 'video' && (
        <Group title="Playback">

          <CheckField
            label="Reverse playback"
            checked={Boolean(props.reversed)}
            disabled={locked}
            onChange={checked =>
              setProp('reversed', checked)
            }
          />

        </Group>
      )}

      {openAll}
    </>
  )
}