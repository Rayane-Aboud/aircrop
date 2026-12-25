import { downloadReportPdf } from '../api'
import type { AnalysisResult } from '../api'
import Icon from './Icon'
import { VerdictTag } from './Verdict'
import { fmtDateTime } from './format'

const SOURCE_LABEL: Record<string, string> = {
  yolo: 'Aircrop YOLO detector',
  llm: 'Aircrop YOLO detector + Gemini report',
  dummy: 'Placeholder (model unavailable)',
}

function Section({ n, title, children }: { n: number; title: string; children: React.ReactNode }) {
  return (
    <section className="mt-5">
      <h3 className="mb-2 text-[13.5px] font-semibold">
        <span className="num mr-1.5" style={{ color: 'var(--faint)' }}>{n}.</span>
        {title}
      </h3>
      {children}
    </section>
  )
}

/** A finished analysis laid out as a document: verdict, sections, method note. */
export default function ResultCard({ result }: { result: AnalysisResult }) {
  if (result.status !== 'done' || !result.report || !result.crop_health) return null
  const { crop_health: ch, report, weather } = result
  const images = result.images ?? []
  const totalRegions = ch.healthy_regions + ch.stressed_regions
  const stressedShare = totalRegions ? ch.stressed_regions / totalRegions : 0

  const onDownload = () => {
    if (result.report_pdf_url) {
      downloadReportPdf(result.report_pdf_url, `aircrop-report-${result.id}.pdf`).catch(() =>
        window.open(result.report_pdf_url!, '_blank'),
      )
    }
  }

  let n = 0
  return (
    <article className="text-[13px]">
      {/* Verdict block */}
      <div className="panel flex flex-wrap items-center gap-3 px-3 py-3" style={{ background: 'var(--inset)' }}>
        <VerdictTag report={{ status: 'done', crop_health: ch }} />
        <div className="min-w-0 flex-1">
          <p className="num text-[14px] font-semibold">{Math.round(ch.confidence * 100)} % confidence</p>
          <p className="text-[12px]" style={{ color: 'var(--muted)' }}>
            {ch.healthy_regions} healthy vs {ch.stressed_regions} stressed regions
            {report.severity && <> · severity <span className="capitalize">{report.severity}</span></>}
          </p>
        </div>
        <p className="mono text-right text-[11.5px]" style={{ color: 'var(--muted)' }}>
          {result.image_count ?? images.length} image{(result.image_count ?? images.length) === 1 ? '' : 's'}
          {result.captured_at && <><br />{fmtDateTime(result.captured_at)}</>}
        </p>
      </div>

      {totalRegions > 0 && (
        <div className="mt-3 flex items-center gap-3">
          <span className="text-[12px]" style={{ color: 'var(--muted)' }}>Stressed share</span>
          <div className="bar flex-1">
            <span style={{ width: `${stressedShare * 100}%`, background: 'var(--warn)' }} />
          </div>
          <span className="mono text-[12px]" style={{ color: stressedShare > 0 ? 'var(--warn)' : 'var(--muted)' }}>
            {Math.round(stressedShare * 100)} %
          </span>
        </div>
      )}

      <Section n={++n} title="Summary">
        <p className="leading-relaxed">{report.summary}</p>
        {report.detailed_findings && (
          <p className="mt-2 whitespace-pre-line leading-relaxed" style={{ color: 'var(--muted)' }}>
            {report.detailed_findings}
          </p>
        )}
      </Section>

      {report.recommendations.length > 0 && (
        <Section n={++n} title="Recommendations">
          <ol className="space-y-1.5">
            {report.recommendations.map((rec, i) => (
              <li key={rec} className="flex gap-2 leading-relaxed">
                <span className="num" style={{ color: 'var(--faint)' }}>{i + 1}.</span>
                <span>{rec}</span>
              </li>
            ))}
          </ol>
        </Section>
      )}

      {images.length > 0 && (
        <Section n={++n} title="Annotated images">
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            {images.map((im, i) => {
              const src = im.annotated_image_url ?? im.image_url ?? undefined
              return (
                <figure key={im.id} className="panel overflow-hidden">
                  <div className="relative aspect-square w-full" style={{ background: 'var(--inset)' }}>
                    {src ? (
                      <a href={src} target="_blank" rel="noreferrer">
                        <img src={src} alt={`Image ${i + 1}`} className="h-full w-full object-cover" />
                      </a>
                    ) : (
                      <div className="flex h-full items-center justify-center text-[12px]" style={{ color: 'var(--faint)' }}>
                        No preview
                      </div>
                    )}
                  </div>
                  <figcaption className="flex items-center justify-between gap-1 px-2 py-1.5 text-[11.5px]" style={{ borderTop: '1px solid var(--border)' }}>
                    <span className="mono">IMG {String(i + 1).padStart(2, '0')}</span>
                    {im.crop_health ? (
                      <VerdictTag report={{ status: 'done', crop_health: im.crop_health }} />
                    ) : (
                      <span style={{ color: 'var(--faint)' }}>—</span>
                    )}
                  </figcaption>
                </figure>
              )
            })}
          </div>
        </Section>
      )}

      {report.detections.length > 0 && (
        <Section n={++n} title="Detections">
          <div className="panel overflow-hidden">
            <table className="table">
              <thead>
                <tr>
                  <th>Class</th>
                  <th className="text-right!">Confidence</th>
                </tr>
              </thead>
              <tbody>
                {report.detections.map((d, i) => (
                  <tr key={i}>
                    <td style={{ color: /stress|disease|deficien|chlorosis/i.test(d.class_name) ? 'var(--warn)' : undefined }}>
                      {d.class_name.replace(/_/g, ' ')}
                    </td>
                    <td className="mono text-right">{Math.round(d.confidence * 100)} %</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      )}

      {(weather || result.location_name || result.latitude != null) && (
        <Section n={++n} title="Conditions at capture">
          <dl className="panel grid grid-cols-2 sm:grid-cols-3">
            {[
              ['Location', result.location_name ?? (result.latitude != null ? `${result.latitude.toFixed(4)}, ${result.longitude?.toFixed(4)}` : null)],
              ['Weather date', weather?.date],
              ['Temperature', weather?.temperature_c != null ? `${weather.temperature_c.toFixed(1)} °C` : null],
              ['Humidity', weather?.humidity_pct != null ? `${weather.humidity_pct.toFixed(0)} %` : null],
              ['Rainfall', weather?.rainfall_mm != null ? `${weather.rainfall_mm.toFixed(1)} mm` : null],
              ['Wind', weather?.wind_kmh != null ? `${weather.wind_kmh.toFixed(0)} km/h` : null],
            ]
              .filter(([, v]) => v)
              .map(([k, v]) => (
                <div key={k} className="px-3 py-2" style={{ borderBottom: '1px solid var(--border)', borderRight: '1px solid var(--border)' }}>
                  <dt className="stat-label">{k}</dt>
                  <dd className="mono mt-0.5 text-[12.5px]">{v}</dd>
                </div>
              ))}
          </dl>
        </Section>
      )}

      {report.confidence_note && (
        <p className="mt-4 text-[12px]" style={{ color: 'var(--muted)' }}>{report.confidence_note}</p>
      )}

      <footer className="mono mt-5 pt-3 text-[11.5px]" style={{ borderTop: '1px solid var(--border)', color: 'var(--faint)' }}>
        Method: {SOURCE_LABEL[report.source] ?? report.source}
        {report.source === 'dummy' && (
          <span className="ml-1" style={{ color: 'var(--warn)' }}>(verdict is not a real detection)</span>
        )}
      </footer>

      {result.report_pdf_url && (
        <button type="button" onClick={onDownload} className="btn-primary mt-4 w-full">
          <Icon name="download" size={14} /> Download PDF report
        </button>
      )}
    </article>
  )
}
