/** Shared verdict / status tag and date helpers for analysis rows. */
import type { CropHealth, ReportRow } from '../api'

import { VERDICT_LABEL } from './format'

const VERDICT_CLASS: Record<CropHealth['status'], string> = {
  healthy: 'pill pill-green',
  stressed: 'pill pill-warn',
  no_detection: 'pill',
}

/** Tag for one analysis: its verdict once done, otherwise its progress. */
export function VerdictTag({
  report,
}: {
  report: Pick<ReportRow, 'status' | 'crop_health'> & { status_label?: string }
}) {
  if (report.status === 'done' && report.crop_health) {
    const s = report.crop_health.status
    return <span className={VERDICT_CLASS[s]}>{VERDICT_LABEL[s]}</span>
  }
  if (report.status === 'failed') return <span className="pill pill-danger">Failed</span>
  if (report.status === 'done') return <span className="pill">Done</span>
  return (
    <span className="pill pill-select">
      <span className="dot" /> {report.status_label ?? 'Processing'}
    </span>
  )
}
