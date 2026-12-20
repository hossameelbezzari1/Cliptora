import { Link } from 'react-router-dom'
export function Logo({ compact = false, onClick }: { compact?: boolean; onClick?: () => void }) {
    return <Link to="/dashboard" onClick={onClick} aria-label="Cliptora workspace" className="flex shrink-0 items-center gap-2.5">
        <img className="h-10 w-10 rounded-lg object-contain" src="/assets/logo.png" alt="" />
        <div className={compact ? 'hidden xl:block' : ''}>
            <strong className="font-display text-base font-extrabold tracking-tight">Cliptora</strong>
            <p className="text-[10px] text-cl-muted dark:text-cl-dark-muted">AI Video Editor</p>
        </div>
    </Link>
}
