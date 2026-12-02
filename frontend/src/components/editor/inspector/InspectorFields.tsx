import { useId, useState, type ReactNode } from 'react'

import {
  ChevronDown,
  RotateCcw,
  Info,
} from 'lucide-react'

import { clamp, round } from './inspectorUtils'

// ==================================================
// Shared styles
// ==================================================

export const inputStyle = `
  h-7 w-full min-w-0

  rounded-md

  border border-gray-300/70
  dark:border-white/10

  bg-gray-500/[0.035]
  dark:bg-white/[0.035]

  px-2

  text-[11px]

  text-gray-800
  dark:text-gray-100

  outline-none

  transition-colors duration-150

  hover:border-gray-400
  dark:hover:border-white/20

  focus:border-violet-500
  focus:ring-1 focus:ring-violet-500/15

  disabled:cursor-not-allowed
  disabled:opacity-40

  [&::-webkit-inner-spin-button]:appearance-none
  [&::-webkit-outer-spin-button]:appearance-none
  [appearance:textfield]
`

export const fieldStyle = `
  flex min-w-0 flex-col gap-1

  text-[11px]

  text-gray-600
  dark:text-gray-400
`

export const panelStyle = `
  min-w-0

  border-0

  bg-transparent

  p-0
`

export const mutedStyle = `
  text-[10px] leading-4

  text-gray-500
  dark:text-gray-400
`

export const secondaryButton = `
  inline-flex h-7 min-w-0

  items-center justify-center gap-1.5

  rounded-md

  border border-gray-300/60
  dark:border-white/[0.08]

  bg-gray-500/[0.035]
  dark:bg-white/[0.035]

  px-2

  text-[11px]

  text-gray-600
  dark:text-gray-300

  transition-colors

  hover:border-violet-400/60

  hover:text-violet-600
  dark:hover:text-violet-300

  hover:bg-violet-500/[0.05]

  disabled:cursor-not-allowed
  disabled:opacity-40
`

export const inspectorIconButton = `
  inline-flex h-6 w-6 shrink-0

  items-center justify-center

  rounded-md

  border-0

  bg-transparent

  text-gray-400
  dark:text-gray-500

  transition-colors

  hover:bg-gray-500/10

  hover:text-violet-600
  dark:hover:text-violet-300

  disabled:cursor-not-allowed
  disabled:opacity-40
`

// ==================================================
// Collapsible group
// ==================================================

export function Group({
  title,
  subtitle,
  children,
  onReset,
  defaultOpen = true,
  disabled = false,
}: {
  title: string
  subtitle?: string
  children: ReactNode
  onReset?: () => void
  defaultOpen?: boolean
  disabled?: boolean
}) {
  const contentId = useId()

  const [open, setOpen] =
    useState(defaultOpen)

  return (
    <section
      className="
        min-w-0

        border-b border-gray-300/40
        dark:border-white/[0.07]

        last:border-b-0
      "
    >

      {/* Section header */}

      <div
        className="
          flex h-8 min-w-0

          items-center gap-1
        "
      >

        <button
          type="button"

          aria-expanded={open}

          aria-controls={contentId}

          onClick={() =>
            setOpen(previous => !previous)
          }

          className="
            flex h-full min-w-0 flex-1

            items-center gap-1.5

            text-left

            text-gray-700
            dark:text-gray-200

            hover:text-violet-600
            dark:hover:text-violet-300
          "
        >

          <ChevronDown
            size={13}

            className={`
              shrink-0

              text-gray-400

              transition-transform duration-150

              ${open ? '' : '-rotate-90'}
            `}
          />

          <span
            className="
              min-w-0 flex-1

              truncate

              text-[11px] font-semibold
            "
          >
            {title}
          </span>

        </button>

        {subtitle && (
          <span
            tabIndex={0}

            title={subtitle}

            aria-label={subtitle}

            className={inspectorIconButton}
          >
            <Info size={12}/>
          </span>
        )}

        {onReset && (
          <button
            type="button"

            disabled={disabled}

            title={`Reset ${title}`}

            aria-label={`Reset ${title}`}

            onClick={onReset}

            className={inspectorIconButton}
          >
            <RotateCcw size={13}/>
          </button>
        )}

      </div>

      {/* Section content */}

      {open && (
        <div
          id={contentId}

          className="
            min-w-0

            space-y-1.5

            pb-2.5 pt-0.5
          "
        >
          {children}
        </div>
      )}

    </section>
  )
}

// ==================================================
// Numeric field
// ==================================================

