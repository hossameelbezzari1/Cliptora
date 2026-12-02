import { Eye, LockKeyhole } from 'lucide-react'

import type {
  InspectorTabProps,
} from '../inspectorTypes'

import {
  useInspectorFields,
} from '../useInspectorFields'

import {
  Group,
  NumericField,
  inputStyle,
  fieldStyle,
  secondaryButton,
} from '../InspectorFields'

import {
  kindLabel,
  number,
  round,
} from '../inspectorUtils'

export function GeneralTab(
  tabProps: InspectorTabProps,
) {
  const { kind, clip } = tabProps

  const {
    patchClip,
    setPlayhead,
    track,
    locked,
    openAll,
  } = useInspectorFields(tabProps)

  return (
    <>
      <Group
        title="Clip information"
        subtitle={`${kindLabel(kind)} · ${track?.name ?? 'Timeline'}`}
      >

        <label className={fieldStyle}>
          Element name

          <input
            className={inputStyle}
            type="text"
            value={clip.name ?? ''}
            disabled={locked}
            onChange={event =>
              patchClip(
                clip.client_id,
                { name: event.target.value },
              )
            }
          />
        </label>

        <div className="cl-inspector-pair grid min-w-0 grid-cols-1 gap-2">

          <NumericField
            label="Start"
            value={number(clip.start)}
            min={0}
            step={0.01}
            unit="s"
            disabled={locked}
            onChange={value =>
              patchClip(
                clip.client_id,
                { start: round(value) },
              )
            }
          />

          <NumericField
            label="Duration"
            value={number(clip.duration, 5)}
            min={0.1}
            step={0.01}
            unit="s"
            disabled={locked}
            onChange={value =>
              patchClip(
                clip.client_id,
                { duration: round(value) },
              )
            }
          />

        </div>

        <button
          type="button"
          className={`${secondaryButton} w-full`}
          onClick={() => setPlayhead(clip.start)}
        >
          <Eye size={14}/>
          Show at clip start
        </button>

        {locked && (
          <p className="flex items-center gap-2 text-[11px] text-amber-700 dark:text-amber-300">
            <LockKeyhole size={13}/>
            Unlock the clip or layer to edit.
          </p>
        )}

      </Group>

      {openAll}
    </>
  )
}