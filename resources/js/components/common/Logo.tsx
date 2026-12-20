import { Link } from 'react-router-dom'
import { useAppConfig } from '../../lib/appConfig'

export function Logo({ compact = false, onClick }: { compact?: boolean; onClick?: () => void }) {
    const app = useAppConfig()
    return <Link to="/dashboard" onClick={onClick} aria-label={`${app.name} workspace`} className="flex shrink-0 items-center gap-2.5">
        <img className="h-10 w-10 rounded-lg object-contain" src="/assets/logo.png" alt="" />
        <div className={compact ? 'hidden xl:block' : ''}>
            <strong className="font-display text-base font-extrabold tracking-tight">{app.name}</strong>
            <p className="text-[10px] text-cl-muted dark:text-cl-dark-muted">{app.tagline}</p>
        </div>
    </Link>
}
