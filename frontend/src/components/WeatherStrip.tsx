import { useCallback, useEffect, useState } from 'react'
import { getLiveWeather } from '../api'
import type { LiveWeather } from '../api'
import Icon from './Icon'
import type { IconName } from './Icon'

/** Icon for a WMO weather code (Open-Meteo standard). */
function wmo(code: number | null): IconName {
  if (code == null) return 'thermo'
  if (code <= 1) return 'sun'
  if (code <= 3) return 'cloud'
  if (code <= 48) return 'fog'
  if (code <= 67 || (code >= 80 && code <= 82)) return 'rain'
  if (code <= 77 || code <= 86) return 'snow'
  return 'storm'
}

const num = (n: number | null, digits = 0) => (n == null ? '—' : n.toFixed(digits))

function dayLabel(iso: string, i: number): string {
  if (i === 0) return 'Today'
  return new Date(iso).toLocaleDateString(undefined, { weekday: 'short' })
}

/** Live weather for a land: current conditions + a short daily forecast. */
export default function WeatherStrip({ landId }: { landId: string }) {
  const [data, setData] = useState<LiveWeather | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  const load = useCallback(() => {
    setLoading(true)
    setError(null)
    getLiveWeather({ landId })
      .then(setData)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : 'Weather unavailable'))
      .finally(() => setLoading(false))
  }, [landId])

  useEffect(() => {
    load()
  }, [load])

  const cur = data?.current

  return (
    <div className="panel flex flex-wrap items-stretch text-[12.5px]">
      <div className="flex items-center gap-3 px-3 py-2" style={{ borderRight: '1px solid var(--border)' }}>
        <div>
          <p className="eyebrow">Weather now</p>
          <p className="max-w-44 truncate text-[11.5px]" style={{ color: 'var(--faint)' }}>
            {data?.location_name ?? (loading ? 'Loading…' : '—')}
          </p>
        </div>
        <button type="button" onClick={load} disabled={loading} className="btn-icon" aria-label="Refresh weather" title="Refresh">
          <Icon name="sync" size={14} className={loading ? 'animate-spin' : undefined} />
        </button>
      </div>

      {error && (
        <p className="flex items-center px-3 py-2" style={{ color: 'var(--muted)' }}>
          {error}
        </p>
      )}

      {!error && cur && (
        <div className="flex items-center gap-5 px-3 py-2" style={{ borderRight: '1px solid var(--border)' }}>
          <div className="flex items-center gap-2">
            <Icon name={wmo(cur.weather_code)} size={20} style={{ color: 'var(--muted)' }} />
            <div>
              <p className="num text-[17px] font-semibold leading-none">{num(cur.temperature_c)}°C</p>
              <p className="text-[11.5px]" style={{ color: 'var(--muted)' }}>
                {cur.condition ?? '—'}
                {cur.apparent_temperature_c != null && ` · feels ${num(cur.apparent_temperature_c)}°`}
              </p>
            </div>
          </div>
          <dl className="mono flex gap-4 text-[12px]" style={{ color: 'var(--muted)' }}>
            <div className="flex items-center gap-1" title="Humidity"><Icon name="droplet" size={13} /> {num(cur.humidity_pct)} %</div>
            <div className="flex items-center gap-1" title="Precipitation"><Icon name="rain" size={13} /> {num(cur.precipitation_mm, 1)} mm</div>
            <div className="flex items-center gap-1" title="Wind"><Icon name="wind" size={13} /> {num(cur.wind_kmh)} km/h</div>
          </dl>
        </div>
      )}

      {!error && data && data.forecast.length > 1 && (
        <ol className="flex flex-1 items-stretch">
          {data.forecast.slice(0, 5).map((d, i) => (
            <li
              key={d.date}
              className="flex min-w-[84px] flex-1 items-center gap-2 px-3 py-2"
              style={i > 0 ? { borderLeft: '1px solid var(--border)' } : undefined}
            >
              <Icon name={wmo(d.weather_code)} size={16} style={{ color: 'var(--muted)' }} />
              <div>
                <p className="text-[11.5px] font-medium" style={{ color: 'var(--muted)' }}>{dayLabel(d.date, i)}</p>
                <p className="num text-[12px]">
                  {num(d.temperature_max_c)}° <span style={{ color: 'var(--faint)' }}>/ {num(d.temperature_min_c)}°</span>
                  {d.precipitation_prob_pct != null && d.precipitation_prob_pct > 0 && (
                    <span className="ml-1.5" style={{ color: 'var(--select)' }}>{num(d.precipitation_prob_pct)} %</span>
                  )}
                </p>
              </div>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}
