// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------
export type Role = 'super_admin' | 'agronomist' | 'farmer' | 'operator'

export interface User {
  id: number
  username: string
  email: string
  first_name: string
  last_name: string
  display_name: string
  role: Role
  phone: string
  managed_by: number | null
  is_active: boolean
  date_joined: string
}

/** GeoJSON Polygon (WGS84 lon/lat). Rings are arrays of [lon, lat] pairs. */
export interface GeoPolygon {
  type: 'Polygon'
  coordinates: number[][][]
}

export interface Land {
  id: string
  name: string
  farmer: number
  farmer_name: string
  agronomist: number
  agronomist_name: string
  area_hectares: number | null
  crop_type: string
  location_name: string
  latitude: number | null
  longitude: number | null
  boundary: GeoPolygon | null
  boundary_updated_at: string | null
  report_count: number
  created_at: string
}

export interface Detection {
  class_name: string
  confidence: number
}

export interface CropHealth {
  status: 'healthy' | 'stressed' | 'no_detection'
  confidence: number
  issues_detected: string[]
  healthy_regions: number
  stressed_regions: number
}

export interface AnalysisReport {
  summary: string
  recommendations: string[]
  detections: Detection[]
  source: 'yolo' | 'dummy' | 'llm'
  detailed_findings?: string
  severity?: string
  confidence_note?: string
}

export interface Weather {
  date: string
  temperature_c: number | null
  temperature_min_c: number | null
  temperature_max_c: number | null
  humidity_pct: number | null
  rainfall_mm: number | null
  wind_kmh: number | null
  source: 'archive' | 'forecast'
}

export interface AnalysisImageOut {
  id: string
  image_url: string | null
  annotated_image_url: string | null
  crop_health: CropHealth | null
  detections: Detection[]
}

export interface AnalysisResult {
  id: string
  status: 'pending' | 'processing' | 'done' | 'failed'
  land?: string | null
  image_url: string | null
  annotated_image_url: string | null
  images?: AnalysisImageOut[]
  image_count?: number
  captured_at?: string | null
  latitude?: number | null
  longitude?: number | null
  location_name?: string | null
  weather?: Weather | null
  report?: AnalysisReport
  crop_health?: CropHealth
  report_pdf_url?: string | null
  error?: string
}

export interface ReportRow {
  id: string
  status: AnalysisResult['status']
  status_label: string
  land: string | null
  land_name: string | null
  crop_health: CropHealth | null
  report_pdf_url: string | null
  image_count: number
  created_at: string
}

export interface PhotoMeta {
  capturedAt?: string
  latitude?: string
  longitude?: string
  locationName?: string
}

export interface Sample {
  id: string
  image_url: string
}

export interface CurrentWeather {
  temperature_c: number | null
  apparent_temperature_c: number | null
  humidity_pct: number | null
  precipitation_mm: number | null
  wind_kmh: number | null
  weather_code: number | null
  condition: string | null
  time: string | null
}

export interface ForecastDay {
  date: string
  temperature_max_c: number | null
  temperature_min_c: number | null
  precipitation_mm: number | null
  precipitation_prob_pct: number | null
  wind_kmh: number | null
  weather_code: number | null
  condition: string | null
}

export interface LiveWeather {
  latitude: number | null
  longitude: number | null
  location_name: string | null
  current: CurrentWeather | null
  forecast: ForecastDay[]
  fetched_at: string
}

export type OrthomosaicStatus =
  | 'uploading'
  | 'queued'
  | 'running'
  | 'completed'
  | 'failed'
  | 'canceled'

export type OrthomosaicPreset = 'fast' | 'full'

export interface Orthomosaic {
  id: string
  land: string
  name: string
  preset: OrthomosaicPreset
  status: OrthomosaicStatus
  status_label: string
  progress: number
  image_count: number
  processing_time_ms: number | null
  error: string | null
  created_at: string
  /** Signed download links (completed runs only). */
  assets: { name: string; url: string }[]
  /** Orthophoto tile layer (completed runs with an orthophoto). */
  orthophoto: {
    bounds: [number, number, number, number] // west, south, east, north
    minzoom: number | null
    maxzoom: number | null
    tiles_url: string // Leaflet template with {z}/{x}/{y}
  } | null
}

interface Paginated<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

