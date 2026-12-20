import { useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../../app/AuthProvider'
import { AuthLayout } from '../../layouts/AuthLayout'
import { Alert } from '../../components/ui/Field'
import { Button } from '../../components/ui/Button'
import { api } from '../../lib/api'
import { PasswordFields } from './PasswordFields'

export function ResetPage() {
  const { hash, search } = useLocation()
  const token = (new URLSearchParams(hash.slice(1)).get('token') ?? new URLSearchParams(search).get('token'))?.trim()
  const navigate = useNavigate()
  const { refresh } = useAuth()
  const [password, setPassword] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!token || busy || password !== confirmation) return
    setBusy(true)
    setError(null)
    try {
      await api('/auth/reset-password', {
        method: 'POST',
        body: JSON.stringify({ token, password, password_confirmation: confirmation }),
      })
      await refresh().catch(() => null)
      navigate('/login', { replace: true, state: { passwordReset: true } })
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthLayout title={token ? 'Choose a new password' : 'Incomplete reset link'}
      subtitle={token ? 'Signing in again will be required on all devices.' : 'Open the complete link or request a new one to reset your password.'}>
      {token && (
        <form className="grid grid-cols-1 gap-5" onSubmit={submit} onChange={() => setError(null)} aria-busy={busy}>
          <PasswordFields password={password} confirmation={confirmation} onPassword={setPassword}
            onConfirmation={setConfirmation} disabled={busy} />
          <Alert error={error} />
          <Button type="submit" variant="secondary" className="min-h-12" disabled={busy || password !== confirmation}>
            {busy ? 'Updating…' : 'Reset password'}
          </Button>
        </form>
      )}
      <Link to="/forgot-password" className="mt-5 block text-center text-sm font-semibold text-violet-700 hover:underline dark:text-violet-300">
        Request a new link
      </Link>
    </AuthLayout>
  )
}
