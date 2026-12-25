/**
 * Overview: the agronomist's / admin's home. Everything here is computed from
 * data the app already has (lands, reports, fleet), so it is always true.
 */
import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { getFleet, listLands, listReports } from '../api'
import type { FleetState, Land, ReportRow } from '../api'
import { useAuth } from '../auth'
import Icon from '../components/Icon'
import type { IconName } from '../components/Icon'
import { PageHeader } from '../components/Layout'
import { VerdictTag } from '../components/Verdict'
import { fmtDateTime } from '../components/format'

type Bucket = { key: string; label: string; healthy: number; stressed: number; none: number }

const MONTH = new Intl.DateTimeFormat('en-GB', { month: 'short' })
const MONTH_YEAR = new Intl.DateTimeFormat('en-GB', { month: 'long', year: 'numeric' })

function monthKey(d: Date) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`
}

/** Last 12 months, oldest first, with verdict counts of finished analyses. */
function byMonth(reports: ReportRow[]): Bucket[] {
  const now = new Date()
  const buckets: Bucket[] = []
  for (let i = 11; i >= 0; i--) {
    const d = new Date(now.getFullYear(), now.getMonth() - i, 1)
    buckets.push({ key: monthKey(d), label: MONTH.format(d), healthy: 0, stressed: 0, none: 0 })
  }
  const index = new Map(buckets.map((b) => [b.key, b]))
  for (const r of reports) {
    if (r.status !== 'done' || !r.crop_health) continue
    const b = index.get(monthKey(new Date(r.created_at)))
    if (!b) continue
    if (r.crop_health.status === 'healthy') b.healthy++
    else if (r.crop_health.status === 'stressed') b.stressed++
    else b.none++
  }
  return buckets
}

export default function Overview() {
  const { user } = useAuth()
  const [lands, setLands] = useState<Land[]>([])
  const [reports, setReports] = useState<ReportRow[]>([])
  const [fleet, setFleet] = useState<FleetState | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    Promise.all([
      listLands().then(setLands).catch(() => setLands([])),
      listReports().then(setReports).catch(() => setReports([])),
      getFleet().then(setFleet).catch(() => setFleet(null)),
    ]).finally(() => setLoading(false))
  }, [])

  const latestByLand = useMemo(() => {
    const m = new Map<string, ReportRow>()
    for (const r of reports) {
      if (!r.land || r.status !== 'done') continue
      const prev = m.get(r.land)
      if (!prev || r.created_at > prev.created_at) m.set(r.land, r)
    }
    return m
  }, [reports])

  const buckets = useMemo(() => byMonth(reports), [reports])
  const thisMonth = buckets[11]
  const lastMonth = buckets[10]
  const countOf = (b: Bucket) => b.healthy + b.stressed + b.none
  const hectares = lands.reduce((a, l) => a + (l.area_hectares ?? 0), 0)

  const attention = lands
    .map((l) => ({ land: l, latest: latestByLand.get(l.id) }))
    .filter((x) => x.latest?.crop_health?.status === 'stressed')
    .map((x) => {
      const ch = x.latest!.crop_health!
      const total = ch.healthy_regions + ch.stressed_regions
      return { ...x, share: total ? ch.stressed_regions / total : 0 }
    })
    .sort((a, b) => b.share - a.share)

  const noBoundary = lands.filter((l) => !l.boundary)
  const neverAnalysed = lands.filter((l) => l.report_count === 0)
  const online = fleet?.enabled ? fleet.vehicles.filter((v) => v.connected).length : null
  const flying = fleet?.enabled ? fleet.vehicles.filter((v) => v.armed).length : 0
  const delta = countOf(thisMonth) - countOf(lastMonth)

  const landPath = (l: Land) => (user?.role === 'agronomist' ? `/projects/${l.farmer}/lands/${l.id}` : undefined)

  return (
    <div>
      <PageHeader
        eyebrow="Home"
        title="Overview"
        description={`Crop health across ${lands.length} field${lands.length === 1 ? '' : 's'}${user?.role === 'super_admin' ? ' on the platform' : ''}.`}
      />

      <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
        <Kpi icon="field" label="Fields monitored" value={String(lands.length)} note={`${noBoundary.length} without boundary`} />
        <Kpi icon="land" label="Total area" value={hectares ? `${hectares.toFixed(1)} ha` : '—'} />
        <Kpi
          icon="health"
          label="Analyses this month"
          value={String(countOf(thisMonth))}
          note={delta === 0 ? 'same as last month' : `${delta > 0 ? '▲' : '▼'} ${Math.abs(delta)} vs last month`}
        />
        <Kpi
          icon="alert"
          label="Fields with stress"
          value={String(attention.length)}
          tone={attention.length ? 'warn' : undefined}
          note="latest analysis per field"
        />
        <Kpi
          icon="drone"
          label="Drones online"
          value={online == null ? '—' : String(online)}
          note={online == null ? 'fleet service off' : `${flying} flying`}
        />
      </div>

      <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <HealthChart buckets={buckets} loading={loading} />

        <div className="space-y-4">
          <Card title="Needs attention" count={attention.length}>
            {attention.length === 0 ? (
              <Empty>{loading ? 'Loading…' : 'No field is stressed in its latest analysis.'}</Empty>
            ) : (
              <ul>
                {attention.slice(0, 6).map(({ land, latest, share }) => (
                  <Row key={land.id} to={landPath(land)}>
                    <div className="min-w-0 flex-1">
                      <p className="truncate font-medium">{land.name}</p>
                      <p className="truncate text-[12px]" style={{ color: 'var(--muted)' }}>
                        {land.farmer_name} · {fmtDateTime(latest!.created_at)}
                      </p>
                    </div>
                    <span className="mono text-[12px]" style={{ color: 'var(--warn)' }}>{Math.round(share * 100)} % stressed</span>
                  </Row>
                ))}
              </ul>
            )}
          </Card>

          {(noBoundary.length > 0 || neverAnalysed.length > 0) && (
            <Card title="Setup gaps">
              <ul>
                {noBoundary.slice(0, 4).map((l) => (
                  <Row key={`b${l.id}`} to={landPath(l)}>
                    <Icon name="boundary" size={14} style={{ color: 'var(--muted)' }} />
                    <span className="min-w-0 flex-1 truncate">{l.name}</span>
                    <span className="text-[12px]" style={{ color: 'var(--muted)' }}>no boundary, can't fly</span>
                  </Row>
                ))}
                {neverAnalysed.slice(0, 4).map((l) => (
                  <Row key={`a${l.id}`} to={landPath(l)}>
                    <Icon name="health" size={14} style={{ color: 'var(--muted)' }} />
                    <span className="min-w-0 flex-1 truncate">{l.name}</span>
                    <span className="text-[12px]" style={{ color: 'var(--muted)' }}>never analysed</span>
                  </Row>
                ))}
              </ul>
            </Card>
          )}
        </div>
      </div>

      <div className="mt-4">
        <Card title="Recent activity" action={<Link to="/reports" className="text-[12px] hover:underline" style={{ color: 'var(--muted)' }}>All reports →</Link>}>
          {reports.length === 0 ? (
            <Empty>{loading ? 'Loading…' : 'No analysis yet. Open a field and upload drone images.'}</Empty>
          ) : (
            <table className="table">
              <tbody>
                {reports.slice(0, 6).map((r) => (
                  <tr key={r.id}>
                    <td className="w-40"><VerdictTag report={r} /></td>
                    <td className="font-medium">{r.land_name ?? '—'}</td>
                    <td className="mono" style={{ color: 'var(--muted)' }}>{r.image_count} image{r.image_count === 1 ? '' : 's'}</td>
                    <td className="mono text-right" style={{ color: 'var(--muted)' }}>{fmtDateTime(r.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
      </div>
    </div>
  )
}

// ------------------------------------------------------------------ chart

const SERIES = [
  { key: 'healthy', label: 'Healthy', color: 'var(--chart-healthy)' },
  { key: 'stressed', label: 'Stressed', color: 'var(--chart-stressed)' },
  { key: 'none', label: 'No detection', color: 'var(--chart-none)' },
] as const

function HealthChart({ buckets, loading }: { buckets: Bucket[]; loading: boolean }) {
  const navigate = useNavigate()
  const [hover, setHover] = useState<number | null>(null)
  const [asTable, setAsTable] = useState(false)
  const totals = buckets.map((b) => b.healthy + b.stressed + b.none)
  const max = Math.max(1, ...totals)
  const ticks = niceTicks(max)
  const top = ticks[ticks.length - 1]

  const W = 720
  const H = 240
  const pad = { l: 32, r: 8, t: 10, b: 24 }
  const iw = W - pad.l - pad.r
  const ih = H - pad.t - pad.b
  const slot = iw / buckets.length
  const bw = Math.min(28, slot * 0.56)
  const y = (v: number) => pad.t + ih - (v / top) * ih
  const GAP = 2 // surface gap between stacked segments

  const hovered = hover != null ? buckets[hover] : null

  return (
    <Card
      title="Field health by month"
      subtitle="Finished analyses by verdict, last 12 months. Click a month to open its reports."
      action={
        <button type="button" className="btn-ghost h-6! px-2! text-[12px]!" onClick={() => setAsTable((t) => !t)}>
          {asTable ? 'Chart' : 'Table'}
        </button>
      }
    >
      <div className="flex flex-wrap items-center gap-4 px-4 pt-3 text-[12px]" style={{ color: 'var(--muted)' }}>
        {SERIES.map((s) => (
          <span key={s.key} className="flex items-center gap-1.5">
            <span className="inline-block h-2.5 w-2.5" style={{ background: s.color, borderRadius: 1 }} />
            {s.label}
          </span>
        ))}
      </div>

      {asTable ? (
        <div className="overflow-x-auto p-2">
          <table className="table">
            <thead>
              <tr>
                <th>Month</th>
                {SERIES.map((s) => <th key={s.key} className="text-right!">{s.label}</th>)}
                <th className="text-right!">Total</th>
              </tr>
            </thead>
            <tbody>
              {buckets.map((b, i) => (
                <tr key={b.key} className="cursor-pointer" onClick={() => navigate(`/reports?month=${b.key}`)}>
                  <td>{MONTH_YEAR.format(new Date(`${b.key}-01T00:00:00`))}</td>
                  <td className="mono text-right">{b.healthy}</td>
                  <td className="mono text-right">{b.stressed}</td>
                  <td className="mono text-right">{b.none}</td>
                  <td className="mono text-right font-medium">{totals[i]}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="relative px-2 pb-2">
          <svg viewBox={`0 0 ${W} ${H}`} className="block w-full" role="img" aria-label="Stacked bar chart of analyses per month by verdict">
            {ticks.map((t) => (
              <g key={t}>
                <line x1={pad.l} x2={W - pad.r} y1={y(t)} y2={y(t)} stroke="var(--border)" strokeWidth={1} />
                <text x={pad.l - 6} y={y(t) + 3.5} textAnchor="end" fontSize={10} fill="var(--faint)" className="mono">{t}</text>
              </g>
            ))}
            {buckets.map((b, i) => {
              const cx = pad.l + slot * i + slot / 2
              let acc = 0
              const segs = SERIES.map((s) => {
                const v = b[s.key]
                const y0 = y(acc)
                acc += v
                const y1 = y(acc)
                return { s, v, y0, y1 }
              }).filter((g) => g.v > 0)
              return (
                <g
                  key={b.key}
                  onMouseEnter={() => setHover(i)}
                  onMouseLeave={() => setHover(null)}
                  onClick={() => navigate(`/reports?month=${b.key}`)}
                  style={{ cursor: 'pointer' }}
                >
                  {/* hit target wider than the bar */}
                  <rect x={pad.l + slot * i} y={pad.t} width={slot} height={ih} fill={hover === i ? 'var(--hover)' : 'transparent'} opacity={0.6} />
                  {segs.map((g, k) => {
                    const h = Math.max(0, g.y0 - g.y1 - (k < segs.length - 1 ? GAP : 0))
                    return <rect key={g.s.key} x={cx - bw / 2} y={g.y0 - h} width={bw} height={h} fill={g.s.color} rx={k === segs.length - 1 ? 2 : 0} />
                  })}
                  <text x={cx} y={H - 8} textAnchor="middle" fontSize={10.5} fill={i === 11 ? 'var(--text)' : 'var(--muted)'} fontWeight={i === 11 ? 600 : 400}>
                    {b.label}
                  </text>
                </g>
              )
            })}
            <line x1={pad.l} x2={W - pad.r} y1={y(0)} y2={y(0)} stroke="var(--border-strong)" strokeWidth={1} />
          </svg>

          {hovered && hover != null && (
            <div
              className="pointer-events-none absolute top-2 z-10 min-w-40 px-3 py-2 text-[12px]"
              style={{
                left: `calc(${((pad.l + slot * hover + slot / 2) / W) * 100}% + ${hover > 8 ? -170 : 12}px)`,
                background: 'var(--panel)',
                border: '1px solid var(--border-strong)',
                borderRadius: 2,
              }}
            >
              <p className="mb-1 font-semibold">{MONTH_YEAR.format(new Date(`${hovered.key}-01T00:00:00`))}</p>
              {SERIES.map((s) => (
                <p key={s.key} className="flex items-center justify-between gap-4">
                  <span className="flex items-center gap-1.5" style={{ color: 'var(--muted)' }}>
                    <span className="inline-block h-2 w-2" style={{ background: s.color }} /> {s.label}
                  </span>
                  <span className="mono">{hovered[s.key]}</span>
                </p>
              ))}
              <p className="mt-1 flex justify-between pt-1" style={{ borderTop: '1px solid var(--border)' }}>
                <span style={{ color: 'var(--muted)' }}>Total</span>
                <span className="mono font-medium">{totals[hover]}</span>
              </p>
            </div>
          )}
          {!loading && totals.every((t) => t === 0) && (
            <p className="absolute inset-0 flex items-center justify-center text-[13px]" style={{ color: 'var(--faint)' }}>
              No finished analysis in the last 12 months.
            </p>
          )}
        </div>
      )}
    </Card>
  )
}

function niceTicks(max: number): number[] {
  const step = max <= 5 ? 1 : max <= 10 ? 2 : max <= 25 ? 5 : max <= 50 ? 10 : Math.ceil(max / 5 / 10) * 10
  const out: number[] = []
  for (let v = 0; v <= max + step - 1; v += step) out.push(v)
  if (out[out.length - 1] < max) out.push(out[out.length - 1] + step)
  return out
}

// ------------------------------------------------------------------ bits

function Kpi({ icon, label, value, note, tone }: { icon: IconName; label: string; value: string; note?: string; tone?: 'warn' }) {
  return (
    <div className="panel px-4 py-3">
      <p className="stat-label flex items-center gap-1.5">
        <Icon name={icon} size={12} /> {label}
      </p>
      <p className="num mt-1 text-[20px] font-semibold leading-tight" style={tone === 'warn' ? { color: 'var(--warn)' } : undefined}>
        {value}
      </p>
      {note && <p className="mt-0.5 text-[11.5px]" style={{ color: 'var(--faint)' }}>{note}</p>}
    </div>
  )
}

function Card({ title, subtitle, count, action, children }: {
  title: string; subtitle?: string; count?: number; action?: React.ReactNode; children: React.ReactNode
}) {
  return (
    <section className="panel">
      <header className="flex items-start justify-between gap-3 px-4 py-2.5" style={{ borderBottom: '1px solid var(--border)' }}>
        <div className="min-w-0">
          <h2 className="text-[13.5px] font-semibold">
            {title}
            {count != null && count > 0 && <span className="num ml-2 text-[12px] font-normal" style={{ color: 'var(--faint)' }}>{count}</span>}
          </h2>
          {subtitle && <p className="text-[12px]" style={{ color: 'var(--muted)' }}>{subtitle}</p>}
        </div>
        {action}
      </header>
      {children}
    </section>
  )
}

function Row({ to, children }: { to?: string; children: React.ReactNode }) {
  const cls = 'flex items-center gap-2.5 px-4 py-2 text-[13px]'
  const style = { borderBottom: '1px solid var(--border)' }
  return (
    <li>
      {to ? (
        <Link to={to} className={`${cls} hover:bg-[var(--hover)]`} style={style}>{children}</Link>
      ) : (
        <div className={cls} style={style}>{children}</div>
      )}
    </li>
  )
}

function Empty({ children }: { children: React.ReactNode }) {
  return <p className="px-4 py-3 text-[13px]" style={{ color: 'var(--muted)' }}>{children}</p>
}
