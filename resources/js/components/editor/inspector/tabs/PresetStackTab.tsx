import { X } from 'lucide-react'

import type {
  InspectorTabProps,
} from '../inspectorTypes'

import {
  useInspectorFields,
} from '../useInspectorFields'

import {
  Group,
  mutedStyle,
} from '../InspectorFields'

export function PresetStackTab({
  isEffect,
  ...tabProps
}: InspectorTabProps & {
  isEffect: boolean
}) {
  const {
    props,
    locked,
    setProp,
    openAll,
  } = useInspectorFields(tabProps)

  const entries = isEffect
    ? props.effect_stack ?? []
    : props.animation_stack ?? []

  return (
    <>
      <Group
        title={
          isEffect
            ? 'Effects stack'
            : 'Animation stack'
        }
        subtitle="Applied to this element in order."
      >

        {entries.length === 0 && (
          <p className={mutedStyle}>
            No {isEffect ? 'effects' : 'animations'} applied.
            Add presets from the Library.
          </p>
        )}

        {entries.map((entry, index) => {
          const label =
            entry &&
            typeof entry === 'object' &&
            'name' in entry
              ? String(
                  (entry as { name: unknown }).name,
                )
              : `${isEffect ? 'Effect' : 'Animation'} ${index + 1}`

          return (
            <div
              key={`${label}-${index}`}
              className="
                flex min-w-0
                items-center justify-between gap-2
                rounded-lg
                border border-[#d1d5db]
                dark:border-[#3b3a46]
                bg-[#f8fafc]
                dark:bg-[#1b1c24]
                px-2.5 py-2
              "
            >

              <span
                className="min-w-0 truncate text-[11px] text-[#4b5563] dark:text-[#e5e0f0]"
                title={label}
              >
                {index + 1}. {label}
              </span>

              <button
                type="button"
                title={`Remove ${label}`}
                aria-label={`Remove ${label}`}
                disabled={locked}
                className="
                  shrink-0 rounded-md p-1
                  text-gray-500
                  hover:bg-rose-500/10
                  hover:text-rose-500
                  disabled:opacity-40
                "
                onClick={() => {
                  if (isEffect) {
                    setProp(
                      'effect_stack',
                      (props.effect_stack ?? []).filter(
                        (_, i) => i !== index,
                      ),
                    )
                  } else {
                    setProp(
                      'animation_stack',
                      (props.animation_stack ?? []).filter(
                        (_, i) => i !== index,
                      ),
                    )
                  }
                }}
              >
                <X size={14}/>
              </button>

            </div>
          )
        })}

      </Group>

      {openAll}
    </>
  )
}