/** Shared labels and formatters (kept out of component files for fast refresh). */
import type { CropHealth } from '../api'

export const VERDICT_LABEL: Record<CropHealth['status'], string> = {
  healthy: 'Healthy',
  stressed: 'Stressed',
  no_detection: 'No detection',
}

const DATE = new Intl.DateTimeFormat('en-GB', { day: '2-digit', month: 'short', year: 'numeric' })
const DATETIME = new Intl.DateTimeFormat('en-GB', {
  day: '2-digit',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
})

export const fmtDate = (iso: string) => DATE.format(new Date(iso))
export const fmtDateTime = (iso: string) => DATETIME.format(new Date(iso))