export function NumericField({
  label,
  value,
  onChange,
  min = -1e7,
  max = 1e7,
  step = 1,
  unit,
  disabled = false,
}: {
  label: string
  value: number
  onChange: (value: number) => void
  min?: number
  max?: number
  step?: number
  unit?: string
  disabled?: boolean
}) {
  const id = useId()

  const safeValue =
    Number.isFinite(value) ? value : 0

  return (
    <label
      htmlFor={id}

      title={label}

      className="
        flex h-7 min-w-0

        items-center gap-1.5
      "
    >

      {/* Inline label */}

      <span
        className="
          min-w-0 flex-1

          truncate

          text-[10px]

          text-gray-600
          dark:text-gray-400
        "
      >
        {label}
      </span>

      {/* Compact numeric input */}

      <span
        className="
          relative

          w-[56%] min-w-[52px] max-w-[100px]

          shrink-0
        "
      >

        <input
          id={id}

          aria-label={label}

          type="number"

          value={safeValue}

          min={min}
          max={max}
          step={step}

          disabled={disabled}

          onChange={event => {
            if (
              event.target.value.trim() === ''
            ) {
              return
            }

            const next =
              Number(event.target.value)

            if (Number.isFinite(next)) {
              onChange(clamp(next, min, max))
            }
          }}

          className={`
            ${inputStyle}

            h-7

            tabular-nums

            ${unit ? 'pr-6' : ''}

            text-right
          `}
        />

        {unit && (
          <span
            className="
              pointer-events-none

              absolute right-1.5 top-1/2

              -translate-y-1/2

              text-[9px]

              text-gray-400
              dark:text-gray-500
            "
          >
            {unit}
          </span>
        )}

      </span>

    </label>
  )
}

// ==================================================
// Range field
// ==================================================

export function RangeField({
  label,
  value,
  onChange,
  min = 0,
  max = 100,
  step = 1,
  unit = '%',
  disabled = false,
}: {
  label: string
  value: number
  onChange: (value: number) => void
  min?: number
  max?: number
  step?: number
  unit?: string
  disabled?: boolean
}) {
  const id = useId()

  const safeValue = clamp(
    Number.isFinite(value) ? value : min,
    min,
    max,
  )

  const progress =
    max > min
      ? ((safeValue - min) / (max - min)) * 100
      : 0

  return (
    <div
      className="
        flex h-7 min-w-0

        items-center gap-2
      "
    >

      <label
        htmlFor={id}

        title={label}

        className="
          w-[58px] shrink-0

          truncate

          text-[10px]

          text-gray-600
          dark:text-gray-400
        "
      >
        {label}
      </label>

      <input
        id={id}

        aria-label={label}

        type="range"

        min={min}
        max={max}
        step={step}

        value={safeValue}

        disabled={disabled}

        onChange={event =>
          onChange(Number(event.target.value))
        }

        style={{
          background: `
            linear-gradient(
              to right,
              #9b72e8 0%,
              #9b72e8 ${progress}%,
              rgba(128,128,128,.18) ${progress}%,
              rgba(128,128,128,.18) 100%
            )
          `,
        }}

        className="
          h-1 w-0 min-w-0 flex-1

          cursor-pointer

          appearance-none

          rounded-full

          outline-none

          disabled:cursor-not-allowed
          disabled:opacity-40

          focus-visible:ring-2
          focus-visible:ring-violet-500/40

          [&::-webkit-slider-thumb]:appearance-none
          [&::-webkit-slider-thumb]:h-3
          [&::-webkit-slider-thumb]:w-3
          [&::-webkit-slider-thumb]:rounded-full
          [&::-webkit-slider-thumb]:bg-violet-500

          [&::-moz-range-thumb]:h-3
          [&::-moz-range-thumb]:w-3
          [&::-moz-range-thumb]:rounded-full
          [&::-moz-range-thumb]:border-0
          [&::-moz-range-thumb]:bg-violet-500
        "
      />

      <span
        className="
          relative w-[56px] shrink-0
        "
      >

        <input
          type="number"

          aria-label={`${label} exact value`}

          min={min}
          max={max}
          step={step}

          value={round(safeValue, 2)}

          disabled={disabled}

          onChange={event => {
            if (event.target.value === '') return

            const next =
              Number(event.target.value)

            if (Number.isFinite(next)) {
              onChange(clamp(next, min, max))
            }
          }}

          className={`
            ${inputStyle}

            h-7

            pl-1

            ${unit ? 'pr-4' : 'pr-1'}

            text-center

            tabular-nums
          `}
        />

        {unit && (
          <span
            className="
              pointer-events-none

              absolute right-1 top-1/2

              -translate-y-1/2

              text-[9px] text-gray-400
            "
          >
            {unit}
          </span>
        )}

      </span>

    </div>
  )
}

// ==================================================
// Toggle field
// ==================================================

export function CheckField({
  label,
  checked,
  onChange,
  disabled = false,
}: {
  label: string
  checked: boolean
  onChange: (checked: boolean) => void
  disabled?: boolean
}) {
  return (
    <label
      className={`
        flex h-7 min-w-0

        items-center justify-between gap-2

        text-[11px]

        text-gray-600
        dark:text-gray-300

        ${disabled ? 'cursor-not-allowed opacity-40' : 'cursor-pointer'}
      `}
    >

      <span className="min-w-0 flex-1 truncate">
        {label}
      </span>

      <span className="relative shrink-0">

        <input
          type="checkbox"

          role="switch"

          checked={checked}

          disabled={disabled}

          onChange={event =>
            onChange(event.target.checked)
          }

          className="
            peer sr-only
          "
        />

        <span
          className="
            block h-4 w-7

            rounded-full

            bg-gray-300
            dark:bg-gray-700

            transition-colors

            peer-checked:bg-violet-600

            peer-focus-visible:ring-2
            peer-focus-visible:ring-violet-400
          "
        />

        <span
          className="
            pointer-events-none

            absolute left-0.5 top-0.5

            h-3 w-3

            rounded-full

            bg-white

            shadow-sm

            transition-transform

            peer-checked:translate-x-3
          "
        />

      </span>

    </label>
  )
}