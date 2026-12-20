import {
  createElement,
  isValidElement,
  type ElementType,
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type ReactNode,
} from 'react'

import {
  ChevronLeft,
  ChevronRight,
} from 'lucide-react'

export type TabItem<T extends string = string> = {
  value: T
  label: ReactNode
  icon?: ReactNode | ElementType
  disabled?: boolean
  hidden?: boolean
  title?: string
  badge?: ReactNode
  className?: string
}

export type TabsProps<T extends string = string> = {
  items: readonly TabItem<T>[]
  value: T
  onChange: (value: T) => void

  variant?: 'underline' | 'pill' | 'ghost'
  align?: 'left' | 'center' | 'right' | 'start' | 'end'
  size?: 'sm' | 'md' | 'lg'
  divider?: boolean

  label?: string
  tone?: string
  navigation?: boolean | 'scroll' | 'none'
  disabled?: boolean
  className?: string
  listClassName?: string
  itemClassName?: string
  activeClassName?: string
  inactiveClassName?: string
}

const SIZE_CLASSES = {
  sm: 'h-8 px-2.5 text-xs gap-1.5',
  md: 'h-10 px-3.5 text-[13px] gap-2',
  lg: 'h-12 px-4 text-sm gap-2',
}

const ALIGN_CLASSES = {
  left: 'justify-start',
  start: 'justify-start',
  center: 'justify-center',
  right: 'justify-end',
  end: 'justify-end',
}

const VARIANT_CLASSES = {
  underline: {
    base: 'rounded-none',
    active: 'text-slate-900 dark:text-white',
    inactive: `
      text-slate-500 hover:text-slate-900
      dark:text-slate-400 dark:hover:text-white
    `,
  },

  pill: {
    base: 'rounded-lg',
    active: `
      bg-slate-100 text-slate-900
      dark:bg-slate-800 dark:text-white
    `,
    inactive: `
      text-slate-500 hover:text-slate-900
      dark:text-slate-400 dark:hover:text-white
    `,
  },

  ghost: {
    base: 'rounded-md',
    active: 'text-slate-900 dark:text-white',
    inactive: `
      text-slate-500 hover:text-slate-900
      dark:text-slate-400 dark:hover:text-white
    `,
  },
}

function renderTabIcon(icon: TabItem['icon']): ReactNode {
  if (icon == null || typeof icon === 'boolean') return null
  if (isValidElement(icon)) return icon
  if (typeof icon === 'string' || typeof icon === 'number') return icon
  if (typeof icon === 'function' || (typeof icon === 'object' && '$$typeof' in icon)) {
    return createElement(icon as ElementType, { size: 16, 'aria-hidden': true })
  }
  return null
}

