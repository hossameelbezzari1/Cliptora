import { Link } from 'react-router-dom'
import { useAppConfig } from '../../lib/appConfig'

export function Logo({ compact = false, onClick }: { compact?: boolean; onClick?: () => void }) {
    const app = useAppConfig()
    const hasDarkVariant = app.branding.logoDark && app.branding.logoDark !== app.branding.logo
    return <Link to="/dashboard" onClick={onClick} aria-label={`${app.name} workspace`} className="flex shrink-0 items-center gap-2.5">
        {hasDarkVariant ? (
            <>
                <img className="h-10 w-10 rounded-lg object-contain dark:hidden" src={app.branding.logo} alt="" />
                <img className="hidden h-10 w-10 rounded-lg object-contain dark:block" src={app.branding.logoDark} alt="" />
            </>
        ) : (
            <img className="h-10 w-10 rounded-lg object-contain" src={app.branding.logo} alt="" />
        )}
        <div className={compact ? 'hidden xl:block' : ''}>
            <strong className="font-display text-base font-extrabold tracking-tight">{app.name}</strong>
            <p className="text-[10px] text-cl-muted dark:text-cl-dark-muted">{app.tagline}</p>
        </div>
    </Link>
}

export const AppLogo = Logo
