import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { createLand, listLands, listUsers } from '../api'
import type { Land, User } from '../api'
import Icon from '../components/Icon'
import { PageHeader } from '../components/Layout'
import { useCrumbs } from '../components/crumbs'

/**
 * A single project (farmer). Shows the farmer's info and their lands as
 * clickable cards. The farmer is fixed by the route — no farmer dropdown.
 */
export default function ProjectDetail() {
  const { farmerId } = useParams<{ farmerId: string }>()
  const id = Number(farmerId)

  const [farmer, setFarmer] = useState<User | null>(null)
  const [lands, setLands] = useState<Land[]>([])
  const [error, setError] = useState<string | null>(null)
  const [showAdd, setShowAdd] = useState(false)

  const [lName, setLName] = useState('')
  const [lCrop, setLCrop] = useState('')
  const [lLocation, setLLocation] = useState('')
  const navigate = useNavigate()

  useCrumbs([{ label: 'Projects', to: '/projects' }, { label: farmer?.display_name ?? '…' }])
  const totalArea = lands.reduce((a, l) => a + (l.area_hectares ?? 0), 0)
  const totalReports = lands.reduce((a, l) => a + l.report_count, 0)

  const reload = () => {
    listUsers('farmer')
      .then((all) => setFarmer(all.find((u) => u.id === id) ?? null))
      .catch(() => setFarmer(null))
    listLands(id)
      .then(setLands)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : 'Failed to load lands'))
  }

  useEffect(reload, [id])

  const addLand = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    try {
      await createLand({
        name: lName.trim(),
        farmer: id,
        crop_type: lCrop.trim(),
        location_name: lLocation.trim(),
      })
      setLName('')
      setLCrop('')
      setLLocation('')
      setShowAdd(false)
      reload()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to add land')
    }
  }

  return (
    <div>
      <PageHeader
        eyebrow="Project"
        title={farmer?.display_name ?? 'Farmer'}
        description={
          farmer && (
            <>
              <span className="mono">@{farmer.username}</span>
              {farmer.email ? ` · ${farmer.email}` : ''}
              {farmer.phone ? ` · ${farmer.phone}` : ''}
            </>
          )
        }
        actions={
          !showAdd && (
            <button type="button" className="btn-primary" onClick={() => setShowAdd(true)}>
              <Icon name="plus" size={14} /> Add land
            </button>
          )
        }
      />

      {error && <p className="alert alert-danger mb-4"><Icon name="alert" size={14} /> {error}</p>}

      <div className="mb-4 grid grid-cols-3 gap-3">
        {[
          ['Lands', String(lands.length)],
          ['Total area', totalArea ? `${totalArea.toFixed(1)} ha` : '—'],
          ['Analyses', String(totalReports)],
        ].map(([k, v]) => (
          <div key={k} className="panel px-4 py-3">
            <p className="stat-label">{k}</p>
            <p className="stat-value mt-1">{v}</p>
          </div>
        ))}
      </div>

      {showAdd && (
        <form onSubmit={addLand} className="panel mb-4 p-4">
          <div className="mb-3 flex items-center justify-between">
            <p className="text-[13px] font-semibold">New land for {farmer?.display_name ?? 'this farmer'}</p>
            <button type="button" className="btn-icon" onClick={() => setShowAdd(false)} aria-label="Close">
              <Icon name="close" size={14} />
            </button>
          </div>
          <div className="grid items-end gap-3 sm:grid-cols-[1fr_1fr_1fr_auto]">
            <label className="field-label">
              Land name
              <input value={lName} onChange={(e) => setLName(e.target.value)} className="input" placeholder="e.g. North Field" required autoFocus />
            </label>
            <label className="field-label">
              Crop type
              <input value={lCrop} onChange={(e) => setLCrop(e.target.value)} className="input" placeholder="e.g. Wheat" />
            </label>
            <label className="field-label">
              Location
              <input value={lLocation} onChange={(e) => setLLocation(e.target.value)} className="input" placeholder="e.g. Blida, Algeria" />
            </label>
            <button type="submit" className="btn-primary">Add land</button>
          </div>
        </form>
      )}

      <div className="panel">
        <div className="flex items-center justify-between px-3 py-2" style={{ borderBottom: '1px solid var(--border)' }}>
          <p className="eyebrow">Lands</p>
          <span className="num text-[12px]" style={{ color: 'var(--faint)' }}>{lands.length}</span>
        </div>
        {lands.length === 0 ? (
          <p className="p-4 text-[13px]" style={{ color: 'var(--muted)' }}>No lands yet. Add one to run an analysis.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Crop</th>
                  <th>Location</th>
                  <th>Area</th>
                  <th>Boundary</th>
                  <th>Analyses</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {lands.map((l) => (
                  <tr
                    key={l.id}
                    className="cursor-pointer"
                    onClick={() => navigate(`/projects/${id}/lands/${l.id}`)}
                    onKeyDown={(e) => e.key === 'Enter' && navigate(`/projects/${id}/lands/${l.id}`)}
                    tabIndex={0}
                  >
                    <td className="font-medium">{l.name}</td>
                    <td>{l.crop_type || '—'}</td>
                    <td style={{ color: 'var(--muted)' }}>{l.location_name || '—'}</td>
                    <td className="mono">{l.area_hectares ? `${l.area_hectares.toFixed(1)} ha` : '—'}</td>
                    <td>
                      {l.boundary ? (
                        <span className="pill pill-green">Drawn</span>
                      ) : (
                        <span className="pill">Not drawn</span>
                      )}
                    </td>
                    <td className="mono">{l.report_count}</td>
                    <td className="text-right" style={{ color: 'var(--faint)' }}>
                      <Icon name="chevronRight" size={14} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