const API_BASE = import.meta.env.VITE_API_URL ?? '/api'

// ---------------------------------------------------------------------------
// Token storage + authenticated fetch (with one-shot refresh on 401)
// ---------------------------------------------------------------------------
const ACCESS_KEY = 'aircrop_access'
const REFRESH_KEY = 'aircrop_refresh'

export const tokenStore = {
  get access() {
    return localStorage.getItem(ACCESS_KEY)
  },
  get refresh() {
    return localStorage.getItem(REFRESH_KEY)
  },
  set(access: string, refresh?: string) {
    localStorage.setItem(ACCESS_KEY, access)
    if (refresh) localStorage.setItem(REFRESH_KEY, refresh)
  },
  clear() {
    localStorage.removeItem(ACCESS_KEY)
    localStorage.removeItem(REFRESH_KEY)
  },
}

async function tryRefresh(): Promise<boolean> {
  const refresh = tokenStore.refresh
  if (!refresh) return false
  const res = await fetch(`${API_BASE}/auth/refresh/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh }),
  })
  if (!res.ok) return false
  const data = (await res.json()) as { access: string }
  tokenStore.set(data.access)
  return true
}

/** fetch() wrapper that injects the Bearer token and refreshes once on 401. */
export async function authFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const withAuth = (): RequestInit => {
    const headers = new Headers(init.headers)
    const access = tokenStore.access
    if (access) headers.set('Authorization', `Bearer ${access}`)
    return { ...init, headers }
  }

  let res = await fetch(`${API_BASE}${path}`, withAuth())
  if (res.status === 401 && (await tryRefresh())) {
    res = await fetch(`${API_BASE}${path}`, withAuth())
  }
  return res
}

async function jsonOrThrow<T>(res: Response, msg: string): Promise<T> {
  if (!res.ok) {
    let detail = ''
    try {
      const body = await res.json()
      detail = body.detail || body.error || JSON.stringify(body)
    } catch {
      /* ignore */
    }
    throw new Error(detail || `${msg} (${res.status})`)
  }
  return res.json() as Promise<T>
}

/**
 * GET every page of a paginated list. DRF's `next` is an absolute URL; keep
 * only the part after the API base so it goes through authFetch. Capped so a
 * runaway list can't loop forever.
 */
async function listAll<T>(path: string, msg: string, maxPages = 50): Promise<T[]> {
  const out: T[] = []
  let next: string | null = path
  for (let i = 0; next && i < maxPages; i++) {
    const data: Paginated<T> = await jsonOrThrow<Paginated<T>>(await authFetch(next), msg)
    out.push(...data.results)
    if (!data.next) break
    const u = new URL(data.next, window.location.origin)
    const at = u.pathname.indexOf('/api/')
    next = at >= 0 ? u.pathname.slice(at + 4) + u.search : null
  }
  return out
}

// ---------------------------------------------------------------------------
// Auth
// ---------------------------------------------------------------------------
export async function login(username: string, password: string): Promise<User> {
  const res = await fetch(`${API_BASE}/auth/login/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  })
  const data = await jsonOrThrow<{ access: string; refresh: string; user: User }>(
    res,
    'Login failed',
  )
  tokenStore.set(data.access, data.refresh)
  return data.user
}

export async function fetchMe(): Promise<User> {
  const res = await authFetch('/auth/me/')
  return jsonOrThrow<User>(res, 'Not authenticated')
}

export function logout() {
  tokenStore.clear()
}

// ---------------------------------------------------------------------------
// Users
// ---------------------------------------------------------------------------
export async function listUsers(role?: Role): Promise<User[]> {
  const q = role ? `?role=${role}` : ''
  return listAll<User>(`/users/${q}`, 'Failed to load users')
}

export interface NewUser {
  username: string
  password: string
  role: Role
  first_name?: string
  last_name?: string
  email?: string
  phone?: string
}

