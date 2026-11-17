import { Copy, MoreHorizontal, Pencil, Play, Trash2, Video } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { fileUrl } from '../../../lib/api'
import type { ProjectSummary } from '../../../types/home'

type Props = { project: ProjectSummary; busy: boolean; onOpen: () => void; onEdit: () => void; onDuplicate: () => void; onDelete: () => void }
export function ProjectCard({ project, busy, onOpen, onEdit, onDuplicate, onDelete }: Props) {
  const [open, setOpen] = useState(false)
  const card = useRef<HTMLElement>(null)
  useEffect(() => { const close = (event: MouseEvent) => { if (!card.current?.contains(event.target as Node)) setOpen(false) }; document.addEventListener('mousedown', close); return () => document.removeEventListener('mousedown', close) }, [])
  return <article ref={card} className="group relative overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-[0_8px_30px_rgba(76,29,149,.05)] transition hover:-translate-y-0.5 hover:border-violet-300 hover:shadow-[0_16px_40px_rgba(109,40,217,.12)] dark:border-white/8 dark:bg-white/[.035] dark:hover:border-violet-500/40">
    <button onClick={onOpen} className="relative block aspect-video w-full overflow-hidden bg-slate-100 text-slate-400 dark:bg-white/5" aria-label={`Open ${project.name} in Timeline Editor`}>
      {project.thumbnail?.kind === 'image' ? <img src={fileUrl(project.thumbnail.id)} alt="" className="size-full object-cover transition duration-300 group-hover:scale-[1.02]" /> : project.thumbnail?.kind === 'video' ? <video src={fileUrl(project.thumbnail.id)} muted preload="metadata" className="size-full object-cover transition duration-300 group-hover:scale-[1.02]" /> : <span className="grid size-full place-items-center"><Video size={38} /></span>}
      <span className="absolute inset-0 grid place-items-center bg-slate-950/0 transition group-hover:bg-slate-950/20"><span className="grid size-11 scale-90 place-items-center rounded-full bg-white/95 text-violet-700 opacity-0 shadow-xl transition group-hover:scale-100 group-hover:opacity-100"><Play size={19} fill="currentColor" /></span></span>
      <span className="absolute bottom-2 right-2 rounded-lg bg-slate-950/75 px-2 py-1 text-[10px] font-bold text-white">{project.width}×{project.height}</span>
    </button>
    <div className="flex items-start gap-3 p-4"><div className="min-w-0 flex-1"><h3 className="truncate font-display text-base font-extrabold">{project.name}</h3><p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{project.mediaCount} assets · {project.workflowCount} workflows · {project.fps} FPS</p><time className="mt-2 block text-[11px] text-slate-400">Updated {new Date(project.updated_at).toLocaleDateString()}</time></div><button disabled={busy} onClick={() => setOpen(value => !value)} className="rounded-xl p-2 text-slate-500 hover:bg-slate-100 dark:hover:bg-white/8" aria-label="Project actions"><MoreHorizontal size={19} /></button></div>
    {open && <div className="absolute bottom-14 right-3 z-10 w-44 rounded-xl border border-slate-200 bg-white p-1.5 shadow-2xl dark:border-white/10 dark:bg-[#1b1924]">
      <Action icon={Pencil} text="Rename & settings" onClick={() => { setOpen(false); onEdit() }} /><Action icon={Copy} text="Duplicate" onClick={() => { setOpen(false); onDuplicate() }} /><Action icon={Trash2} text="Delete" danger onClick={() => { setOpen(false); onDelete() }} />
    </div>}
  </article>
}
function Action({ icon: Icon, text, onClick, danger = false }: { icon: typeof Pencil; text: string; onClick: () => void; danger?: boolean }) { return <button onClick={onClick} className={`flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-xs font-semibold hover:bg-slate-100 dark:hover:bg-white/8 ${danger ? 'text-red-600 dark:text-red-300' : ''}`}><Icon size={15} />{text}</button> }
