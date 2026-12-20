import { FolderKanban, HelpCircle, Home, Image, Layers3, PlayCircle, Settings, Workflow, X } from 'lucide-react'
import { useLayoutEffect, useRef } from 'react'
import { Link } from 'react-router-dom'
import type { HomeTab } from '../../types/home'
import { Logo } from '../common/Logo'

type Props = {
  active: HomeTab
  open: boolean
  onClose: () => void
  onTab: (tab: HomeTab) => void
  onExecutions: () => void
  onMedia: () => void
  onTemplates: () => void
}

const tabs = [
  { label: 'Dashboard', icon: Home, tab: 'dashboard' },
  { label: 'Projects', icon: FolderKanban, tab: 'projects' },
  { label: 'Workflows', icon: Workflow, tab: 'workflows' },
] as const

const linkStyle = 'flex min-h-11 w-full items-center gap-3 rounded-xl px-3 text-left text-sm font-semibold text-slate-600 transition-colors hover:bg-slate-100 hover:text-slate-950 dark:text-slate-300 dark:hover:bg-white/7 dark:hover:text-white'

export function HomeSidebar({ active, open, onClose, onTab, onExecutions, onMedia, onTemplates }: Props) {
  const drawer = useRef<HTMLDialogElement>(null)
  useLayoutEffect(() => {
    if (!open) return
    const element = drawer.current!
    const desktop = window.matchMedia('(min-width: 64rem)')
    const closeOnDesktop = () => { if (desktop.matches) onClose() }
    element.showModal()
    desktop.addEventListener('change', closeOnDesktop)
    return () => {
      desktop.removeEventListener('change', closeOnDesktop)
      element.close()
    }
  }, [open, onClose])

  const content = (
    <div className="flex h-full flex-col overflow-y-auto overscroll-contain p-4">
      <div className="flex min-h-14 items-center justify-between px-2">
        <Logo onClick={onClose} />
        <button type="button" onClick={onClose} className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 dark:hover:bg-white/8 lg:hidden" aria-label="Close menu">
          <X size={20} />
        </button>
      </div>
      <nav className="mt-6 grid gap-1" aria-label="Workspace">
        {tabs.map(({ label, icon: Icon, tab }) => (
          <button key={tab} type="button" aria-current={active === tab ? 'page' : undefined}
            onClick={() => { onClose(); onTab(tab) }}
            className={`${linkStyle} aria-[current=page]:bg-violet-100 aria-[current=page]:text-violet-700 dark:aria-[current=page]:bg-violet-500/15 dark:aria-[current=page]:text-violet-300`}>
            <Icon size={19} /> {label}
          </button>
        ))}
        {[
          { label: 'Executions', icon: PlayCircle, action: onExecutions },
          { label: 'Media', icon: Image, action: onMedia },
          { label: 'Templates', icon: Layers3, action: onTemplates },
        ].map(({ label, icon: Icon, action }) => (
          <button key={label} type="button" className={linkStyle} onClick={() => { onClose(); action() }}>
            <Icon size={19} /> {label}
          </button>
        ))}
      </nav>
      <div className="mt-auto border-t border-slate-200 pt-3 dark:border-white/10">
        <Link to="/settings" className={linkStyle} onClick={onClose}><Settings size={19} /> Settings</Link>
        <a href="mailto:support@cliptora.local" className={linkStyle}><HelpCircle size={19} /> Help</a>
      </div>
    </div>
  )

  return (
    <>
      <aside className="sticky top-0 hidden h-dvh border-r border-violet-100 bg-white dark:border-white/8 dark:bg-[#111019] lg:block">
        {content}
      </aside>
      {open && (
        <dialog ref={drawer} aria-label="Workspace navigation" onCancel={onClose}
          onClick={event => { if (event.target === event.currentTarget) onClose() }}
          className="m-0 h-dvh max-h-none w-64 border-0 bg-white p-0 text-inherit shadow-2xl backdrop:bg-slate-950/40 backdrop:backdrop-blur-sm dark:bg-[#111019] dark:text-white">
          {content}
        </dialog>
      )}
    </>
  )
}