export async function createUser(payload: NewUser): Promise<User> {
  const res = await authFetch('/users/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  return jsonOrThrow<User>(res, 'Failed to create user')
}

// ---------------------------------------------------------------------------
// Lands
// ---------------------------------------------------------------------------
export async function listLands(farmerId?: number): Promise<Land[]> {
  const q = farmerId ? `?farmer=${farmerId}` : ''
  return listAll<Land>(`/lands/${q}`, 'Failed to load lands')
}

export interface NewLand {
  name: string
  farmer: number
  area_hectares?: number | null
  crop_type?: string
  location_name?: string
  latitude?: number | null
  longitude?: number | null
}

export async function createLand(payload: NewLand): Promise<Land> {
  const res = await authFetch('/lands/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  return jsonOrThrow<Land>(res, 'Failed to create land')
}

/**
 * Save (or clear) a land's boundary polygon. The backend derives
 * area_hectares + centroid (latitude/longitude) from the geometry, so the
 * returned Land carries the freshly computed values.
 */
export async function updateLandBoundary(
  landId: string,
  boundary: GeoPolygon | null,
): Promise<Land> {
  const res = await authFetch(`/lands/${landId}/`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ boundary }),
  })
  return jsonOrThrow<Land>(res, 'Failed to save boundary')
}

// ---------------------------------------------------------------------------
// Reports (history)
// ---------------------------------------------------------------------------
export async function listReports(landId?: string): Promise<ReportRow[]> {
  const q = landId ? `?land=${landId}` : ''
  return listAll<ReportRow>(`/reports/${q}`, 'Failed to load reports')
}

// ---------------------------------------------------------------------------
// Analysis pipeline
// ---------------------------------------------------------------------------
/** Upload one or more drone images as a single survey/report. */
export async function uploadImages(
  files: File[],
  landId: string,
  meta?: PhotoMeta,
): Promise<AnalysisResult> {
  const formData = new FormData()
  for (const file of files) formData.append('images', file)
  formData.append('land', landId)
  if (meta?.capturedAt) formData.append('captured_at', meta.capturedAt)
  if (meta?.latitude) formData.append('latitude', meta.latitude)
  if (meta?.longitude) formData.append('longitude', meta.longitude)
  if (meta?.locationName) formData.append('location_name', meta.locationName)

  const res = await authFetch('/analyze/', { method: 'POST', body: formData })
  return jsonOrThrow<AnalysisResult>(res, 'Upload failed')
}

/** Convenience wrapper for a single image. */
export function uploadImage(
  file: File,
  landId: string,
  meta?: PhotoMeta,
): Promise<AnalysisResult> {
  return uploadImages([file], landId, meta)
}

export async function getAnalysisStatus(id: string): Promise<AnalysisResult> {
  const res = await authFetch(`/analyze/${id}/`)
  return jsonOrThrow<AnalysisResult>(res, 'Status check failed')
}

// ---------------------------------------------------------------------------
// Live weather (current conditions + short forecast)
// ---------------------------------------------------------------------------
export async function getLiveWeather(
  params: { landId?: string; lat?: number; lon?: number },
): Promise<LiveWeather> {
  const q = new URLSearchParams()
  if (params.landId) q.set('land', params.landId)
  if (params.lat != null) q.set('lat', String(params.lat))
  if (params.lon != null) q.set('lon', String(params.lon))
  const res = await authFetch(`/weather/?${q.toString()}`)
  return jsonOrThrow<LiveWeather>(res, 'Failed to load weather')
}

// ---------------------------------------------------------------------------
// Orthomosaics (WebODM)
// ---------------------------------------------------------------------------
export async function listOrthomosaics(
  landId: string,
): Promise<{ configured: boolean; results: Orthomosaic[] }> {
  const res = await authFetch(`/orthomosaics/?land=${landId}`)
  return jsonOrThrow(res, 'Failed to load orthomosaics')
}

export async function getOrthomosaic(id: string): Promise<Orthomosaic> {
  const res = await authFetch(`/orthomosaics/${id}/`)
  return jsonOrThrow<Orthomosaic>(res, 'Status check failed')
}

// Keep each request well under the proxy's body limit (nginx: /api/orthomosaics/).
const ORTHO_BATCH_BYTES = 80 * 1024 * 1024
const ORTHO_BATCH_FILES = 25

function batchFiles(files: File[]): File[][] {
  const batches: File[][] = []
  let current: File[] = []
  let size = 0
  for (const f of files) {
    if (current.length && (size + f.size > ORTHO_BATCH_BYTES || current.length >= ORTHO_BATCH_FILES)) {
      batches.push(current)
      current = []
      size = 0
    }
    current.push(f)
    size += f.size
  }
  if (current.length) batches.push(current)
  return batches
}

