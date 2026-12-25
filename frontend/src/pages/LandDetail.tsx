import { useCallback, useEffect, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { downloadReportPdf, getAnalysisStatus, listLands, listReports } from '../api'
import type { AnalysisResult, Land, ReportRow } from '../api'
import AnalysisDrawer from '../components/AnalysisDrawer'
import LandMap from '../components/LandMap'
import OrthomosaicPanel from '../components/OrthomosaicPanel'
import UploadPanel from '../components/UploadPanel'
import WeatherStrip from '../components/WeatherStrip'
import Icon from '../components/Icon'
import type { IconName } from '../components/Icon'
import { useCrumbs } from '../components/crumbs'
import { VerdictTag } from '../components/Verdict'
import { fmtDateTime } from '../components/format'

const POLL_INTERVAL_MS = 2000

type Tab = 'analysis' | 'map' | 'orthomosaic'

const TABS: { key: Tab; label: string; icon: IconName }[] = [
  { key: 'analysis', label: 'Analyses', icon: 'health' },
  { key: 'map', label: 'Map & boundary', icon: 'boundary' },
  { key: 'orthomosaic', label: 'Orthomosaics', icon: 'orthomosaic' },
]

const PROCESSING_LABEL: Record<string, string> = {
  pending: 'Queued',
  processing: 'Processing',
  done: 'Done',
  failed: 'Failed',
}

/**
 * A single land. The analysis lifecycle lives here: UploadPanel just submits,
 * then this page polls, drives the slide-over drawer, and keeps the report
 * history live (optimistic row that settles into the canonical report).
 */
export default function LandDetail() {
  const { farmerId, landId } = useParams<{ farmerId: string; landId: string }>()
  const [land, setLand] = useState<Land | null>(null)
  const [rows, setRows] = useState<ReportRow[]>([])
  const [error, setError] = useState<string | null>(null)

  const [active, setActive] = useState<AnalysisResult | null>(null)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [tab, setTab] = useState<Tab>('analysis')
  const pollRef = useRef<number | null>(null)

  useCrumbs([
    { label: 'Projects', to: '/projects' },
    { label: land?.farmer_name ?? '…', to: `/projects/${farmerId}` },
    { label: land?.name ?? '…' },
  ])

  const loadReports = useCallback(() => {
    if (!landId) return
    listReports(landId)
      .then(setRows)
      .catch(() => setRows([]))
  }, [landId])

  useEffect(() => {
    if (!farmerId || !landId) return
    listLands(Number(farmerId))
      .then((all) => setLand(all.find((l) => l.id === landId) ?? null))
      .catch((e: unknown) => setError(e instanceof Error ? e.message : 'Failed to load land'))
    loadReports()
  }, [farmerId, landId, loadReports])

  const stopPolling = useCallback(() => {
    if (pollRef.current !== null) {
      window.clearInterval(pollRef.current)
      pollRef.current = null
    }
  }, [])

  useEffect(() => stopPolling, [stopPolling])

  // Patch a single history row in place (live status while a survey runs).
  const patchRow = useCallback((id: string, patch: Partial<ReportRow>) => {
    setRows((prev) => prev.map((r) => (r.id === id ? { ...r, ...patch } : r)))
  }, [])

  const startPolling = useCallback(
    (id: string) => {
      stopPolling()
      pollRef.current = window.setInterval(() => {
        getAnalysisStatus(id)
          .then((data) => {
            setActive(data)
            patchRow(id, {
              status: data.status,
              status_label: PROCESSING_LABEL[data.status] ?? data.status,
              crop_health: data.crop_health ?? null,
              report_pdf_url: data.report_pdf_url ?? null,
            })
            if (data.status === 'done' || data.status === 'failed') {
              stopPolling()
              if (data.status === 'done') loadReports() // reconcile with canonical data
            }
          })
          .catch(() => stopPolling())
      }, POLL_INTERVAL_MS)
    },
    [stopPolling, patchRow, loadReports],
  )

  // UploadPanel finished the POST; take over the lifecycle.
  const onStarted = useCallback(
    (initial: AnalysisResult, imageCount: number) => {
      setActive(initial)
      setDrawerOpen(true)
      const optimistic: ReportRow = {
        id: initial.id,
        status: initial.status,
        status_label: PROCESSING_LABEL[initial.status] ?? initial.status,
        land: landId ?? null,
        land_name: land?.name ?? null,
        crop_health: initial.crop_health ?? null,
        report_pdf_url: initial.report_pdf_url ?? null,
        image_count: imageCount,
        created_at: new Date().toISOString(),
      }
      setRows((prev) => [optimistic, ...prev.filter((r) => r.id !== initial.id)])
      startPolling(initial.id)
    },
    [landId, land, startPolling],
  )

  // Re-open a finished (or running) report from history.
  const openReport = useCallback((id: string) => {
    getAnalysisStatus(id)
      .then((data) => {
        setActive(data)
        setDrawerOpen(true)
        if (data.status === 'pending' || data.status === 'processing') startPolling(id)
      })
      .catch(() => { /* ignore */ })
  }, [startPolling])

  const download = (row: ReportRow) => {
    if (row.report_pdf_url) {
      downloadReportPdf(row.report_pdf_url, `aircrop-report-${row.id}.pdf`).catch(() =>
        window.open(row.report_pdf_url!, '_blank'),
      )
    }
  }

  const meta = [
    land?.crop_type,
    land?.area_hectares ? `${land.area_hectares.toFixed(1)} ha` : null,
    land?.location_name,
    land?.latitude != null && land?.longitude != null
      ? `${land.latitude.toFixed(4)}° N, ${land.longitude.toFixed(4)}° E`
      : null,
  ].filter(Boolean)

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <p className="eyebrow mb-1">Field</p>
          <h1 className="text-[18px] font-semibold leading-tight">{land?.name ?? 'Land'}</h1>
          <p className="mono mt-1 text-[12px]" style={{ color: 'var(--muted)' }}>
            {meta.length ? meta.join(' · ') : 'No details yet'}
          </p>
        </div>
        {!land?.boundary && land && (
          <button type="button" className="btn-ghost" onClick={() => setTab('map')}>
            <Icon name="boundary" size={14} /> Draw boundary
          </button>
        )}
      </div>

      {error && <p className="alert alert-danger"><Icon name="alert" size={14} /> {error}</p>}

      {landId && <WeatherStrip landId={landId} />}

      <div className="tabs" role="tablist">
        {TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            role="tab"
            aria-selected={tab === t.key}
            data-active={tab === t.key}
            onClick={() => setTab(t.key)}
            className="tab flex items-center gap-1.5"
          >
            <Icon name={t.icon} size={14} /> {t.label}
            {t.key === 'analysis' && rows.length > 0 && (
              <span className="num text-[11px]" style={{ color: 'var(--faint)' }}>{rows.length}</span>
            )}
          </button>
        ))}
      </div>

      {tab === 'orthomosaic' ? (
        land ? <OrthomosaicPanel land={land} /> : <Loading />
      ) : tab === 'map' ? (
        <section className="panel p-4">{land ? <LandMap land={land} onSaved={setLand} /> : <Loading />}</section>
      ) : (
        <section className="grid items-start gap-4 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
          <div className="panel">
            <div className="px-3 py-2" style={{ borderBottom: '1px solid var(--border)' }}>
              <p className="eyebrow">New analysis</p>
            </div>
            <div className="p-4">{landId && <UploadPanel landId={landId} onStarted={onStarted} />}</div>
          </div>

          <div className="panel">
            <div className="flex items-center justify-between px-3 py-2" style={{ borderBottom: '1px solid var(--border)' }}>
              <p className="eyebrow">Analysis history</p>
              <span className="num text-[12px]" style={{ color: 'var(--faint)' }}>{rows.length}</span>
            </div>
            {rows.length === 0 ? (
              <p className="p-4 text-[13px]" style={{ color: 'var(--muted)' }}>No analyses for this land yet.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="table">
                  <thead>
                    <tr>
                      <th>Verdict</th>
                      <th>Confidence</th>
                      <th>Images</th>
                      <th>Date</th>
                      <th className="text-right!">PDF</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((row) => {
                      const running = row.status === 'pending' || row.status === 'processing'
                      return (
                        <tr
                          key={row.id}
                          onClick={() => openReport(row.id)}
                          onKeyDown={(e) => e.key === 'Enter' && openReport(row.id)}
                          tabIndex={0}
                          className="cursor-pointer"
                        >
                          <td><VerdictTag report={row} /></td>
                          <td className="mono">{row.crop_health ? `${Math.round(row.crop_health.confidence * 100)} %` : '—'}</td>
                          <td className="mono">{row.image_count}</td>
                          <td className="mono" style={{ color: 'var(--muted)' }}>{fmtDateTime(row.created_at)}</td>
                          <td className="text-right">
                            {row.report_pdf_url ? (
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.stopPropagation()
                                  download(row)
                                }}
                                className="btn-ghost h-6! px-2! text-[12px]!"
                                aria-label="Download PDF"
                              >
                                <Icon name="download" size={12} />
                              </button>
                            ) : (
                              <span style={{ color: 'var(--faint)' }}>{running ? '…' : '—'}</span>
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
        </section>
      )}

      <AnalysisDrawer open={drawerOpen} onClose={() => setDrawerOpen(false)} result={active} />
    </div>
  )
}

function Loading() {
  return <p className="text-[13px]" style={{ color: 'var(--muted)' }}>Loading land…</p>
}
