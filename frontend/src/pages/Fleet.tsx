import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  CircleMarker,
  MapContainer,
  Marker,
  Polygon,
  Polyline,
  TileLayer,
  Tooltip,
  useMap,
} from 'react-leaflet'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import {
  SIM_FAULT_DEFAULTS,
  clearSimulated,
  commandVehicle,
  getFleet,
  injectFaults,
  resetFaults,
  launchSurvey,
  listFlightMissions,
  listLands,
  planSurvey,
  spawnSimulated,
} from '../api'
import Icon from '../components/Icon'
import type { FleetState, FlightMission, Land, SimFaults, SurveyPlan, Vehicle, VehiclePhase } from '../api'
import { useSearchParams } from 'react-router-dom'
import { PageHeader } from '../components/Layout'

const ESRI_URL =
  'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'
const ESRI_ATTR = 'Imagery © Esri, Maxar, Earthstar Geographics'

// Distinct on satellite imagery, in light and dark UI.
// Okabe-Ito: colour-blind safe and readable on satellite imagery (stitch-brief 0b).
const COLORS = ['#E69F00', '#56B4E9', '#009E73', '#F0E442', '#0072B2', '#D55E00', '#CC79A7', '#F5F5F0']

const PHASE_STYLE: Record<VehiclePhase, string> = {
  offline: 'pill-danger',
  initialising: 'pill-warn',
  ready: 'pill-green',
  blocked: 'pill-danger',
  'taking off': 'pill-green',
  surveying: 'pill-green',
  flying: 'pill-green',
  returning: 'pill-warn',
  landing: 'pill-warn',
  error: 'pill-danger',
}

const FLYING: VehiclePhase[] = ['taking off', 'surveying', 'flying', 'returning', 'landing']