/**
 * Start a WebODM run: open the task, upload images in batches, then commit it
 * for processing. ``onUploaded`` reports how many images have been sent.
 */
export async function runOrthomosaic(
  landId: string,
  files: File[],
  preset: OrthomosaicPreset,
  onUploaded?: (sent: number, task: Orthomosaic) => void,
): Promise<Orthomosaic> {
  let res = await authFetch('/orthomosaics/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ land: landId, preset }),
  })
  let task = await jsonOrThrow<Orthomosaic>(res, 'Failed to start orthomosaic')
  onUploaded?.(0, task)

  let sent = 0
  for (const batch of batchFiles(files)) {
    const form = new FormData()
    for (const f of batch) form.append('images', f)
    res = await authFetch(`/orthomosaics/${task.id}/images/`, { method: 'POST', body: form })
    task = await jsonOrThrow<Orthomosaic>(res, 'Image upload failed')
    sent += batch.length
    onUploaded?.(sent, task)
  }

  res = await authFetch(`/orthomosaics/${task.id}/commit/`, { method: 'POST' })
  return jsonOrThrow<Orthomosaic>(res, 'Failed to start processing')
}

export async function getSamples(): Promise<Sample[]> {
  const res = await authFetch('/samples/')
  const data = await jsonOrThrow<{ samples: Sample[] }>(res, 'Failed to load samples')
  return data.samples
}

export async function sampleToFile(sample: Sample): Promise<File> {
  const res = await fetch(sample.image_url)
  if (!res.ok) throw new Error(`Failed to fetch sample image (${res.status})`)
  const blob = await res.blob()
  return new File([blob], `${sample.id}.jpg`, { type: blob.type || 'image/jpeg' })
}

/** Download a PDF through authFetch (so the Bearer token is sent) and open it. */
export async function downloadReportPdf(url: string, filename: string): Promise<void> {
  // url comes back as an absolute path like /api/analyze/<id>/report.pdf
  const path = url.startsWith(API_BASE) ? url.slice(API_BASE.length) : url.replace(/^\/api/, '')
  const res = await authFetch(path)
  if (!res.ok) throw new Error(`Download failed (${res.status})`)
  const blob = await res.blob()
  const objectUrl = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = objectUrl
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(objectUrl)
}

// ---------------------------------------------------------------------------
// Fleet (drones: real or simulated, same API)
// ---------------------------------------------------------------------------
export type VehiclePhase =
  | 'offline'
  | 'initialising'
  | 'ready'
  | 'blocked'
  | 'taking off'
  | 'surveying'
  | 'flying'
  | 'returning'
  | 'landing'
  | 'error'

export interface Vehicle {
  id: string
  label: string
  kind: 'sim' | 'real'
  phase: VehiclePhase
  connected: boolean
  ready?: boolean
  armed?: boolean
  mode?: string
  lat?: number | null
  lon?: number | null
  alt_m?: number | null
  heading_deg?: number | null
  groundspeed_ms?: number | null
  battery_pct?: number | null
  satellites?: number
  mission_id?: string | null
  mission_seq?: number
  mission_count?: number
  photos?: number
  pending_mission?: boolean
  error?: string
  last_text?: string
  messages?: [number, string][]
  faults?: Partial<SimFaults>
  prearm_reason?: string
  trail: [number, number][]
  photo_points: [number, number][]
}

export interface SimPod {
  name: string
  capacity: number
  used: number
}

export interface FleetState {
  enabled: boolean
  vehicles: Vehicle[]
  sim_pods: SimPod[]
}

export interface SurveyInput {
  land: string
  altitude_m: number
  side_overlap: number
  front_overlap: number
  speed_ms: number
}

export interface SurveyRoute {
  waypoints: [number, number][]
  length_m: number
  lines: number
  photos: number
  duration_s: number
  exceeds_endurance: boolean
}

export interface SurveyStats {
  area_ha: number
  line_spacing_m: number
  trigger_distance_m: number
  gsd_cm: number
  lines: number
  drones: number
  photos: number
  total_length_m: number
  duration_s: number
  endurance_s: number
  min_drones: number | null
}

