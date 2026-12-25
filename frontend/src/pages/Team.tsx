/**
 * Team (super admin): agronomists and flight operators in one place.
 * Farmers are created by their agronomist, so they are not managed here.
 */
import { useEffect, useMemo, useState } from 'react'
import { createUser, listUsers } from '../api'
import type { Role, User } from '../api'
import { ROLE_LABEL } from '../auth'
import Icon from '../components/Icon'
import { PageHeader } from '../components/Layout'
import { fmtDate } from '../components/format'

type Staff = Extract<Role, 'agronomist' | 'operator' | 'super_admin'>
const FILTERS: { key: 'all' | Staff; label: string }[] = [
  { key: 'all', label: 'All' },
  { key: 'agronomist', label: 'Agronomists' },
  { key: 'operator', label: 'Flight operators' },
  { key: 'super_admin', label: 'Admins' },
]

const ROLE_HELP: Record<'agronomist' | 'operator', string> = {
  agronomist: 'Manages farmers and fields, runs analyses, writes reports, plans flights.',
  operator: 'Flies drone surveys (real or simulated) over any field and runs simulation scenarios. Sees no reports.',
}

export default function Team() {
  const [people, setPeople] = useState<User[]>([])
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [filter, setFilter] = useState<'all' | Staff>('all')
  const [showAdd, setShowAdd] = useState(false)

  const [role, setRole] = useState<'agronomist' | 'operator'>('agronomist')
  const [name, setName] = useState('')
  const [username, setUsername] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')

  const reload = () => {
    listUsers()
      .then((all) => setPeople(all.filter((u) => u.role !== 'farmer')))
      .catch((e: unknown) => setError(e instanceof Error ? e.message : 'Failed to load'))
  }
  useEffect(reload, [])

  const shown = useMemo(() => people.filter((p) => filter === 'all' || p.role === filter), [people, filter])
  const count = (k: 'all' | Staff) => (k === 'all' ? people.length : people.filter((p) => p.role === k).length)

  const add = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    try {
      const [first_name, ...rest] = name.trim().split(' ')
      await createUser({ username: username.trim(), password, role, email: email.trim(), first_name: first_name || '', last_name: rest.join(' ') })
      setNotice(`${ROLE_LABEL[role]} @${username.trim()} created.`)
      setName('')
      setUsername('')
      setEmail('')
      setPassword('')
      setShowAdd(false)
      reload()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create the account')
    }
  }

  return (
    <div>
      <PageHeader
        eyebrow="Administration"
        title="Team"
        description="Agronomists and flight operators. Farmers are added by their agronomist."
        actions={!showAdd && (
          <button type="button" className="btn-primary" onClick={() => setShowAdd(true)}>
            <Icon name="plus" size={14} /> Add person
          </button>
        )}
      />

      {error && <p className="alert alert-danger mb-4"><Icon name="alert" size={14} /> {error}</p>}
      {notice && <p className="alert mb-4" style={{ color: 'var(--on-green-dim)', background: 'var(--green-dim)' }}><Icon name="check" size={14} /> {notice}</p>}

      {showAdd && (
        <form onSubmit={add} className="panel mb-4 p-4">
          <div className="mb-3 flex items-center justify-between">
            <p className="text-[13px] font-semibold">New account</p>
            <button type="button" className="btn-icon" onClick={() => setShowAdd(false)} aria-label="Close"><Icon name="close" size={14} /></button>
          </div>
          <div className="mb-3 grid gap-2 sm:grid-cols-2" role="radiogroup" aria-label="Role">
            {(['agronomist', 'operator'] as const).map((r) => (
              <button key={r} type="button" role="radio" aria-checked={role === r} data-active={role === r}
                className="card-select" onClick={() => setRole(r)}>
                <p className="flex items-center gap-2 text-[13px] font-semibold">
                  <Icon name={r === 'agronomist' ? 'health' : 'drone'} size={14} /> {ROLE_LABEL[r]}
                </p>
                <p className="mt-1 text-[12px]" style={{ color: 'var(--muted)' }}>{ROLE_HELP[r]}</p>
              </button>
            ))}
          </div>
          <div className="grid items-end gap-3 sm:grid-cols-2 lg:grid-cols-[1fr_1fr_1fr_1fr_auto]">
            <label className="field-label">Full name
              <input value={name} onChange={(e) => setName(e.target.value)} className="input" required />
            </label>
            <label className="field-label">Username
              <input value={username} onChange={(e) => setUsername(e.target.value)} className="input mono" required />
            </label>
            <label className="field-label">Email
              <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} className="input" />
            </label>
            <label className="field-label">Temporary password
              <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} className="input" minLength={6} required />
            </label>
            <button type="submit" className="btn-primary">Create</button>
          </div>
        </form>
      )}

      <div className="panel">
        <div className="flex flex-wrap items-center gap-1 px-3 py-2" style={{ borderBottom: '1px solid var(--border)' }}>
          {FILTERS.map((f) => (
            <button key={f.key} type="button" onClick={() => setFilter(f.key)} className="h-7 px-2 text-[12px]"
              style={filter === f.key
                ? { background: 'var(--select-dim)', color: 'var(--on-select-dim)', border: '1px solid var(--select)', borderRadius: 2 }
                : { color: 'var(--muted)', border: '1px solid var(--border)', borderRadius: 2 }}>
              {f.label} <span className="num" style={{ opacity: 0.7 }}>{count(f.key)}</span>
            </button>
          ))}
        </div>
        {shown.length === 0 ? (
          <p className="p-4 text-[13px]" style={{ color: 'var(--muted)' }}>Nobody here yet.</p>
        ) : (
          <table className="table">
            <thead>
              <tr><th>Name</th><th>Username</th><th>Role</th><th>Email</th><th>Joined</th><th>Status</th></tr>
            </thead>
            <tbody>
              {shown.map((p) => (
                <tr key={p.id}>
                  <td className="font-medium">{p.display_name}</td>
                  <td className="mono">@{p.username}</td>
                  <td>{ROLE_LABEL[p.role]}</td>
                  <td style={{ color: 'var(--muted)' }}>{p.email || '—'}</td>
                  <td className="mono" style={{ color: 'var(--muted)' }}>{fmtDate(p.date_joined)}</td>
                  <td>{p.is_active ? <span className="pill pill-green">Active</span> : <span className="pill">Disabled</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  )
}
