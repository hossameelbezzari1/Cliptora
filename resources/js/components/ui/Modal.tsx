import { X } from 'lucide-react'
import { useId, useLayoutEffect, useRef, type ReactNode } from 'react'

type Props = { title: string; children: ReactNode; onClose: () => void; busy?: boolean }

export function Modal({ title, children, onClose, busy = false }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const titleId = useId()

  useLayoutEffect(() => {
    const element = dialog.current!
    element.showModal()
    element.querySelector<HTMLElement>('[autofocus], form input:not([disabled]):not([type="hidden"])')?.focus()
    const overflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = overflow
      element.close()
    }
  }, [])

  return (
    <dialog ref={dialog} aria-labelledby={titleId} aria-busy={busy}
      onCancel={event => { event.preventDefault(); if (!busy) onClose() }}
      onClick={event => { if (event.target === event.currentTarget && !busy) onClose() }}
      className="m-auto max-h-[90dvh] w-[calc(100%-1.5rem)] max-w-lg overflow-y-auto overscroll-contain rounded-3xl border border-cl-line bg-cl-panel p-0 text-[var(--cl-text)] shadow-2xl backdrop:bg-slate-950/50 backdrop:backdrop-blur-sm dark:border-cl-dark-line dark:bg-cl-dark-panel">
      <div className="p-4 sm:p-6">
        <header className="mb-5 flex items-center justify-between gap-3">
          <h2 id={titleId} className="font-display text-xl font-extrabold">{title}</h2>
          <button type="button" onClick={onClose} disabled={busy} aria-label="Close"
            className="grid size-10 shrink-0 place-items-center rounded-xl bg-cl-panel-2 text-slate-600 hover:text-slate-950 dark:bg-cl-dark-panel-2 dark:text-slate-300 dark:hover:text-white">
            <X size={18} />
          </button>
        </header>
        {children}
      </div>
    </dialog>
  )
}
