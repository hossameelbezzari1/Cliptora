import { useEffect, useRef, type ComponentType, type KeyboardEvent, type ReactNode } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'

export type TabItem<T extends string> = {
  value: T
  label: string
  icon?: ComponentType<{ size?: number; className?: string }>
  disabled?: boolean
  badge?: ReactNode
}

type Props<T extends string> = {
  items: readonly TabItem<T>[]
  value: T
  onChange: (value: T) => void
  label: string
  variant?: 'underline' | 'pill' | 'ghost'
  tone?: 'neutral' | 'violet'
  size?: 'sm' | 'md' | 'lg'
  navigation?: boolean
  className?: string
}

const sizes = {
  sm: 'min-h-8 px-2.5 text-[11px]',
  md: 'min-h-10 px-3 text-xs',
  lg: 'min-h-12 px-4 text-sm',
}

export function Tabs<T extends string>({
  items, value, onChange, label, variant = 'underline', tone = 'neutral',
  size = 'md', navigation = false, className = '',
}: Props<T>) {
  const refs = useRef<Array<HTMLButtonElement | null>>([])
  const activeIndex = items.findIndex(item => item.value === value)
  const enabled = items.map((item, index) => item.disabled ? -1 : index).filter(index => index >= 0)

  useEffect(() => {
    if (navigation && activeIndex >= 0) refs.current[activeIndex]?.scrollIntoView?.({ block: 'nearest', inline: 'nearest' })
  }, [activeIndex, navigation])

  function select(index: number, focus = false) {
    const item = items[index]
    if (!item || item.disabled) return
    onChange(item.value)
    if (focus) refs.current[index]?.focus()
  }

  function move(direction: -1 | 1) {
    if (!enabled.length) return
    const position = enabled.indexOf(activeIndex)
    select(enabled[(position + direction + enabled.length) % enabled.length], true)
  }

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === 'ArrowRight') move(1)
    else if (event.key === 'ArrowLeft') move(-1)
    else if (event.key === 'Home') select(enabled[0], true)
    else if (event.key === 'End') select(enabled[enabled.length - 1], true)
    else return
    event.preventDefault()
  }

  const navigationButton = 'grid size-8 shrink-0 place-items-center rounded-lg text-[#666] hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-violet-500 disabled:opacity-30 dark:text-[#b8bec7] dark:hover:bg-slate-800'

  return (
    <nav aria-label={label} className={`flex min-w-0 items-stretch ${className}`}>
      {navigation && <button type="button" aria-label="Previous tab" disabled={enabled.indexOf(activeIndex) <= 0} onClick={() => select(enabled[enabled.indexOf(activeIndex) - 1], true)} className={navigationButton}><ChevronLeft size={16} /></button>}
      <div role="tablist" aria-label={label} onKeyDown={onKeyDown} className="flex min-w-0 flex-1 items-stretch gap-1 overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
        {items.map((item, index) => {
          const selected = item.value === value
          const Icon = item.icon
          const state = variant === 'underline'
            ? selected
              ? tone === 'violet' ? 'border-violet-600 text-violet-700 dark:text-violet-300' : 'border-[#252525] text-[#252525] dark:border-white dark:text-[#f3f4f6]'
              : 'border-transparent text-[#666] hover:text-[#252525] dark:text-[#b8bec7] dark:hover:text-white'
            : variant === 'pill'
              ? selected ? 'bg-violet-100 text-violet-700 dark:bg-violet-900/60 dark:text-violet-200' : 'text-slate-500 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'
              : selected ? 'text-violet-700 dark:text-violet-300' : 'text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white'
          return (
            <button
              key={item.value}
              ref={element => { refs.current[index] = element }}
              type="button"
              role="tab"
              aria-selected={selected}
              tabIndex={selected ? 0 : -1}
              disabled={item.disabled}
              onClick={() => select(index)}
              className={`inline-flex shrink-0 items-center justify-center gap-1.5 whitespace-nowrap font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-violet-500 disabled:opacity-40 ${sizes[size]} ${variant === 'underline' ? 'border-b-2' : 'rounded-lg'} ${state}`}
            >
              {Icon && <Icon size={size === 'lg' ? 18 : size === 'sm' ? 13 : 15} />}
              {item.label}
              {item.badge}
            </button>
          )
        })}
      </div>
      {navigation && <button type="button" aria-label="Next tab" disabled={enabled.indexOf(activeIndex) >= enabled.length - 1} onClick={() => select(enabled[enabled.indexOf(activeIndex) + 1], true)} className={navigationButton}><ChevronRight size={16} /></button>}
    </nav>
  )
}
