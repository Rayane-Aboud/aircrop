import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { createUser, listLands, listReports, listUsers } from '../api'
import type { Land, ReportRow, User } from '../api'
import Icon from '../components/Icon'
import { PageHeader } from '../components/Layout'
import { VerdictTag } from '../components/Verdict'
import { fmtDate } from '../components/format'

/**
 * Projects = the agronomist's client farmers. Each farmer is a project;
 * clicking a card drills into that farmer's lands. No dropdowns.
 */
export default function Projects() {
  const [farmers, setFarmers] = useState<User[]>([])
  const [lands, setLands] = useState<Land[]>([])
  const [reports, setReports] = useState<ReportRow[]>([])
  const [error, setError] = useState<string | null>(null)
  const [showAdd, setShowAdd] = useState(false)

  const [fName, setFName] = useState('')
  const [fUsername, setFUsername] = useState('')
  const [fPassword, setFPassword] = useState('')

  const reload = () => {
    listUsers('farmer')
      .then(setFarmers)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : 'Failed to load farmers'))
    listLands()
      .then(setLands)
      .catch(() => setLands([]))
    listReports()
      .then(setReports)
      .catch(() => setReports([]))
  }

  useEffect(reload, [])

  // Per farmer: land count, total area and the most recent analysis.
  const stats = useMemo(() => {
    const out: Record<number, { lands: number; area: number; latest?: ReportRow }> = {}
    const farmerOf: Record<string, number> = {}
    for (const l of lands) {
      farmerOf[l.id] = l.farmer
      const s = (out[l.farmer] ??= { lands: 0, area: 0 })
      s.lands += 1
      s.area += l.area_hectares ?? 0
    }
    for (const r of reports) {
      const f = r.land ? farmerOf[r.land] : undefined
      if (f === undefined) continue
      const s = (out[f] ??= { lands: 0, area: 0 })
      if (!s.latest || r.created_at > s.latest.created_at) s.latest = r
    }
    return out
  }, [lands, reports])

  const addFarmer = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    try {
      const [first_name, ...rest] = fName.trim().split(' ')
      await createUser({
        username: fUsername.trim(),
        password: fPassword,
        role: 'farmer',
        first_name: first_name || '',
        last_name: rest.join(' '),
      })
      setFName('')
      setFUsername('')
      setFPassword('')
      setShowAdd(false)
      reload()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to add farmer')
    }
  }

  return (
    <div>
      <PageHeader
        eyebrow="Workspace"
        title="Projects"
        description="Each project is a farmer you manage. Open one to see their lands and reports."
        actions={
          !showAdd && (
            <button type="button" className="btn-primary" onClick={() => setShowAdd(true)}>
              <Icon name="plus" size={14} /> New project
            </button>
          )
        }
      />

      {error && <p className="alert alert-danger mb-4"><Icon name="alert" size={14} /> {error}</p>}

      {showAdd && (
        <form onSubmit={addFarmer} className="panel mb-4 p-4">
          <div className="mb-3 flex items-center justify-between">
            <p className="text-[13px] font-semibold">New project</p>
            <button type="button" className="btn-icon" onClick={() => setShowAdd(false)} aria-label="Close">
              <Icon name="close" size={14} />
            </button>
          </div>
          <div className="grid items-end gap-3 sm:grid-cols-[1fr_1fr_1fr_auto]">
            <label className="field-label">
              Full name
              <input value={fName} onChange={(e) => setFName(e.target.value)} className="input" placeholder="e.g. Karim Haddad" required autoFocus />
            </label>
            <label className="field-label">
              Username
              <input value={fUsername} onChange={(e) => setFUsername(e.target.value)} className="input mono" placeholder="e.g. khaddad" required />
            </label>
            <label className="field-label">
              Password
              <input
                type="password"
                value={fPassword}
                onChange={(e) => setFPassword(e.target.value)}
                className="input"
                placeholder="Temporary password"
                minLength={6}
                required
              />
            </label>
            <button type="submit" className="btn-primary">Create</button>
          </div>
        </form>
      )}

      {farmers.length === 0 ? (
        <p className="panel p-6 text-[13px]" style={{ color: 'var(--muted)' }}>
          No projects yet. Create your first one to get started.
        </p>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {farmers.map((f) => {
            const st = stats[f.id] ?? { lands: 0, area: 0 }
            return (
              <Link key={f.id} to={`/projects/${f.id}`} className="card-select p-0!">
                <div className="flex items-center gap-3 px-4 pb-3 pt-4">
                  <div
                    className="flex h-9 w-9 shrink-0 items-center justify-center text-[13px] font-semibold"
                    style={{ background: 'var(--green-dim)', color: 'var(--on-green-dim)', borderRadius: 2 }}
                  >
                    {f.display_name.slice(0, 1).toUpperCase()}
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-[13.5px] font-semibold">{f.display_name}</p>
                    <p className="mono truncate text-[11.5px]" style={{ color: 'var(--faint)' }}>@{f.username}</p>
                  </div>
                  {st.latest && <VerdictTag report={st.latest} />}
                </div>
                <dl className="mx-4 grid grid-cols-3 gap-2 py-3" style={{ borderTop: '1px solid var(--border)' }}>
                  <div>
                    <dt className="stat-label">Lands</dt>
                    <dd className="num mt-0.5 text-[13px] font-medium">{st.lands} {st.lands === 1 ? 'land' : 'lands'}</dd>
                  </div>
                  <div>
                    <dt className="stat-label">Area</dt>
                    <dd className="num mt-0.5 text-[13px] font-medium">{st.area ? `${st.area.toFixed(1)} ha` : '—'}</dd>
                  </div>
                  <div>
                    <dt className="stat-label">Last scan</dt>
                    <dd className="num mt-0.5 text-[13px] font-medium">{st.latest ? fmtDate(st.latest.created_at) : '—'}</dd>
                  </div>
                </dl>
              </Link>
            )
          })}
        </div>
      )}
    </div>
  )
}