export interface SurveyPlan {
  stats: SurveyStats
  routes: SurveyRoute[]
}

export interface FlightMission extends SurveyPlan {
  id: string
  land: string
  land_name: string
  vehicles: string[]
  created_at: string
}

async function postJson<T>(path: string, body: unknown, msg: string): Promise<T> {
  const res = await authFetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  return jsonOrThrow<T>(res, msg)
}

export async function getFleet(): Promise<FleetState> {
  return jsonOrThrow<FleetState>(await authFetch('/fleet/'), 'Failed to load the fleet')
}

export function planSurvey(input: SurveyInput & { drones: number }): Promise<SurveyPlan> {
  return postJson('/fleet/plan/', input, 'Planning failed')
}

export function launchSurvey(input: SurveyInput & { vehicles: string[] }): Promise<FlightMission> {
  return postJson('/fleet/missions/', input, 'Launch failed')
}

export async function listFlightMissions(landId: string): Promise<FlightMission[]> {
  return jsonOrThrow(await authFetch(`/fleet/missions/?land=${landId}`), 'Failed to load flights')
}

export function commandVehicle(id: string, type: 'rtl' | 'land'): Promise<unknown> {
  return postJson(`/fleet/vehicles/${encodeURIComponent(id)}/command/`, { type }, 'Command failed')
}

/** Faults injected into simulated drones (see backend api/sim_faults.py). */
export interface SimFaults {
  wind_speed: number
  wind_dir: number
  gusts: number
  gps: 'ok' | 'weak' | 'lost'
  compass: 'ok' | 'failed'
  radio: 'ok' | 'lost'
  battery: 'ok' | 'low' | 'critical'
  motor: 'ok' | 'failed'
}

export const SIM_FAULT_DEFAULTS: SimFaults = {
  wind_speed: 0, wind_dir: 180, gusts: 0, gps: 'ok', compass: 'ok', radio: 'ok', battery: 'ok', motor: 'ok',
}

export function injectFaults(faults: Partial<SimFaults>, vehicles?: string[]): Promise<unknown> {
  return postJson('/fleet/sim/faults/', { faults, vehicles }, 'Could not apply the scenario')
}

export function resetFaults(vehicles?: string[]): Promise<unknown> {
  return postJson('/fleet/sim/faults/', { reset: true, vehicles }, 'Could not reset the scenario')
}

export function spawnSimulated(land: string, count: number, speedup: number): Promise<unknown> {
  return postJson('/fleet/sim/spawn/', { land, count, speedup }, 'Could not start simulated drones')
}

export function clearSimulated(): Promise<unknown> {
  return postJson('/fleet/sim/clear/', {}, 'Could not clear the simulation')
}

// ---------------------------------------------------------------------------
// Desktop app: laptop <-> cloud sync (backend/sync). The web app in the cloud
// gets role 'hub' and shows none of this.
// ---------------------------------------------------------------------------
export interface SyncInfo {
  role: 'hub' | 'edge'
  registered?: boolean
  hub_url?: string | null
  linked_user?: string | null
}

export interface SyncStatus {
  role: 'hub' | 'edge'
  registered?: boolean
  hub_url?: string | null
  pending?: number
  files_to_send?: number
  files_to_fetch?: number
  last_sync_at?: string | null
  last_error?: string | null
  conflicts?: number
}

export async function getSyncInfo(): Promise<SyncInfo> {
  try {
    const res = await fetch(`${API_BASE}/sync/info/`)
    return res.ok ? ((await res.json()) as SyncInfo) : { role: 'hub' }
  } catch {
    return { role: 'hub' }
  }
}

/** First start of the desktop app: link this computer to the cloud account. */
export async function connectToCloud(hubUrl: string, username: string, password: string) {
  const res = await fetch(`${API_BASE}/sync/connect/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ hub_url: hubUrl, username, password }),
  })
  return jsonOrThrow<{ ok: boolean; username: string }>(res, 'Could not connect to the cloud')
}

export async function getSyncStatus(): Promise<SyncStatus> {
  return jsonOrThrow<SyncStatus>(await authFetch('/sync/status/'), 'Sync status unavailable')
}

export async function syncNow(): Promise<void> {
  await jsonOrThrow(await authFetch('/sync/run/', { method: 'POST' }), 'Sync failed')
}