export function Tabs<T extends string = string>({
  items,
  value,
  onChange,

  variant = 'underline',
  align = 'left',
  size = 'md',
  divider = variant === 'underline',

  label,
  tone,
  navigation = true,
  disabled = false,

  className = '',
  listClassName = '',
  itemClassName = '',
  activeClassName = '',
  inactiveClassName = '',
}: TabsProps<T>) {
  const navigationEnabled = navigation !== false && navigation !== 'none'
  const scrollRef = useRef<HTMLDivElement>(null)
  const listRef = useRef<HTMLDivElement>(null)

  const tabRefs = useRef(
    new Map<T, HTMLButtonElement>(),
  )

  const [overflow, setOverflow] = useState({
    hasOverflow: false,
    canScrollLeft: false,
    canScrollRight: false,
  })

  const [indicator, setIndicator] = useState({
    left: 0,
    width: 0,
    visible: false,
  })

  const visibleItems = items.filter(
    item => !item.hidden,
  )

  const itemsKey = JSON.stringify(
    visibleItems.map(item => item.value),
  )

  const updateOverflow = useCallback(() => {
    const element = scrollRef.current

    if (!element) return

    const {
      scrollLeft,
      scrollWidth,
      clientWidth,
    } = element

    const maxScroll = Math.max(
      0,
      scrollWidth - clientWidth,
    )

    const hasOverflow = maxScroll > 2

    const next = {
      hasOverflow,

      canScrollLeft:
        hasOverflow && scrollLeft > 2,

      canScrollRight:
        hasOverflow &&
        scrollLeft < maxScroll - 2,
    }

    setOverflow(previous => {
      if (
        previous.hasOverflow === next.hasOverflow &&
        previous.canScrollLeft === next.canScrollLeft &&
        previous.canScrollRight === next.canScrollRight
      ) {
        return previous
      }

      return next
    })
  }, [])

  const updateIndicator = useCallback(() => {
    const list = listRef.current
    const activeTab = tabRefs.current.get(value)

    if (!list || !activeTab) {
      setIndicator(previous => ({
        ...previous,
        visible: false,
      }))

      return
    }

    const listRect =
      list.getBoundingClientRect()

    const tabRect =
      activeTab.getBoundingClientRect()

    const left = tabRect.left - listRect.left
    const width = tabRect.width

    setIndicator(previous => {
      if (
        previous.left === left &&
        previous.width === width &&
        previous.visible
      ) {
        return previous
      }

      return {
        left,
        width,
        visible: true,
      }
    })
  }, [value])

  const ensureActiveVisible = useCallback(
    (behavior: ScrollBehavior = 'smooth') => {
      const container = scrollRef.current
      const activeTab = tabRefs.current.get(value)

      if (!container || !activeTab) return

      const maxScroll =
        container.scrollWidth -
        container.clientWidth

      if (maxScroll <= 2) return

      const containerRect =
        container.getBoundingClientRect()

      const tabRect =
        activeTab.getBoundingClientRect()

      const leftPadding =
        navigationEnabled && container.scrollLeft > 2
          ? 30
          : 0

      const rightPadding =
        navigationEnabled &&
        container.scrollLeft < maxScroll - 2
          ? 30
          : 0

      const visibleLeft =
        containerRect.left + leftPadding

      const visibleRight =
        containerRect.right - rightPadding

      let target = container.scrollLeft

      if (tabRect.left < visibleLeft) {
        target += tabRect.left - visibleLeft
      } else if (tabRect.right > visibleRight) {
        target += tabRect.right - visibleRight
      } else {
        return
      }

      container.scrollTo({
        left: Math.min(
          maxScroll,
          Math.max(0, target),
        ),
        behavior,
      })
    },
    [value, navigationEnabled],
  )

  // Recalculate when tabs or their container resize.
  useLayoutEffect(() => {
    const container = scrollRef.current
    const list = listRef.current

    if (!container || !list) return

    const refresh = () => {
      updateOverflow()
      updateIndicator()
    }

    refresh()

    const observer = new ResizeObserver(refresh)

    observer.observe(container)
    observer.observe(list)

    tabRefs.current.forEach(element => {
      observer.observe(element)
    })

    container.addEventListener(
      'scroll',
      updateOverflow,
      { passive: true },
    )

    window.addEventListener('resize', refresh)

    return () => {
      observer.disconnect()

      container.removeEventListener(
        'scroll',
        updateOverflow,
      )

      window.removeEventListener(
        'resize',
        refresh,
      )
    }
  }, [
    itemsKey,
    align,
    updateOverflow,
    updateIndicator,
  ])

  // Keep selected tab visible without scrolling the page.
  useEffect(() => {
    const frame = requestAnimationFrame(() => {
      ensureActiveVisible()
    })

    return () => cancelAnimationFrame(frame)
  }, [ensureActiveVisible, itemsKey])

  const scrollTabs = (
    direction: 'left' | 'right',
  ) => {
    const container = scrollRef.current

    if (!container) return

    const distance = Math.max(
      120,
      container.clientWidth * 0.65,
    )

    container.scrollBy({
      left:
        direction === 'left'
          ? -distance
          : distance,

      behavior: 'smooth',
    })
  }

  const handleKeyboard = (
    event: React.KeyboardEvent<HTMLButtonElement>,
    currentValue: T,
  ) => {
    if (disabled) return

    const enabledItems = visibleItems.filter(
      item => !item.disabled,
    )

    const index = enabledItems.findIndex(
      item => item.value === currentValue,
    )

    if (index < 0 || !enabledItems.length) return

    let nextIndex = index

    switch (event.key) {
      case 'ArrowLeft':
        nextIndex =
          (index - 1 + enabledItems.length) %
          enabledItems.length
        break

      case 'ArrowRight':
        nextIndex =
          (index + 1) % enabledItems.length
        break

      case 'Home':
        nextIndex = 0
        break

      case 'End':
        nextIndex = enabledItems.length - 1
        break

      default:
        return
    }

    event.preventDefault()

    const next = enabledItems[nextIndex]

    if (!next) return

    onChange(next.value)

    tabRefs.current.get(next.value)?.focus({
      preventScroll: true,
    })
  }

  const showLeft =
    navigationEnabled && overflow.canScrollLeft

  const showRight =
    navigationEnabled && overflow.canScrollRight

  return (
    <div
      className={`
        relative flex w-full min-w-0 shrink-0 flex-col
        ${variant === 'underline' ? 'border-slate-200 dark:border-slate-700' : ''}

        ${className}
      `}
      style={variant === 'underline' ? { borderBottomWidth: 0 } : undefined}
    >
      {/* The divider and active indicator share the same bottom edge. */}
      {divider && (
        <span
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 bottom-0 h-px border-b [border-color:inherit]"
        />
      )}

      {/* SCROLLABLE VIEWPORT */}

      <div
        ref={scrollRef}
        className="
          relative flex w-full min-w-0 flex-1
          overflow-x-auto overflow-y-hidden
          overscroll-x-contain
          [scrollbar-width:none]
          [&::-webkit-scrollbar]:hidden
        "
      >
        {/* SHARED TAB LIST */}

        <div
          ref={listRef}
          role="tablist"
          aria-label={label}
          aria-orientation="horizontal"
          className={`
            relative flex
            w-max min-w-full shrink-0 self-stretch
            items-center
            gap-0

            ${ALIGN_CLASSES[align]}
            ${listClassName}
          `}
        >
          {visibleItems.map(item => {
            const active = item.value === value

            return (
              <button
                key={item.value}

                ref={element => {
                  if (element) {
                    tabRefs.current.set(
                      item.value,
                      element,
                    )
                  } else {
                    tabRefs.current.delete(
                      item.value,
                    )
                  }
                }}

                type="button"
                role="tab"

                aria-selected={active}

                tabIndex={active ? 0 : -1}

                title={
                  item.title ??
                  (
                    typeof item.label === 'string'
                      ? item.label
                      : undefined
                  )
                }

                disabled={
                  disabled || item.disabled
                }

                onClick={() => {
                  if (
                    !disabled &&
                    !item.disabled &&
                    item.value !== value
                  ) {
                    onChange(item.value)
                  }
                }}

                onKeyDown={event =>
                  handleKeyboard(
                    event,
                    item.value,
                  )
                }

                className={`
                  relative inline-flex
                  shrink-0
                  items-center justify-center
                  whitespace-nowrap

                  border-0 bg-transparent
                  font-medium
                  outline-none

                  transition-colors duration-150

                  disabled:cursor-not-allowed
                  disabled:opacity-40

                  focus-visible:ring-2
                  focus-visible:ring-inset
                  focus-visible:ring-violet-500/40

                  ${SIZE_CLASSES[size]}

                  ${VARIANT_CLASSES[variant].base}

                  ${active
                    ? `
                      ${VARIANT_CLASSES[variant].active}
                      ${activeClassName}
                    `
                    : `
                      ${VARIANT_CLASSES[variant].inactive}
                      ${inactiveClassName}
                    `
                  }

                  ${itemClassName}
                  ${item.className ?? ''}
                `}
              >
                {item.icon && (
                  <span
                    className="
                      inline-flex shrink-0
                      items-center justify-center
                      [&>svg]:size-4
                    "
                  >
                    {renderTabIcon(item.icon)}
                  </span>
                )}

                <span>
                  {item.label}
                </span>

                {item.badge != null && (
                  <span
                    className="
                      inline-flex shrink-0
                      items-center justify-center
                      text-[10px]
                      text-slate-400
                    "
                  >
                    {item.badge}
                  </span>
                )}
              </button>
            )
          })}

          {/* ANIMATED ACTIVE UNDERLINE */}

          {variant === 'underline' && (
            <span
              aria-hidden="true"

              className={`
                pointer-events-none
                absolute bottom-0 left-0 z-[1]
                h-[2px]

                ${tone === 'violet' ? 'bg-violet-600 dark:bg-violet-400' : 'bg-slate-900 dark:bg-slate-100'}

                transition-[transform,width,opacity]
                duration-200 ease-out
                motion-reduce:transition-none
              `}

              style={{
                width: indicator.width,

                transform:
                  `translateX(${indicator.left}px)`,

                opacity:
                  indicator.visible ? 1 : 0,
              }}
            />
          )}
        </div>
      </div>

      {/* LEFT NAVIGATION */}

      {showLeft && (
        <div
          className="
            pointer-events-none
            absolute inset-y-0 left-0 z-10
            flex w-9 items-center
            justify-start

            bg-gradient-to-r
            from-white via-white/95 to-transparent

            dark:from-[#20242c]
            dark:via-[#20242c]/95
          "
        >
          <button
            type="button"

            aria-label="Scroll tabs left"
            title="Scroll left"

            disabled={disabled}

            onClick={() => scrollTabs('left')}

            className="
              pointer-events-auto
              flex h-full w-7
              shrink-0 items-center justify-center

              border-0 bg-transparent
              text-slate-500

              transition-colors
              hover:text-slate-900

              dark:text-slate-400
              dark:hover:text-white

              disabled:opacity-40
            "
          >
            <ChevronLeft size={17} />
          </button>
        </div>
      )}

      {/* RIGHT NAVIGATION */}

      {showRight && (
        <div
          className="
            pointer-events-none
            absolute inset-y-0 right-0 z-10
            flex w-9 items-center
            justify-end

            bg-gradient-to-l
            from-white via-white/95 to-transparent

            dark:from-[#20242c]
            dark:via-[#20242c]/95
          "
        >
          <button
            type="button"

            aria-label="Scroll tabs right"
            title="Scroll right"

            disabled={disabled}

            onClick={() => scrollTabs('right')}

            className="
              pointer-events-auto
              flex h-full w-7
              shrink-0 items-center justify-center

              border-0 bg-transparent
              text-slate-500

              transition-colors
              hover:text-slate-900

              dark:text-slate-400
              dark:hover:text-white

              disabled:opacity-40
            "
          >
            <ChevronRight size={17} />
          </button>
        </div>
      )}
    </div>
  )
}

export default Tabs
