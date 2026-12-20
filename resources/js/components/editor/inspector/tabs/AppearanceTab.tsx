import type {
  InspectorTabProps,
} from '../inspectorTypes'

import {
  useInspectorFields,
} from '../useInspectorFields'

import {
  Group,
  NumericField,
  RangeField,
  inputStyle,
  fieldStyle,
  mutedStyle,
} from '../InspectorFields'

import {
  number,
  clamp,
} from '../inspectorUtils'

export function AppearanceTab(
  tabProps: InspectorTabProps,
) {
  const { kind, clip } = tabProps

  const {
    patchClip,
    extra,
    setBlurStrength,
    shapeKind,
    locked,
    openAll,
  } = useInspectorFields(tabProps)

  const blurStrength = clamp(
    number(
      extra.blur_strength ?? extra.blurStrength,
      16,
    ),
    0,
    100,
  )

  return (
    <>
      {kind === 'text' && (
        <Group title="Text content">

          <label className={fieldStyle}>
            Content

            <textarea
              className={`${inputStyle} min-h-28 resize-y`}
              value={clip.text ?? ''}
              disabled={locked}
              onChange={event =>
                patchClip(clip.client_id, {
                  text: event.target.value,
                })
              }
            />
          </label>

        </Group>
      )}

      {(kind === 'text' || kind === 'shape') && (
        <Group
          title="Appearance"
          subtitle={shapeKind || undefined}
        >

          <label className={fieldStyle}>
            Fill / text color

            <div className="flex min-w-0 items-center gap-2">

              <input
                type="color"
                className="h-10 w-11 shrink-0 cursor-pointer rounded-lg border border-[#d1d5db] dark:border-[#40424d] bg-[#f8fafc] dark:bg-[#17191e] p-1"
                aria-label="Element color"
                value={
                  /^#[0-9a-f]{6}$/i.test(clip.color ?? '')
                    ? clip.color
                    : '#a580db'
                }
                disabled={locked}
                onChange={event =>
                  patchClip(clip.client_id, {
                    color: event.target.value,
                  })
                }
              />

              <span className="min-w-0 truncate font-mono text-[11px] text-[#4b5563] dark:text-[#c0bfcb]">
                {clip.color ?? '#a580db'}
              </span>

            </div>
          </label>

        </Group>
      )}

      {kind === 'blur' && (
        <Group
          title="Blur intensity"
          subtitle={`Effect: ${shapeKind || 'Blur Box'}`}
        >

          <RangeField
            label="Blur strength"
            min={0}
            max={100}
            value={blurStrength}
            disabled={locked}
            onChange={setBlurStrength}
          />

          <NumericField
            label="Exact strength"
            min={0}
            max={100}
            step={1}
            unit="%"
            value={blurStrength}
            disabled={locked}
            onChange={setBlurStrength}
          />

          <p className={mutedStyle}>
            0% disables the blur. Blur uses the
            lower visible timeline layers as the
            background in Preview.
          </p>

        </Group>
      )}

      {openAll}
    </>
  )
}