
import { useEffect, useId, useRef } from 'react'
import type { ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { X } from 'lucide-react'

export type DrawerSide = 'left' | 'right' | 'bottom'
export type DrawerSize = 'sm' | 'md' | 'lg' | 'xl' | 'full'

export interface DrawerProps {
  open: boolean
  onClose: () => void
  title?: ReactNode
  description?: ReactNode
  icon?: ReactNode
  children: ReactNode
  footer?: ReactNode
  actions?: ReactNode
  side?: DrawerSide
  size?: DrawerSize
  className?: string
  closeOnEscape?: boolean
  closeOnBackdrop?: boolean
  showCloseButton?: boolean
  zIndex?: number
}

const widths: Record<DrawerSize, string> = {
  sm: 'w-[320px]',
  md: 'w-[420px]',
  lg: 'w-[560px]',
  xl: 'w-[760px]',
  full: 'w-full',
}

const heights: Record<DrawerSize, string> = {
  sm: 'h-[30dvh]',
  md: 'h-[45dvh]',
  lg: 'h-[65dvh]',
  xl: 'h-[85dvh]',
  full: 'h-[100dvh]',
}

const focusableSelector = [
  'button:not([disabled])',
  'a[href]',
  'input:not([disabled])',
  'select:not([disabled])',
  'textarea:not([disabled])',
  '[tabindex]:not([tabindex="-1"])',
].join(',')

export function Drawer({
  open,
  onClose,
  title,
  description,
  icon,
  children,
  footer,
  actions,
  side = 'right',
  size = 'md',
  className = '',
  closeOnEscape = true,
  closeOnBackdrop = true,
  showCloseButton = true,
  zIndex = 1000,
}: DrawerProps) {
  const titleId = useId()
  const descriptionId = useId()
  const panelRef = useRef<HTMLDivElement>(null)
  const closeRef = useRef(onClose)

  useEffect(() => {
    closeRef.current = onClose
  }, [onClose])

  useEffect(() => {
    if (!open) return

    const previousFocus =
      document.activeElement as HTMLElement | null

    const previousOverflow = document.body.style.overflow

    document.body.style.overflow = 'hidden'
    panelRef.current?.focus()

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && closeOnEscape) {
        event.preventDefault()
        closeRef.current()
        return
      }

      if (event.key !== 'Tab' || !panelRef.current) return

      const elements = Array.from(
        panelRef.current.querySelectorAll<HTMLElement>(
          focusableSelector
        )
      ).filter(element => element.getClientRects().length > 0)

      const first = elements[0]
      const last = elements[elements.length - 1]

      if (!first || !last) {
        event.preventDefault()
        panelRef.current.focus()
        return
      }

      const active = document.activeElement
      const outside = !panelRef.current.contains(active)

      if (event.shiftKey && (
        active === first ||
        active === panelRef.current ||
        outside
      )) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && (
        active === last ||
        active === panelRef.current ||
        outside
      )) {
        event.preventDefault()
        first.focus()
      }
    }

    document.addEventListener('keydown', handleKeyDown)

    return () => {
      document.removeEventListener('keydown', handleKeyDown)
      document.body.style.overflow = previousOverflow

      if (previousFocus?.isConnected) {
        previousFocus.focus()
      }
    }
  }, [open, closeOnEscape])

  if (!open || typeof document === 'undefined') {
    return null
  }

  const placement = {
    right: `right-2 top-2 bottom-2 ${widths[size]}`,
    left: `left-2 top-2 bottom-2 ${widths[size]}`,
    bottom: `bottom-2 left-2 right-2 ${heights[size]}`,
  }[side]

  return createPortal(
    <div
      className="fixed inset-0 isolate"
      style={{ zIndex }}
    >
      <style>{`
        @keyframes cl-drawer-backdrop {
          from { opacity: 0; }
          to { opacity: 1; }
        }

        @keyframes cl-drawer-right {
          from { transform: translateX(105%); opacity: 0; }
          to { transform: translateX(0); opacity: 1; }
        }

        @keyframes cl-drawer-left {
          from { transform: translateX(-105%); opacity: 0; }
          to { transform: translateX(0); opacity: 1; }
        }

        @keyframes cl-drawer-bottom {
          from { transform: translateY(105%); opacity: 0; }
          to { transform: translateY(0); opacity: 1; }
        }

        .cl-drawer-backdrop {
          animation: cl-drawer-backdrop 180ms ease-out;
        }

        .cl-drawer-panel {
          scrollbar-width: thin;
          scrollbar-color: var(--cl-scrollbar-thumb, #64748b)
            transparent;
        }

        .cl-drawer-panel[data-side="right"] {
          animation: cl-drawer-right 240ms cubic-bezier(.2,.8,.2,1);
        }

        .cl-drawer-panel[data-side="left"] {
          animation: cl-drawer-left 240ms cubic-bezier(.2,.8,.2,1);
        }

        .cl-drawer-panel[data-side="bottom"] {
          animation: cl-drawer-bottom 240ms cubic-bezier(.2,.8,.2,1);
        }

        @media (prefers-reduced-motion: reduce) {
          .cl-drawer-panel,
          .cl-drawer-backdrop {
            animation: none !important;
          }
        }
      `}</style>

      {/* Backdrop */}
      <div
        aria-hidden="true"
        className="
          cl-drawer-backdrop
          absolute inset-0
          bg-black/30
          backdrop-blur-[3px]
          dark:bg-black/55
        "
        onClick={() => {
          if (closeOnBackdrop) onClose()
        }}
      />

      {/* Panel */}
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={title ? titleId : undefined}
        aria-label={!title ? 'Drawer' : undefined}
        aria-describedby={description ? descriptionId : undefined}
        tabIndex={-1}
        data-side={side}
        className={`
          cl-drawer-panel
          absolute
          flex flex-col
          min-h-0 min-w-0
          max-w-[calc(100vw-16px)]
          max-h-[calc(100dvh-16px)]
          overflow-hidden
          rounded-2xl
          border border-gray-200/90
          dark:border-white/10
          bg-white/95
          dark:bg-[#151b25]/95
          text-gray-900
          dark:text-white
          shadow-2xl
          backdrop-blur-xl
          outline-none
          ${placement}
          ${className}
        `}
      >
        {/* Header */}
        <header
          className="
            flex shrink-0 items-center gap-3
            border-b border-gray-200/80
            dark:border-white/10
            bg-gray-50/80
            dark:bg-white/[0.025]
            px-4 py-3.5
            backdrop-blur-xl
          "
        >
          {icon && (
            <div
              className="
                flex h-10 w-10 shrink-0
                items-center justify-center
                rounded-xl
                bg-violet-100 text-violet-600
                dark:bg-violet-500/15
                dark:text-violet-300
              "
            >
              {icon}
            </div>
          )}

          <div className="min-w-0 flex-1">
            {title && (
              <h2
                id={titleId}
                className="truncate text-sm font-semibold"
              >
                {title}
              </h2>
            )}

            {description && (
              <div
                id={descriptionId}
                className="
                  mt-0.5 text-[11px]
                  text-gray-500 dark:text-gray-400
                "
              >
                {description}
              </div>
            )}
          </div>

          {actions && (
            <div className="flex shrink-0 items-center gap-1">
              {actions}
            </div>
          )}

          {showCloseButton && (
            <button
              type="button"
              aria-label="Close drawer"
              title="Close"
              onClick={onClose}
              className="
                flex h-8 w-8 shrink-0
                items-center justify-center
                rounded-lg
                text-gray-500 dark:text-gray-400
                hover:bg-gray-200/80
                hover:text-gray-900
                dark:hover:bg-white/10
                dark:hover:text-white
                transition-colors
                focus-visible:outline
                focus-visible:outline-violet-500
              "
            >
              <X size={17}/>
            </button>
          )}
        </header>

        {/* Body */}
        <div
          className="
            min-h-0 min-w-0 flex-1
            overflow-y-auto overflow-x-hidden
            overscroll-contain
            p-4
            [scrollbar-width:thin]
          "
        >
          {children}
        </div>

        {/* Footer */}
        {footer && (
          <footer
            className="
              shrink-0
              border-t border-gray-200
              dark:border-white/10
              bg-gray-50/80
              dark:bg-white/[0.025]
              px-4 py-3
              backdrop-blur-xl
            "
          >
            {footer}
          </footer>
        )}
      </div>
    </div>,
    document.body
  )
}

export default Drawer
