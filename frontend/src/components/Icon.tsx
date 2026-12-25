/**
 * Aircrop icon set: drawn on a 16 px grid, 1.4 px strokes, square ends,
 * no fills except where a mark must read as solid. Kept in one file so the
 * set stays visually consistent; add new glyphs here, never mix in a
 * third-party icon library.
 */
import type { SVGProps } from 'react'

const P: Record<string, string> = {
  // Shell
  mark: 'M8 2 14 5.5 8 9 2 5.5Z M2 8.5 8 12 14 8.5 M2 11.5 8 15 14 11.5',
  home: 'M2.5 7.5 8 3l5.5 4.5 M4 6.5V13h8V6.5 M6.5 13V9.5h3V13',
  projects: 'M2 4h4l1.5 1.5H14V13H2Z M2 7h12',
  field: 'M3 3.5 12.5 2.5 13.5 12 3.5 13.5Z M3.2 8.5l10-1 M8 3l.6 10',
  analytics: 'M2.5 13.5h11 M4 13V8.5 M7 13V4.5 M10 13V7 M13 13V10',
  report: 'M4 2h5.5L12 4.5V14H4Z M9.5 2v2.5H12 M6 7.5h4 M6 9.5h4 M6 11.5h2.5',
  drone:
    'M6.5 6.5h3v3h-3Z M6.5 6.5 5 5 M9.5 6.5 11 5 M6.5 9.5 5 11 M9.5 9.5 11 11 M1.5 3.5a2 2 0 1 0 4 0 2 2 0 1 0-4 0Z M10.5 3.5a2 2 0 1 0 4 0 2 2 0 1 0-4 0Z M1.5 12.5a2 2 0 1 0 4 0 2 2 0 1 0-4 0Z M10.5 12.5a2 2 0 1 0 4 0 2 2 0 1 0-4 0Z',
  layers: 'M8 2.5 14 5.5 8 8.5 2 5.5Z M2 8.5 8 11.5 14 8.5 M2 11 8 14 14 11',
  users: 'M6 7.5a2.25 2.25 0 1 0 0-4.5 2.25 2.25 0 0 0 0 4.5Z M2 13.5c0-2.2 1.8-3.8 4-3.8s4 1.6 4 3.8 M10.5 3.2a2.2 2.2 0 0 1 0 4.2 M12 9.9c1.2.5 2 1.8 2 3.6',
  status: 'M1.5 8.5h3l2-5 3 9 2-4h3',
  settings:
    'M8 10.2a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.4Z M8 1.5v2 M8 12.5v2 M1.5 8h2 M12.5 8h2 M3.4 3.4l1.4 1.4 M11.2 11.2l1.4 1.4 M3.4 12.6l1.4-1.4 M11.2 4.8l1.4-1.4',
  theme: 'M8 2a6 6 0 1 0 0 12Z M8 2a6 6 0 0 1 0 12',
  search: 'M7 11.5a4.5 4.5 0 1 0 0-9 4.5 4.5 0 0 0 0 9Z M10.3 10.3 14 14',
  plus: 'M8 3v10 M3 8h10',
  bell: 'M4 11V7a4 4 0 0 1 8 0v4l1 1.5H3Z M6.5 14h3',
  logout: 'M9 2.5H3v11h6 M7 8h7 M11.5 5.5 14 8l-2.5 2.5',
  chevronDown: 'M4 6l4 4 4-4',
  chevronRight: 'M6 4l4 4-4 4',
  close: 'M4 4l8 8 M12 4l-8 8',
  menu: 'M2.5 4.5h11 M2.5 8h11 M2.5 11.5h11',
  check: 'M3 8.5 6.5 12 13 4.5',
  info: 'M8 14A6 6 0 1 0 8 2a6 6 0 0 0 0 12Z M8 7.5V11 M8 5v.5',
  alert: 'M8 14A6 6 0 1 0 8 2a6 6 0 0 0 0 12Z M8 4.5V9 M8 11v.5',
  eye: 'M1.5 8S4 3.5 8 3.5 14.5 8 14.5 8 12 12.5 8 12.5 1.5 8 1.5 8Z M8 10a2 2 0 1 0 0-4 2 2 0 0 0 0 4Z',
  eyeOff: 'M2 2l12 12 M6.2 3.8A6 6 0 0 1 8 3.5c4 0 6.5 4.5 6.5 4.5a12 12 0 0 1-1.8 2.3 M4.2 5.2A11 11 0 0 0 1.5 8S4 12.5 8 12.5a6 6 0 0 0 2.3-.5',
  upload: 'M8 11V2.5 M4.5 6 8 2.5 11.5 6 M2.5 10.5v3h11v-3',
  download: 'M8 2.5V11 M4.5 7.5 8 11l3.5-3.5 M2.5 10.5v3h11v-3',
  external: 'M9.5 2.5h4v4 M13.5 2.5 7.5 8.5 M11.5 9.5v4h-9v-9h4',
  trash: 'M2.5 4.5h11 M6 4.5V2.5h4v2 M4 4.5l.7 9h6.6l.7-9',
  // Map tools
  select: 'M3 2.5 12.5 8 8.2 9 6 13Z',
  pan: 'M8 1.5v13 M1.5 8h13 M6 3.5 8 1.5l2 2 M6 12.5l2 2 2-2 M3.5 6 1.5 8l2 2 M12.5 6l2 2-2 2',
  boundary: 'M3 4 11.5 2.5 13.5 11 4.5 13.5Z M2 3h2v2H2Z M10.5 1.5h2v2h-2Z M12.5 10h2v2h-2Z M3.5 12.5h2v2h-2Z',
  measure: 'M1.5 11 11 1.5 14.5 5 5 14.5Z M4 8.5l1.5 1.5 M6 6.5l2 2 M8 4.5l1.5 1.5',
  split: 'M3 3h10v10H3Z M9.5 2 6.5 14',
  pin: 'M8 14.5S3.5 9.8 3.5 6.5a4.5 4.5 0 0 1 9 0C12.5 9.8 8 14.5 8 14.5Z M8 8.2a1.7 1.7 0 1 0 0-3.4 1.7 1.7 0 0 0 0 3.4Z',
  calendar: 'M2.5 3.5h11v10h-11Z M2.5 6.5h11 M5.5 2v3 M10.5 2v3',
  camera: 'M2 5h3l1.2-1.8h3.6L11 5h3v8H2Z M8 11a2.2 2.2 0 1 0 0-4.4A2.2 2.2 0 0 0 8 11Z',
  health: 'M8 14V7 M8 9C8 6 5.5 4 2.5 4c0 3 2.5 5 5.5 5Z M8 7.5c0-2.5 2-4.5 5-4.5 0 2.8-2 4.5-5 4.5Z',
  orthomosaic: 'M2 2.5h5v5H2Z M9 2.5h5v5H9Z M2 8.5h5v5H2Z M9 8.5h5v5H9Z',
  route: 'M3 13V3h3v10h3V3h3v10',
  rtl: 'M2.5 8 8 3l5.5 5 M4.5 6.5V13h7V6.5 M8 13V9.5',
  land: 'M2 12.5 6.5 6l3 4 2-2.5 2.5 5',
  battery: 'M2 5h10v6H2Z M12 7h1.5v2H12 M3.5 6.5h4v3h-4Z',
  gps: 'M8 12.5a4.5 4.5 0 1 0 0-9 4.5 4.5 0 0 0 0 9Z M8 1.5v2 M8 12.5v2 M1.5 8h2 M12.5 8h2 M8 9.3a1.3 1.3 0 1 0 0-2.6 1.3 1.3 0 0 0 0 2.6Z',
  sync: 'M13 6.5A5 5 0 0 0 3.6 5 M3 9.5A5 5 0 0 0 12.4 11 M3.5 2.5V5H6 M12.5 13.5V11H10',
  // Weather
  sun: 'M8 10.8a2.8 2.8 0 1 0 0-5.6 2.8 2.8 0 0 0 0 5.6Z M8 1.5v1.5 M8 13v1.5 M1.5 8H3 M13 8h1.5 M3.4 3.4l1 1 M11.6 11.6l1 1 M3.4 12.6l1-1 M11.6 4.4l1-1',
  cloud: 'M4.5 12.5a3 3 0 0 1-.3-6 4 4 0 0 1 7.6.7 2.7 2.7 0 0 1-.3 5.3Z',
  rain: 'M4.5 10a3 3 0 0 1-.3-6 4 4 0 0 1 7.6.7 2.7 2.7 0 0 1-.3 5.3Z M5.5 12l-.8 2 M8.5 12l-.8 2 M11.5 12l-.8 2',
  snow: 'M4.5 10a3 3 0 0 1-.3-6 4 4 0 0 1 7.6.7 2.7 2.7 0 0 1-.3 5.3Z M5 12.5h.5 M8 13.5h.5 M11 12.5h.5',
  storm: 'M4.5 10a3 3 0 0 1-.3-6 4 4 0 0 1 7.6.7 2.7 2.7 0 0 1-.3 5.3Z M8.5 10.5 7 13h2l-1.5 2.5',
  fog: 'M2.5 6h11 M2.5 9h11 M4 12h8',
  wind: 'M2 6h8.5a2 2 0 1 0-2-2 M2 9.5h10.5a2 2 0 1 1-2 2 M2 13h5',
  droplet: 'M8 2s4.5 4.8 4.5 7.8a4.5 4.5 0 0 1-9 0C3.5 6.8 8 2 8 2Z',
  thermo: 'M6.5 9.5V3a1.5 1.5 0 0 1 3 0v6.5a2.8 2.8 0 1 1-3 0Z M8 6v5',
}

export type IconName = keyof typeof P

export default function Icon({
  name,
  size = 16,
  strokeWidth = 1.4,
  ...rest
}: { name: IconName; size?: number; strokeWidth?: number } & SVGProps<SVGSVGElement>) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth={strokeWidth}
      strokeLinecap="square"
      strokeLinejoin="miter"
      aria-hidden
      focusable={false}
      {...rest}
    >
      <path d={P[name]} />
    </svg>
  )
}
