import { useEffect, useState } from 'react'
import { connectToCloud, getSyncInfo, type SyncInfo } from '../api'
import { useAuth } from '../auth'
import Icon from '../components/Icon'

// Pre-filled cloud address in the desktop app's first-run screen.
const DEFAULT_HUB = import.meta.env.VITE_DEFAULT_HUB_URL ?? ''

export default function Login() {
  const { login } = useAuth()
  const [info, setInfo] = useState<SyncInfo | null>(null)
  const [hubUrl, setHubUrl] = useState(DEFAULT_HUB)
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    getSyncInfo().then((i) => {
      setInfo(i)
      if (i.linked_user) setUsername(i.linked_user)
    })
  }, [])

  // Desktop app, first start: this computer isn't linked to a cloud account yet.
  const linking = info?.role === 'edge' && !info.registered
  const desktop = info?.role === 'edge'

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setBusy(true)
    try {
      if (linking) await connectToCloud(hubUrl.trim().replace(/\/+$/, ''), username.trim(), password)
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
          <p className="text-[12.5px]" style={{ color: 'var(--muted)' }}>
            {linking ? 'Connect this computer to your Aircrop account' : 'Crop health platform'}
          </p>
        </div>

        {linking && (
          <p className="alert mb-4">
            <Icon name="info" size={14} /> Needs internet once. Afterwards Aircrop works offline on this computer
            and syncs by itself whenever a connection is available.
          </p>
        )}

        <form onSubmit={onSubmit} className="space-y-4">
          {linking && (
            <label className="field-label">
              Cloud address
              <input
                type="url"
                value={hubUrl}
                onChange={(e) => setHubUrl(e.target.value)}
                placeholder="https://app.aircrop.example"
                required
                className="input h-9!"
              />
            </label>
          )}
          <label className="field-label">
            Username
            <input
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              autoComplete="username"
              required
              autoFocus={!info?.linked_user}
              readOnly={desktop && !!info?.linked_user}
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
            {busy ? (linking ? 'Connecting and downloading your data…' : 'Signing in…') : linking ? 'Connect' : 'Sign in'}
          </button>
        </form>
      </div>
      <p className="text-[12px]" style={{ color: 'var(--faint)' }}>
        {desktop && info?.registered ? `Aircrop desktop · linked to ${info.hub_url}` : 'Aircrop · Algeria'}
      </p>
    </div>
  )
}
