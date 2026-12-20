import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../../app/AuthProvider'
import { Alert, Field } from '../../components/ui/Field'
import { Button } from '../../components/ui/Button'
import { AuthLayout } from '../../layouts/AuthLayout'
import { api } from '../../lib/api'
import { useAppConfig } from '../../lib/appConfig'
import { PasswordFields } from './PasswordFields'

export function RegisterPage() {
  const app = useAppConfig()
  const navigate = useNavigate()
  const { refresh } = useAuth()
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || password !== confirmation) return
    if (name.trim().length < 2) {
      setError('Enter a display name with at least 2 characters.')
      return
    }

    setBusy(true)
    setError(null)
    try {
      await api('/auth/register', {
        method: 'POST',
        body: JSON.stringify({
          display_name: name.trim(),
          email: email.trim().toLowerCase(),
          password,
          password_confirmation: confirmation,
        }),
      })
      const user = await refresh().catch(() => null)
      navigate(user ? '/dashboard' : '/login', { replace: true, state: { registered: true } })
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthLayout title="Create your account" subtitle={`Start editing videos and building workflows in ${app.name}.`}>
      <form onSubmit={submit} onChange={() => setError(null)} aria-busy={busy} className="grid grid-cols-1 gap-4">
        <Field label="Display name" name="display_name" autoComplete="nickname" minLength={2} maxLength={120}
          required disabled={busy} value={name} onChange={e => setName(e.target.value)} />
        <Field label="Email address" name="email" type="email" autoComplete="email" maxLength={255}
          required disabled={busy} value={email} onChange={e => setEmail(e.target.value)} />
        <PasswordFields password={password} confirmation={confirmation} onPassword={setPassword}
          onConfirmation={setConfirmation} disabled={busy} />
        <Alert error={error} />
        <Button type="submit" variant="secondary" disabled={busy || password !== confirmation} className="min-h-12">
          {busy ? 'Creating account…' : 'Create account'}
        </Button>
      </form>
      <p className="mt-5 text-center text-sm text-slate-600 dark:text-slate-300">
        Already have an account?{' '}
        <Link className="font-bold text-violet-700 hover:underline dark:text-violet-300" to="/login">Sign in</Link>
      </p>
    </AuthLayout>
  )
}
