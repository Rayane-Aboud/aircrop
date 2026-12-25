import { useState } from 'react'
import { useAuth } from '../auth'
import Icon from '../components/Icon'

export default function Login() {
  const { login } = useAuth()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setBusy(true)
    try {
      await login(username.trim(), password)
      // Routing to the right landing page is handled by the app shell.
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Login failed')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="cad-grid flex min-h-screen flex-col items-center justify-center gap-4 p-4">
      <div className="panel w-full max-w-[448px] px-8 py-8">
        <div className="mb-6 flex flex-col items-center gap-1.5">
          <span
            className="mb-1 flex h-11 w-11 items-center justify-center"
            style={{ background: 'var(--green-dim)', color: 'var(--on-green-dim)', borderRadius: 2 }}
          >
            <Icon name="mark" size={20} />
          </span>
          <h1 className="text-[17px] font-semibold">Aircrop</h1>
          <p className="text-[12.5px]" style={{ color: 'var(--muted)' }}>Crop health platform</p>
        </div>

        <form onSubmit={onSubmit} className="space-y-4">
          <label className="field-label">
            Username
            <input
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              autoComplete="username"
              required
              autoFocus
              className="input h-9!"
            />
          </label>
          <label className="field-label">
            Password
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="current-password"
              required
              aria-invalid={error ? true : undefined}
              className="input h-9!"
            />
          </label>

          {error && (
            <p className="alert alert-danger" role="alert">
              <Icon name="alert" size={14} /> {error}
            </p>
          )}

          <button type="submit" disabled={busy} className="btn-primary h-9! w-full">
            {busy ? 'Signing in…' : 'Sign in'}
          </button>
        </form>
      </div>
      <p className="text-[12px]" style={{ color: 'var(--faint)' }}>Aircrop · Algeria</p>
    </div>
  )
}
