import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { ArrowLeft, MailCheck } from 'lucide-react'
import { AuthLayout } from '../../layouts/AuthLayout'
import { Field, Alert } from '../../components/ui/Field'
import { Button } from '../../components/ui/Button'
import { api } from '../../lib/api'
import { useAppConfig } from '../../lib/appConfig'

export function ForgotPage() {
  const app = useAppConfig()
  const [email, setEmail] = useState('')
  const [result, setResult] = useState<{ dev_reset_token?: string } | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    setBusy(true)
    setError(null)
    try {
      setResult(await api('/auth/forgot-password', {
        method: 'POST',
        body: JSON.stringify({ email: email.trim().toLowerCase() }),
      }))
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthLayout title={result ? 'Request received' : 'Forgot your password?'}
      subtitle={result ? 'Recovery links expire after 30 minutes.' : `Enter the email address you use for ${app.name}.`}>
      {result ? (
        <div role="status" className="grid gap-4 text-center text-sm">
          {result.dev_reset_token ? (
            <Link className="rounded-xl bg-violet-600 p-3 font-semibold text-white hover:bg-violet-700"
              to={`/reset-password#token=${encodeURIComponent(result.dev_reset_token)}`}>
              Open local development recovery link
            </Link>
          ) : (
            <div className="rounded-xl bg-violet-50 px-4 py-5 text-violet-950 dark:bg-violet-950/40 dark:text-violet-100">
              <MailCheck className="mx-auto mb-3 text-violet-600 dark:text-violet-300" size={26} aria-hidden="true" />
              <p className="leading-6">If this email is registered, check your inbox and spam folder for a link from {app.name}.</p>
            </div>
          )}
          <button type="button" onClick={() => setResult(null)} className="font-semibold hover:underline">Try another email</button>
        </div>
      ) : (
        <form className="grid grid-cols-1 gap-5" onSubmit={submit} aria-busy={busy}>
          <Field label="Email address" name="email" type="email" maxLength={255} autoComplete="email" value={email}
            onChange={event => { setEmail(event.target.value); setError(null) }} required disabled={busy} />
          <Alert error={error} />
          <Button type="submit" variant="secondary" className="min-h-12" disabled={busy}>
            {busy ? 'Sending…' : 'Request reset link'}
          </Button>
        </form>
      )}
      <Link to="/login" className="mt-5 flex items-center justify-center gap-2 text-sm font-semibold text-violet-700 hover:underline dark:text-violet-300">
        <ArrowLeft size={16} /> Back to sign in
      </Link>
    </AuthLayout>
  )
}