function fmtDuration(s: number) {
  const m = Math.round(s / 60)
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`
}

function ringLatLngs(land: Land): [number, number][] {
  return (land.boundary?.coordinates?.[0] ?? []).map((p) => [p[1], p[0]] as [number, number])
}

const PHASE_LABEL: Partial<Record<VehiclePhase, string>> = { blocked: 'pre-arm failed' }

function droneIcon(color: string, heading: number, label: string, flying: boolean) {
  return L.divIcon({
    className: '',
    iconSize: [34, 34],
    iconAnchor: [17, 17],
    html: `<div style="position:relative;width:34px;height:34px">
      <svg viewBox="0 0 34 34" width="34" height="34" style="transform:rotate(${heading}deg);filter:drop-shadow(0 1px 2px rgba(0,0,0,.6))">
        <circle cx="17" cy="17" r="11" fill="${color}" fill-opacity="${flying ? 0.95 : 0.55}" stroke="#fff" stroke-width="2"/>
        <path d="M17 6 L22 19 L17 16 L12 19 Z" fill="#fff"/>
      </svg>
      <span style="display:${flying ? 'block' : 'none'};position:absolute;top:33px;left:50%;transform:translateX(-50%);white-space:nowrap;font:600 11px system-ui;color:#fff;text-shadow:0 1px 3px #000">${label}</span>
    </div>`,
  })
}

function FitTo({ land }: { land: Land | null }) {
  const map = useMap()
  useEffect(() => {
    if (!land) return
    const ring = ringLatLngs(land)
    if (ring.length) map.fitBounds(L.latLngBounds(ring).pad(0.08))
    else if (land.latitude != null && land.longitude != null) map.setView([land.latitude, land.longitude], 16)
  }, [land, map])
  return null
}

export default function Fleet() {
  const [lands, setLands] = useState<Land[]>([])
  const [landId, setLandId] = useState('')
  const [fleet, setFleet] = useState<FleetState | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const [params, setParams] = useSearchParams()
  const tab: 'mission' | 'sim' = params.get('tab') === 'sim' ? 'sim' : 'mission'
  const setTab = (t: 'mission' | 'sim') => setParams(t === 'sim' ? { tab: 'sim' } : {}, { replace: true })

  // simulation
  const [simCount, setSimCount] = useState(4)
  const [speedup, setSpeedup] = useState(1)

  // survey
  const [altitude, setAltitude] = useState(60)
  const [sideOverlap, setSideOverlap] = useState(70)
  const [frontOverlap, setFrontOverlap] = useState(80)
  const [speed, setSpeed] = useState(8)
  const [selected, setSelected] = useState<string[]>([])
  const [preview, setPreview] = useState<SurveyPlan | null>(null)
  const [mission, setMission] = useState<FlightMission | null>(null)

  const land = useMemo(() => lands.find((l) => l.id === landId) ?? null, [lands, landId])
  const vehicles = useMemo(() => fleet?.vehicles ?? [], [fleet])
  const colorOf = useMemo(() => {
    const m: Record<string, string> = {}
    vehicles.forEach((v, i) => (m[v.id] = COLORS[i % COLORS.length]))
    return m
  }, [vehicles])

  useEffect(() => {
    listLands()
      .then((ls) => {
        const withBoundary = ls.filter((l) => l.boundary)
        setLands(withBoundary)
        if (withBoundary[0]) setLandId(withBoundary[0].id)
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : 'Failed to load lands'))
  }, [])

  // Live telemetry: 1 Hz, never two requests in flight.
  const inFlight = useRef(false)
  useEffect(() => {
    const tick = () => {
      if (inFlight.current || document.hidden) return
      inFlight.current = true
      getFleet()
        .then(setFleet)
        .catch(() => undefined)
        .finally(() => (inFlight.current = false))
    }
    tick()
    const id = window.setInterval(tick, 1000)
    return () => window.clearInterval(id)
  }, [])

  // Latest flight over this land (its planned routes stay on the map).
  useEffect(() => {
    setPreview(null)
    setMission(null)
    if (landId) listFlightMissions(landId).then((ms) => setMission(ms[0] ?? null)).catch(() => undefined)
  }, [landId])

  // Drop selections of drones that disappeared.
  useEffect(() => {
    setSelected((sel) => sel.filter((id) => vehicles.some((v) => v.id === id)))
  }, [vehicles])

  const ready = vehicles.filter((v) => v.phase === 'ready')
  const survey = useCallback(
    () => ({
      land: landId,
      altitude_m: altitude,
      side_overlap: sideOverlap / 100,
      front_overlap: frontOverlap / 100,
      speed_ms: speed,
    }),
    [landId, altitude, sideOverlap, frontOverlap, speed],
  )

  // Re-plan the preview whenever a parameter changes.
  useEffect(() => {
    if (!landId) return
    const drones = Math.max(1, selected.length)
    const t = window.setTimeout(() => {
      planSurvey({ ...survey(), drones })
        .then(setPreview)
        .catch((e: unknown) => setError(e instanceof Error ? e.message : 'Planning failed'))
    }, 250)
    return () => window.clearTimeout(t)
  }, [survey, selected.length, landId])

  const run = async (fn: () => Promise<unknown>, ok?: string) => {
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      await fn()
      if (ok) setNotice(ok)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Something went wrong')
    } finally {
      setBusy(false)
    }
  }

  const launch = () =>
    run(async () => {
      const m = await launchSurvey({ ...survey(), vehicles: selected })
      setMission(m)
      setPreview(null)
      setSelected([])
    }, 'Survey sent. Each drone takes off as soon as it is ready.')

  const missionVehicles = new Set(mission?.vehicles ?? [])
  // Planned lines on the map: the preview while choosing drones, else the last flight sent.
  const showPreview = selected.length > 0 || !mission
  const stats = preview?.stats

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Operations"
        title="Fleet"
        description="Plan a survey over a field and fly it with several drones in parallel. Simulated drones run the real ArduPilot firmware, so the same flights and failsafes work with real drones."
      />

      {fleet && !fleet.enabled && (
        <div className="panel p-4 text-sm" style={{ color: 'var(--warn)' }}>
          The fleet service is not enabled on this server (FLEET_REDIS_URL is not set).
        </div>
      )}
      {error && <p className="alert alert-danger"><Icon name="alert" size={14} /> {error}</p>}
      {notice && <p className="alert" style={{ color: 'var(--on-green-dim)', background: 'var(--green-dim)' }}><Icon name="check" size={14} /> {notice}</p>}

      <div className="grid gap-5 lg:grid-cols-[360px_1fr]">
        {/* ------------------------------------------------ controls */}
        <div className="space-y-4">
          <div className="panel space-y-2 p-4">
            <label className="field-label" htmlFor="land">
              Field
            </label>
            <select id="land" className="input" value={landId} onChange={(e) => setLandId(e.target.value)}>
              {lands.length === 0 && <option value="">No field with a boundary yet</option>}
              {lands.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.name} · {l.farmer_name} {l.area_hectares ? `· ${l.area_hectares.toFixed(1)} ha` : ''}
                </option>
              ))}
            </select>
          </div>

          <div className="tabs" role="tablist">
            <button type="button" role="tab" className="tab flex items-center gap-1.5" data-active={tab === 'mission'}
              aria-selected={tab === 'mission'} onClick={() => setTab('mission')}>
              <Icon name="route" size={14} /> Mission
            </button>
            <button type="button" role="tab" className="tab flex items-center gap-1.5" data-active={tab === 'sim'}
              aria-selected={tab === 'sim'} onClick={() => setTab('sim')}>
              <Icon name="drone" size={14} /> Simulation
              {vehicles.some((v) => v.kind === 'sim') && (
                <span className="num text-[11px]" style={{ color: 'var(--faint)' }}>{vehicles.filter((v) => v.kind === 'sim').length}</span>
              )}
            </button>
          </div>

          {tab === 'sim' && (
            <>
          <div className="panel space-y-3 p-4">
              <div className="flex items-center justify-between">
                <p className="text-sm font-semibold" style={{ color: 'var(--text)' }}>
                  Simulated drones
                </p>
                <span className="text-xs" style={{ color: 'var(--faint)' }}>
                  {fleet?.sim_pods.length
                    ? `${fleet.sim_pods.reduce((a, p) => a + p.used, 0)}/${fleet.sim_pods.reduce((a, p) => a + p.capacity, 0)} slots · ${fleet.sim_pods.length} airfield${fleet.sim_pods.length > 1 ? 's' : ''}`
                    : 'airfield not running'}
                </span>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="field-label" htmlFor="simCount">
                    Drones
                  </label>
                  <input id="simCount" type="number" min={1} max={50} className="input" value={simCount}
                    onChange={(e) => setSimCount(Number(e.target.value))} />
                </div>
                <div>
                  <label className="field-label" htmlFor="speedup">
                    Sim speed
                  </label>
                  <select id="speedup" className="input" value={speedup} onChange={(e) => setSpeedup(Number(e.target.value))}>
                    <option value={1}>Real time</option>
                    <option value={2}>2×</option>
                    <option value={5}>5×</option>
                  </select>
                </div>
              </div>
              <div className="flex gap-2">
                <button type="button" className="btn-primary flex-1" disabled={busy || !landId}
                  onClick={() => run(() => spawnSimulated(landId, simCount, speedup),
                    `Starting ${simCount} drone${simCount > 1 ? 's' : ''} next to the field. GPS lock takes about 40 s.`)}>
                  Spawn at this field
                </button>
                <button type="button" className="btn-ghost" disabled={busy}
                  onClick={() => run(clearSimulated, 'Simulated drones removed.')}>
                  Clear
                </button>
              </div>
            </div>
              <ScenarioPanel vehicles={vehicles.filter((v) => v.kind === 'sim')} colorOf={colorOf} busy={busy} run={run} />
            </>
          )}

          {tab === 'mission' && (
          <div className="panel space-y-3 p-4">
            <p className="text-sm font-semibold" style={{ color: 'var(--text)' }}>
              Survey mission
            </p>
            <Slider label="Altitude" unit="m" min={20} max={120} value={altitude} onChange={setAltitude} />
            <Slider label="Side overlap" unit="%" min={50} max={85} value={sideOverlap} onChange={setSideOverlap} />
            <Slider label="Front overlap" unit="%" min={60} max={90} value={frontOverlap} onChange={setFrontOverlap} />
            <Slider label="Speed" unit="m/s" min={4} max={12} value={speed} onChange={setSpeed} />

            {stats && (
              <div className="grid grid-cols-3 gap-2 text-center">
                <Stat label="Area" value={`${stats.area_ha} ha`} />
                <Stat label="Resolution" value={`${stats.gsd_cm} cm/px`} />
                <Stat label="Photos" value={String(stats.photos)} />
                <Stat label="Lines" value={`${stats.lines} × ${stats.line_spacing_m} m`} />
                <Stat label="Drones" value={String(stats.drones)} />
                <Stat label="Duration" value={fmtDuration(stats.duration_s)} />
              </div>
            )}
            {stats && preview?.routes.some((r) => r.exceeds_endurance) && (
              <p className="text-xs" style={{ color: 'var(--warn)' }}>
                A route is longer than one battery ({fmtDuration(stats.endurance_s)}).
                {stats.min_drones ? ` Use at least ${stats.min_drones} drones.` : ' Raise the altitude or lower the overlap.'}
              </p>
            )}

            <div>
              <div className="mb-1 flex items-center justify-between">
                <span className="field-label">Drones to fly</span>
                <button type="button" className="text-xs underline" style={{ color: 'var(--green-hi)' }}
                  onClick={() => setSelected(ready.map((v) => v.id))}>
                  all ready ({ready.length})
                </button>
              </div>
              <div className="flex flex-wrap gap-2">
                {vehicles.length === 0 && (
                  <span className="text-xs" style={{ color: 'var(--faint)' }}>No drone connected.</span>
                )}
                {vehicles.map((v) => {
                  const on = selected.includes(v.id)
                  return (
                    <button key={v.id} type="button" disabled={v.phase !== 'ready'}
                      onClick={() => setSelected((s) => (on ? s.filter((x) => x !== v.id) : [...s, v.id]))}
                      className="pill"
                      style={{
                        opacity: v.phase === 'ready' ? 1 : 0.45,
                        borderColor: on ? colorOf[v.id] : undefined,
                        background: on ? `${colorOf[v.id]}33` : undefined,
                        color: 'var(--text)',
                      }}>
                      <span style={{ color: colorOf[v.id] }}>●</span> {v.label}
                    </button>
                  )
                })}
              </div>
            </div>
            <button type="button" className="btn-primary w-full" disabled={busy || selected.length === 0 || !landId}
              onClick={launch}>
              {selected.length ? `Launch survey with ${selected.length} drone${selected.length === 1 ? '' : 's'}` : 'Select drones to launch'}
            </button>
          </div>
          )}
        </div>

        {/* ------------------------------------------------ map + drones */}
        <div className="space-y-4">
          <div className="panel overflow-hidden" style={{ height: 'min(68vh, 640px)' }}>
            <MapContainer center={[28, 2]} zoom={5} style={{ height: '100%', width: '100%' }}>
              <TileLayer url={ESRI_URL} attribution={ESRI_ATTR} maxZoom={20} maxNativeZoom={19} />
              <FitTo land={land} />
              {land && (
                <Polygon positions={ringLatLngs(land)}
                  pathOptions={{ color: '#ffffff', weight: 2, fillOpacity: 0.08, dashArray: '4 4' }} />
              )}
              {/* preview: planned lines for the selected drones */}
              {showPreview && preview?.routes.map((r, i) => (
                <Polyline key={`p${i}`} positions={r.waypoints}
                  pathOptions={{ color: selected[i] ? colorOf[selected[i]] : COLORS[i % COLORS.length], weight: 2, opacity: 0.8, dashArray: '6 6' }} />
              ))}
              {/* last mission: what each drone was sent */}
              {!showPreview && mission?.routes.map((r, i) => (
                <Polyline key={`m${i}`} positions={r.waypoints}
                  pathOptions={{ color: colorOf[mission.vehicles[i]] ?? '#ffffff', weight: 1.5, opacity: 0.6, dashArray: '3 6' }} />
              ))}
              {vehicles.map((v) => (
                <Polyline key={`t${v.id}`} positions={v.trail} pathOptions={{ color: colorOf[v.id], weight: 3, opacity: 0.95 }} />
              ))}
              {vehicles.flatMap((v) =>
                v.photo_points.map((p, i) => (
                  <CircleMarker key={`ph${v.id}${i}`} center={p} radius={2.5}
                    pathOptions={{ color: '#fff', weight: 1, fillColor: colorOf[v.id], fillOpacity: 1 }} />
                )),
              )}
              {vehicles.filter((v) => v.lat != null && v.lon != null).map((v) => (
                <Marker key={v.id} position={[v.lat as number, v.lon as number]}
                  icon={droneIcon(colorOf[v.id], v.heading_deg ?? 0, v.label, FLYING.includes(v.phase))}>
                  <Tooltip direction="top" offset={[0, -14]}>
                    {v.label}: {v.phase}, {v.alt_m ?? 0} m, {v.groundspeed_ms ?? 0} m/s
                  </Tooltip>
                </Marker>
              ))}
            </MapContainer>
          </div>

          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {vehicles.map((v) => (
              <VehicleCard key={v.id} v={v} color={colorOf[v.id]} inMission={missionVehicles.has(v.id)}
                onCommand={(type) => run(() => commandVehicle(v.id, type))} />
            ))}
          </div>

          <FlightLog vehicles={vehicles} colorOf={colorOf} />
        </div>
      </div>
    </div>
  )
}

function Slider(props: { label: string; unit: string; min: number; max: number; value: number; onChange: (n: number) => void }) {
  return (
    <div>
      <div className="flex justify-between text-xs" style={{ color: 'var(--muted)' }}>
        <span>{props.label}</span>
        <span style={{ color: 'var(--text)' }}>
          {props.value} {props.unit}
        </span>
      </div>
      <input type="range" className="w-full" style={{ accentColor: 'var(--green)' }} min={props.min} max={props.max} value={props.value}
        aria-label={props.label} onChange={(e) => props.onChange(Number(e.target.value))} />
    </div>
  )
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="px-2 py-1.5" style={{ background: 'var(--inset)', border: '1px solid var(--border)', borderRadius: 2 }}>
      <p className="text-[10px] uppercase tracking-wide" style={{ color: 'var(--faint)' }}>
        {label}
      </p>
      <p className="text-sm font-semibold" style={{ color: 'var(--text)' }}>
        {value}
      </p>
    </div>
  )
}

function VehicleCard({ v, color, inMission, onCommand }: {
  v: Vehicle; color: string; inMission: boolean; onCommand: (t: 'rtl' | 'land') => void
}) {
  const progress = v.mission_count ? Math.round((100 * (v.mission_seq ?? 0)) / Math.max(1, v.mission_count - 1)) : 0
  const battery = v.battery_pct ?? null
  return (
    <div className="panel space-y-2 p-3" style={{ borderLeft: `3px solid ${color}` }}>
      <div className="flex items-center justify-between gap-2">
        <p className="truncate text-sm font-semibold" style={{ color: 'var(--text)' }}>
          {v.label}
          <span className="ml-2 text-[10px] font-normal uppercase" style={{ color: 'var(--faint)' }}>
            {v.kind === 'sim' ? 'sim' : 'real'}
          </span>
        </p>
        <span className={`pill ${PHASE_STYLE[v.phase] ?? ''}`}>
          {v.pending_mission ? 'waiting to arm' : (PHASE_LABEL[v.phase] ?? v.phase)}
        </span>
      </div>
      <div className="grid grid-cols-4 gap-1 text-xs" style={{ color: 'var(--muted)' }}>
        <span>{v.alt_m ?? '–'} m</span>
        <span>{v.groundspeed_ms ?? '–'} m/s</span>
        <span>{v.satellites ?? 0} sats</span>
        <span className="flex items-center gap-1" title="Photos taken">{v.photos ?? 0} <Icon name="camera" size={12} /></span>
      </div>
      <FaultBadges faults={v.faults} />
      {battery != null && (
        <div className="flex items-center gap-2 text-xs" style={{ color: 'var(--muted)' }}>
          <span className="w-24 shrink-0 whitespace-nowrap">Battery {battery}%</span>
          <div className="h-1.5 flex-1 rounded" style={{ background: 'var(--bg)' }}>
            <div className="h-1.5 rounded" style={{
              width: `${battery}%`,
              background: battery > 40 ? 'var(--green)' : battery > 20 ? 'var(--warn)' : 'var(--danger)',
            }} />
          </div>
        </div>
      )}
      {inMission && v.armed && (
        <div className="flex items-center gap-2 text-xs" style={{ color: 'var(--muted)' }}>
          <span className="w-24 shrink-0 whitespace-nowrap">Mission {progress}%</span>
          <div className="h-1.5 flex-1 rounded" style={{ background: 'var(--bg)' }}>
            <div className="h-1.5 rounded" style={{ width: `${progress}%`, background: color }} />
          </div>
        </div>
      )}
      {(() => {
        const note = v.error || (v.phase === 'blocked' ? v.prearm_reason : '') || v.last_text
        const bad = Boolean(v.error) || v.phase === 'blocked'
        return note ? (
          <p className="truncate text-xs" style={{ color: bad ? 'var(--danger)' : 'var(--faint)' }} title={note}>
            {note}
          </p>
        ) : null
      })()}
      {v.armed && (
        <div className="flex gap-2">
          <button type="button" className="btn-ghost flex-1 text-xs" onClick={() => onCommand('rtl')}>
            Return home
          </button>
          <button type="button" className="btn-ghost flex-1 text-xs" onClick={() => onCommand('land')}>
            Land now
          </button>
        </div>
      )}
    </div>
  )
}

// ------------------------------------------------------------------ simulation scenarios

const COMPASS = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW']
const compass = (deg: number) => COMPASS[Math.round(deg / 45) % 8]

type Choice = { key: keyof SimFaults; label: string; options: { value: string; label: string }[]; effect: string }
const CHOICES: Choice[] = [
  { key: 'gps', label: 'GPS', options: [{ value: 'ok', label: 'OK' }, { value: 'weak', label: 'Weak (5 sats)' }, { value: 'lost', label: 'Lost' }],
    effect: 'Lost: the EKF failsafe lands the drone where it is. Weak: pre-arm may refuse and the position wanders.' },
  { key: 'radio', label: 'Radio link', options: [{ value: 'ok', label: 'OK' }, { value: 'lost', label: 'Lost' }],
    effect: 'Radio failsafe: the drone returns home and lands.' },
  { key: 'battery', label: 'Battery', options: [{ value: 'ok', label: 'OK' }, { value: 'low', label: 'Low' }, { value: 'critical', label: 'Critical' }],
    effect: 'Low: the battery failsafe brings the drone home. Critical: it lands immediately, wherever it is.' },
  { key: 'compass', label: 'Compass', options: [{ value: 'ok', label: 'OK' }, { value: 'failed', label: 'Failed' }],
    effect: 'Pre-arm refuses to arm. In flight, watch the log for EKF and compass warnings.' },
  { key: 'motor', label: 'Motor 1', options: [{ value: 'ok', label: 'OK' }, { value: 'failed', label: 'Failed' }],
    effect: 'One motor stops. A quadcopter cannot stay up: expect a crash. Use it to rehearse the incident procedure.' },
]

const FAULT_LABEL: Record<string, (v: string | number) => string | null> = {
  wind_speed: (v) => (Number(v) > 0 ? `wind ${v} m/s` : null),
  gusts: (v) => (Number(v) > 0 ? `gusts ${v} m/s` : null),
  gps: (v) => (v === 'ok' ? null : `GPS ${v}`),
  radio: (v) => (v === 'ok' ? null : 'radio lost'),
  battery: (v) => (v === 'ok' ? null : `battery ${v}`),
  compass: (v) => (v === 'ok' ? null : 'compass failed'),
  motor: (v) => (v === 'ok' ? null : 'motor failed'),
}

function FaultBadges({ faults }: { faults?: Partial<SimFaults> }) {
  const labels = Object.entries(faults ?? {})
    .map(([k, v]) => FAULT_LABEL[k]?.(v as string | number) ?? null)
    .filter(Boolean)
  if (!labels.length) return null
  return (
    <div className="flex flex-wrap gap-1">
      {labels.map((l) => <span key={l} className="pill pill-warn">{l}</span>)}
    </div>
  )
}

function ScenarioPanel({ vehicles, colorOf, busy, run }: {
  vehicles: Vehicle[]
  colorOf: Record<string, string>
  busy: boolean
  run: (fn: () => Promise<unknown>, ok?: string) => Promise<void>
}) {
  const [targets, setTargets] = useState<string[]>([]) // empty = every simulated drone
  const chosen = targets.filter((t) => vehicles.some((v) => v.id === t))
  const scope = chosen.length ? chosen : undefined
  const reference = vehicles.find((v) => (scope ? scope.includes(v.id) : true))
  const current: SimFaults = { ...SIM_FAULT_DEFAULTS, ...(reference?.faults ?? {}) }

  const [wind, setWind] = useState({ speed: current.wind_speed, dir: current.wind_dir, gusts: current.gusts })
  const who = scope ? `${scope.length} drone${scope.length > 1 ? 's' : ''}` : 'every simulated drone'

  if (vehicles.length === 0) {
    return (
      <div className="panel p-4 text-[13px]" style={{ color: 'var(--muted)' }}>
        Spawn simulated drones above, then rehearse wind, GPS loss, radio loss, a failing battery or a motor
        failure here. The drones react with ArduPilot's real failsafes.
      </div>
    )
  }

  return (
    <div className="panel">
      <div className="flex items-center justify-between px-4 py-2.5" style={{ borderBottom: '1px solid var(--border)' }}>
        <p className="text-[13.5px] font-semibold">Scenario</p>
        <button type="button" className="btn-ghost h-6! px-2! text-[12px]!" disabled={busy}
          onClick={() => run(() => resetFaults(scope), `All faults cleared on ${who}.`)}>
          Reset all
        </button>
      </div>

      <div className="space-y-4 p-4">
        <div>
          <p className="field-label mb-1.5">Apply to</p>
          <div className="flex flex-wrap gap-1.5">
            <button type="button" className="pill" onClick={() => setTargets([])}
              style={!chosen.length ? { background: 'var(--select-dim)', color: 'var(--on-select-dim)', borderColor: 'var(--select)' } : undefined}>
              All simulated
            </button>
            {vehicles.map((v) => {
              const on = chosen.includes(v.id)
              return (
                <button key={v.id} type="button" className="pill"
                  onClick={() => setTargets((t) => (on ? t.filter((x) => x !== v.id) : [...t.filter((x) => vehicles.some((w) => w.id === x)), v.id]))}
                  style={on ? { background: 'var(--select-dim)', color: 'var(--on-select-dim)', borderColor: 'var(--select)' } : undefined}>
                  <span style={{ color: colorOf[v.id] }}>●</span> {v.label}
                </button>
              )
            })}
          </div>
        </div>

        <fieldset className="space-y-2">
          <legend className="field-label mb-1">Wind</legend>
          <Slider label="Speed" unit="m/s" min={0} max={15} value={wind.speed} onChange={(n) => setWind((w) => ({ ...w, speed: n }))} />
          <Slider label={`From ${compass(wind.dir)}`} unit="°" min={0} max={359} value={wind.dir} onChange={(n) => setWind((w) => ({ ...w, dir: n }))} />
          <Slider label="Gusts" unit="m/s" min={0} max={5} value={wind.gusts} onChange={(n) => setWind((w) => ({ ...w, gusts: n }))} />
          <button type="button" className="btn-ghost w-full" disabled={busy}
            onClick={() => run(() => injectFaults({ wind_speed: wind.speed, wind_dir: wind.dir, gusts: wind.gusts }, scope),
              `Wind ${wind.speed} m/s from ${compass(wind.dir)} on ${who}.`)}>
            Apply wind
          </button>
        </fieldset>

        <div className="space-y-3">
          <p className="field-label">Failures</p>
          {CHOICES.map((c) => (
            <div key={c.key}>
              <div className="flex items-center justify-between gap-2">
                <span className="text-[12.5px]">{c.label}</span>
                <div className="flex" role="radiogroup" aria-label={c.label}>
                  {c.options.map((o, i) => {
                    const on = String(current[c.key]) === o.value
                    const bad = o.value !== 'ok'
                    return (
                      <button key={o.value} type="button" role="radio" aria-checked={on} disabled={busy}
                        onClick={() => run(() => injectFaults({ [c.key]: o.value } as Partial<SimFaults>, scope),
                          `${c.label}: ${o.label.toLowerCase()} on ${who}.`)}
                        className="h-6 px-2 text-[11.5px]"
                        style={{
                          border: '1px solid var(--border-strong)',
                          marginLeft: i ? -1 : 0,
                          borderRadius: i === 0 ? '2px 0 0 2px' : i === c.options.length - 1 ? '0 2px 2px 0' : 0,
                          background: on ? (bad ? 'var(--warn-dim)' : 'var(--green-dim)') : 'var(--panel)',
                          color: on ? (bad ? 'var(--on-warn-dim)' : 'var(--on-green-dim)') : 'var(--muted)',
                          fontWeight: on ? 600 : 400,
                        }}>
                        {o.label}
                      </button>
                    )
                  })}
                </div>
              </div>
              <p className="mt-0.5 text-[11.5px]" style={{ color: 'var(--faint)' }}>{c.effect}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

// ------------------------------------------------------------------ flight log

const CLOCK = new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
const ALARM = /fail|error|crash|lost|low|critical|prearm|bad|ekf|emergency/i

function FlightLog({ vehicles, colorOf }: { vehicles: Vehicle[]; colorOf: Record<string, string> }) {
  const lines = vehicles
    .flatMap((v) => (v.messages ?? []).map(([t, text]) => ({ t, text, v })))
    .sort((a, b) => b.t - a.t)
    .slice(0, 60)
  return (
    <section className="panel">
      <header className="flex items-center justify-between px-4 py-2" style={{ borderBottom: '1px solid var(--border)' }}>
        <p className="eyebrow">Flight log</p>
        <span className="text-[11.5px]" style={{ color: 'var(--faint)' }}>Messages from the autopilots, newest first</span>
      </header>
      {lines.length === 0 ? (
        <p className="px-4 py-3 text-[13px]" style={{ color: 'var(--muted)' }}>No message yet.</p>
      ) : (
        <ol className="mono max-h-56 overflow-y-auto py-1 text-[11.5px]">
          {lines.map((l, i) => (
            <li key={`${l.v.id}${l.t}${i}`} className="flex gap-3 px-4 py-0.5" style={ALARM.test(l.text) ? { color: 'var(--warn)' } : undefined}>
              <span style={{ color: 'var(--faint)' }}>{CLOCK.format(new Date(l.t * 1000))}</span>
              <span className="w-16 shrink-0 truncate" style={{ color: 'var(--muted)' }}>
                <span style={{ color: colorOf[l.v.id] }}>●</span> {l.v.label}
              </span>
              <span className="min-w-0 flex-1 break-words">{l.text}</span>
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}
