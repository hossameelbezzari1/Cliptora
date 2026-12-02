import {
  FlipHorizontal2,
  FlipVertical2,
} from 'lucide-react'

import type {
  InspectorTabProps,
} from '../inspectorTypes'

import {
  useInspectorFields,
} from '../useInspectorFields'

import {
  Group,
  RangeField,
  mutedStyle,
  secondaryButton,
} from '../InspectorFields'

import {
  number,
  round,
} from '../inspectorUtils'

export function TransformTab(
  tabProps: InspectorTabProps,
) {
  const { kind, clip } = tabProps

  const {
    patchProps,
    props,
    locked,
    setProp,
    numericProp,
    openAll,
  } = useInspectorFields(tabProps)

  const flipButton = (active: boolean) => `
    ${secondaryButton}

    flex-1

    ${
      active
        ? `
          !border-violet-500/40

          !bg-violet-500/10

          !text-violet-600
          dark:!text-violet-300
        `
        : ''
    }
  `

  if (kind === 'audio') {
    return (
      <div className="space-y-2">

        <p className={mutedStyle}>
          Audio has no visual transform.
          Edit its volume under Audio.
        </p>

        {openAll}

      </div>
    )
  }

  return (
    <>

      {/* ==========================================
          POSITION & SIZE
      ========================================== */}

      <Group
        title="Position & Size"

        subtitle="Values are relative to the preview canvas, in percent."

        disabled={locked}

        onReset={() =>
          patchProps(
            clip.client_id,
            {
              x: 0,
              y: 0,
              width: 100,
              height: 100,
            },
          )
        }
      >

        <div
          className="
            cl-inspector-pair

            grid min-w-0 grid-cols-1

            gap-x-3 gap-y-1
          "
        >

          {numericProp(
            'X',
            'x',
            0,
            {
              step: 0.5,
              unit: '%',
            },
          )}

          {numericProp(
            'Y',
            'y',
            0,
            {
              step: 0.5,
              unit: '%',
            },
          )}

          {numericProp(
            'W',
            'width',
            100,
            {
              min: 0.1,
              max: 500,
              step: 0.5,
              unit: '%',
            },
          )}

          {numericProp(
            'H',
            'height',
            100,
            {
              min: 0.1,
              max: 500,
              step: 0.5,
              unit: '%',
            },
          )}

        </div>

      </Group>

      {/* ==========================================
          ROTATION & SCALE
      ========================================== */}

      <Group
        title="Rotation & Scale"

        disabled={locked}

        onReset={() =>
          patchProps(
            clip.client_id,
            {
              rotation: 0,
              scale: 1,
              flip_x: false,
              flip_y: false,
            },
          )
        }
      >

        <div
          className="
            cl-inspector-pair

            grid min-w-0 grid-cols-1

            gap-x-3 gap-y-1
          "
        >

          {numericProp(
            'Rotation',
            'rotation',
            0,
            {
              min: -3600,
              max: 3600,
              step: 1,
              unit: '°',
            },
          )}

          {numericProp(
            'Scale',
            'scale',
            1,
            {
              min: 0.01,
              max: 20,
              step: 0.05,
              unit: '×',
            },
          )}

        </div>

        {/* Flip controls */}

        <div
          className="
            flex h-7 min-w-0

            items-center gap-2
          "
        >

          <span
            className="
              min-w-0 flex-1

              text-[10px]

              text-gray-600
              dark:text-gray-400
            "
          >
            Flip
          </span>

          <div
            className="
              flex w-[56%] max-w-[100px]

              shrink-0 gap-1
            "
          >

            <button
              type="button"

              title="Flip horizontally"

              aria-label="Flip horizontally"

              aria-pressed={Boolean(props.flip_x)}

              disabled={locked}

              onClick={() =>
                setProp(
                  'flip_x',
                  !Boolean(props.flip_x),
                )
              }

              className={flipButton(
                Boolean(props.flip_x),
              )}
            >
              <FlipHorizontal2 size={15}/>
            </button>

            <button
              type="button"

              title="Flip vertically"

              aria-label="Flip vertically"

              aria-pressed={Boolean(props.flip_y)}

              disabled={locked}

              onClick={() =>
                setProp(
                  'flip_y',
                  !Boolean(props.flip_y),
                )
              }

              className={flipButton(
                Boolean(props.flip_y),
              )}
            >
              <FlipVertical2 size={15}/>
            </button>

          </div>

        </div>

      </Group>

      {/* ==========================================
          VISIBILITY
      ========================================== */}

      <Group
        title="Visibility"

        disabled={locked}

        onReset={() =>
          setProp('opacity', 1)
        }
      >

        <RangeField
          label="Opacity"

          value={
            round(
              number(props.opacity, 1) * 100,
            )
          }

          min={0}
          max={100}
          step={1}

          disabled={locked}

          onChange={value =>
            setProp(
              'opacity',
              round(value / 100, 3),
            )
          }
        />

      </Group>

      <div className="pt-2">
        {openAll}
      </div>

    </>
  )
}