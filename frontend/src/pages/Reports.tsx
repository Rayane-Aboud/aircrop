import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { downloadReportPdf, listReports } from '../api'
import type { ReportRow } from '../api'
import { useAuth } from '../auth'
import Icon from '../components/Icon'
import { PageHeader } from '../components/Layout'
import { VerdictTag } from '../components/Verdict'
import { VERDICT_LABEL, fmtDateTime } from '../components/format'

type Filter = 'all' | 'healthy' | 'stressed' | 'no_detection' | 'pending'
const FILTERS: { key: Filter; label: string }[] = [
  { key: 'all', label: 'All' },
  { key: 'stressed', label: VERDICT_LABEL.stressed },
  { key: 'healthy', label: VERDICT_LABEL.healthy },
  { key: 'no_detection', label: VERDICT_LABEL.no_detection },
  { key: 'pending', label: 'In progress / failed' },
]

function matches(row: ReportRow, f: Filter) {
  if (f === 'all') return true
  if (f === 'pending') return row.status !== 'done'
  return row.status === 'done' && row.crop_health?.status === f
}

export default function Reports() {
  const { user } = useAuth()
  const [rows, setRows] = useState<ReportRow[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    listReports()
      .then(setRows)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : 'Failed to load'))
      .finally(() => setLoading(false))
  }, [])

  const [params, setParams] = useSearchParams()
  const month = params.get('month') // YYYY-MM, set by the Overview chart
  const [q, setQ] = useState('')
  const [filter, setFilter] = useState<Filter>('all')
  const isFarmer = user?.role === 'farmer'
  const title = isFarmer ? 'My reports' : 'Reports'

  const shown = useMemo(
    () =>
      rows.filter(
        (r) =>
          matches(r, filter) &&
          (!month || r.created_at.slice(0, 7) === month) &&
          (!q || (r.land_name ?? '').toLowerCase().includes(q.toLowerCase())),
      ),
    [rows, filter, q, month],
  )
  const counts = useMemo(() => {
    const c = {} as Record<Filter, number>
    for (const f of FILTERS) c[f.key] = rows.filter((r) => matches(r, f.key)).length
    return c
  }, [rows])

  const download = (row: ReportRow) => {
    if (row.report_pdf_url) {
      downloadReportPdf(row.report_pdf_url, `aircrop-report-${row.id}.pdf`).catch(() =>
        window.open(row.report_pdf_url!, '_blank'),
      )
    }
  }

  return (
    <div>
      <PageHeader eyebrow="Archive" title={title} description="Every crop-health analysis, newest first." />

      {error && <p className="alert alert-danger mb-4"><Icon name="alert" size={14} /> {error}</p>}

      <div className="panel">
        <div className="flex flex-wrap items-center gap-2 px-3 py-2" style={{ borderBottom: '1px solid var(--border)' }}>
          {!isFarmer && (
            <label className="flex h-7 w-60 items-center gap-2 px-2" style={{ background: 'var(--inset)', border: '1px solid var(--border-strong)', borderRadius: 2 }}>
              <Icon name="search" size={13} style={{ color: 'var(--faint)' }} />
              <input
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="Filter by land"
                className="w-full bg-transparent text-[12.5px] outline-none"
                aria-label="Filter by land"
              />
            </label>
          )}
          <div className="flex flex-wrap gap-1">
            {FILTERS.map((f) => (
              <button
                key={f.key}
                type="button"
                onClick={() => setFilter(f.key)}
                className="h-7 px-2 text-[12px]"
                style={
                  filter === f.key
                    ? { background: 'var(--select-dim)', color: 'var(--on-select-dim)', border: '1px solid var(--select)', borderRadius: 2 }
                    : { color: 'var(--muted)', border: '1px solid var(--border)', borderRadius: 2 }
                }
              >
                {f.label} <span className="num" style={{ opacity: 0.7 }}>{counts[f.key] ?? 0}</span>
              </button>
            ))}
          </div>
          {month && (
            <span className="pill pill-select">
              {new Intl.DateTimeFormat('en-GB', { month: 'long', year: 'numeric' }).format(new Date(`${month}-01T00:00:00`))}
              <button type="button" aria-label="Clear month filter" onClick={() => setParams({})}>
                <Icon name="close" size={10} />
              </button>
            </span>
          )}
          <div className="flex-1" />
          <span className="num text-[12px]" style={{ color: 'var(--faint)' }}>
            {shown.length} of {rows.length}
          </span>
        </div>

        {loading ? (
          <p className="p-4 text-[13px]" style={{ color: 'var(--muted)' }}>Loading…</p>
        ) : shown.length === 0 ? (
          <p className="p-4 text-[13px]" style={{ color: 'var(--muted)' }}>
            {rows.length === 0 ? 'No reports yet.' : 'No report matches this filter.'}
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="table">
              <thead>
                <tr>
                  {!isFarmer && <th>Land</th>}
                  <th>Verdict</th>
                  <th>Confidence</th>
                  <th>Regions (ok / stressed)</th>
                  <th>Images</th>
                  <th>Generated</th>
                  <th className="text-right!">Report</th>
                </tr>
              </thead>
              <tbody>
                {shown.map((row) => {
                  const ch = row.crop_health
                  return (
                    <tr key={row.id}>
                      {!isFarmer && <td className="font-medium">{row.land_name ?? '—'}</td>}
                      <td><VerdictTag report={row} /></td>
                      <td className="mono">{ch ? `${Math.round(ch.confidence * 100)} %` : '—'}</td>
                      <td className="mono">{ch ? `${ch.healthy_regions} / ${ch.stressed_regions}` : '—'}</td>
                      <td className="mono">{row.image_count}</td>
                      <td className="mono" style={{ color: 'var(--muted)' }}>{fmtDateTime(row.created_at)}</td>
                      <td className="text-right">
                        {row.report_pdf_url ? (
                          <button type="button" onClick={() => download(row)} className="btn-ghost h-6! px-2! text-[12px]!">
                            <Icon name="download" size={12} /> PDF
                          </button>
                        ) : (
                          <span style={{ color: 'var(--faint)' }}>—</span>
                        )}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
