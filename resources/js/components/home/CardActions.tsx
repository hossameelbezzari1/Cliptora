import { Copy, MoreHorizontal, Pencil, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

type Props = {
  name: string
  busy: boolean
  onEdit: () => void
  onDuplicate: () => void
  onDelete: () => void
}

export function CardActions({ name, busy, onEdit, onDuplicate, onDelete }: Props) {
  const [open, setOpen] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    if (!open) return
    function outside(event: Event) {
      if (event.target instanceof Node && !root.current?.contains(event.target)) setOpen(false)
    }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('focusin', outside)
    return () => {
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('focusin', outside)
    }
  }, [open])

  return (
    <div ref={root} className="relative shrink-0" onKeyDown={event => {
      if (event.key === 'Escape' && open) {
        setOpen(false)
        trigger.current?.focus()
      }
    }}>
      <button ref={trigger} type="button" aria-label={`Actions for ${name}`} disabled={busy} aria-expanded={open}
        onClick={() => setOpen(value => !value)}
        className="grid size-10 place-items-center rounded-xl text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-white/8">
        <MoreHorizontal size={19} />
      </button>
      {open && (
        <div className="absolute right-0 top-full z-20 w-44 rounded-xl border border-slate-200 bg-white p-1.5 shadow-xl dark:border-white/10 dark:bg-[#1b1924]">
          {[
            { label: 'Edit details', icon: Pencil, action: onEdit },
            { label: 'Duplicate', icon: Copy, action: onDuplicate },
            { label: 'Delete', icon: Trash2, action: onDelete },
          ].map(({ label, icon: Icon, action }) => (
            <button type="button" key={label} disabled={busy}
              onClick={() => { setOpen(false); trigger.current?.focus(); action() }}
              className={`flex min-h-10 w-full items-center gap-2 rounded-lg px-3 text-left text-sm font-semibold hover:bg-slate-100 dark:hover:bg-white/8 ${action === onDelete ? 'text-red-700 dark:text-red-300' : ''}`}>
              <Icon size={15} /> {label}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
