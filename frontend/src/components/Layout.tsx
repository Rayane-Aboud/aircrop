/**
 * Application shell (stitch-brief 0a): 48 px icon rail, top bar with
 * breadcrumb + command palette, full-width work area, 24 px status bar.
 * Pages set their breadcrumb through useCrumbs() (./crumbs).
 */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { getSyncInfo, getSyncStatus, syncNow } from '../api'
import type { Role, SyncStatus } from '../api'
import { ROLE_LABEL, useAuth } from '../auth'
import { useTheme } from '../theme'
import Icon from './Icon'
import type { IconName } from './Icon'
import { CrumbContext } from './crumbs'
import type { Crumb } from './crumbs'

// ------------------------------------------------------------- navigation

interface NavItem {
  to: string
  label: string
  icon: IconName
  key?: string // single-key shortcut shown in the palette
}

const GUIDE: NavItem = { to: '/guide', label: 'Guide', icon: 'info', key: 'G' }

const NAV: Record<Role, NavItem[]> = {
  super_admin: [
    { to: '/overview', label: 'Overview', icon: 'analytics', key: 'O' },
    { to: '/team', label: 'Team', icon: 'users', key: 'U' },
    { to: '/fleet', label: 'Fleet', icon: 'drone', key: 'F' },
    { to: '/reports', label: 'All reports', icon: 'report', key: 'R' },
    GUIDE,
  ],
  agronomist: [
    { to: '/overview', label: 'Overview', icon: 'analytics', key: 'O' },
    { to: '/projects', label: 'Projects', icon: 'projects', key: 'P' },
    { to: '/fleet', label: 'Fleet', icon: 'drone', key: 'F' },
    { to: '/reports', label: 'Reports', icon: 'report', key: 'R' },
    GUIDE,
  ],
  operator: [
    { to: '/fleet', label: 'Fleet', icon: 'drone', key: 'F' },
    GUIDE,
  ],
  farmer: [{ to: '/reports', label: 'My reports', icon: 'report', key: 'R' }, GUIDE],
}

// ------------------------------------------------------------- shell

export default function Layout() {
  const { user } = useAuth()
  const location = useLocation()
  const [crumbs, setCrumbs] = useState<Crumb[] | null>(null)
  const [palette, setPalette] = useState(false)

  const navigate = useNavigate()
  const { toggle } = useTheme()
  const items = useMemo(() => (user ? NAV[user.role] : []), [user])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setPalette((p) => !p)
        return
      }
      // Single-key shortcuts, only when not typing in a field.
      const t = e.target as HTMLElement
      if (e.ctrlKey || e.metaKey || e.altKey || t.isContentEditable) return
      if (['INPUT', 'TEXTAREA', 'SELECT'].includes(t.tagName)) return
      const k = e.key.toUpperCase()
      if (k === 'T') return toggle()
      const hit = items.find((i) => i.key === k)
      if (hit) navigate(hit.to)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [items, navigate, toggle])

  if (!user) return null
  const current = items.find((i) => location.pathname.startsWith(i.to))
  const trail: Crumb[] = crumbs ?? (current ? [{ label: current.label }] : [])

  return (
    <CrumbContext.Provider value={setCrumbs}>
      <div className="flex h-screen overflow-hidden" style={{ background: 'var(--canvas)' }}>
        <Rail items={items} />
        <div className="flex min-w-0 flex-1 flex-col">
          <TopBar trail={trail} onSearch={() => setPalette(true)} />
          <main className="min-h-0 flex-1 overflow-y-auto">
            <div className="mx-auto w-full max-w-[1400px] p-4 sm:p-5">
              <Outlet />
            </div>
          </main>
          <StatusBar />
        </div>
      </div>
      {palette && <CommandPalette items={items} onClose={() => setPalette(false)} />}
    </CrumbContext.Provider>
  )
}

function Rail({ items }: { items: NavItem[] }) {
  const { theme, toggle } = useTheme()
  return (
    <nav
      className="flex w-12 flex-none flex-col items-center gap-1 py-2"
      style={{ background: 'var(--panel)', borderRight: '1px solid var(--border)' }}
      aria-label="Main"
    >
      <Link
        to="/"
        className="mb-2 flex h-8 w-8 items-center justify-center"
        style={{ background: 'var(--green-dim)', color: 'var(--on-green-dim)', borderRadius: 2 }}
        title="Aircrop"
      >
        <Icon name="mark" />
      </Link>
      {items.filter((i) => i.to !== '/guide').map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          title={item.label}
          aria-label={item.label}
          className="btn-icon h-8! w-8!"
          style={({ isActive }) =>
            isActive
              ? { background: 'var(--green-dim)', color: 'var(--on-green-dim)', boxShadow: 'inset 2px 0 0 var(--green)' }
              : undefined
          }
        >
          <Icon name={item.icon} />
        </NavLink>
      ))}
      <div className="flex-1" />
      <NavLink
        to="/guide"
        title="Guide"
        aria-label="Guide"
        className="btn-icon h-8! w-8!"
        style={({ isActive }) => (isActive ? { background: 'var(--green-dim)', color: 'var(--on-green-dim)' } : undefined)}
      >
        <Icon name="info" />
      </NavLink>
      <button
        type="button"
        onClick={toggle}
        className="btn-icon h-8! w-8!"
        title={theme === 'dark' ? 'Light theme' : 'Dark theme'}
        aria-label="Toggle colour theme"
      >
        <Icon name="theme" />
      </button>
    </nav>
  )
}

function TopBar({ trail, onSearch }: { trail: Crumb[]; onSearch: () => void }) {
  const { user, logout } = useAuth()
  const [menu, setMenu] = useState(false)
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!menu) return
    const close = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setMenu(false)
    }
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [menu])

  if (!user) return null
  return (
    <header
      className="flex h-11 flex-none items-center gap-3 px-4"
      style={{ background: 'var(--panel)', borderBottom: '1px solid var(--border)' }}
    >
      <ol className="flex min-w-0 items-center gap-1.5 text-[13px]">
        {trail.map((c, i) => {
          const last = i === trail.length - 1
          return (
            <li key={i} className="flex min-w-0 items-center gap-1.5">
              {i > 0 && <span style={{ color: 'var(--faint)' }}>/</span>}
              {c.to && !last ? (
                <Link to={c.to} className="truncate hover:underline" style={{ color: 'var(--muted)' }}>
                  {c.label}
                </Link>
              ) : (
                <span className="truncate" style={{ color: last ? 'var(--text)' : 'var(--muted)', fontWeight: last ? 500 : 400 }}>
                  {c.label}
                </span>
              )}
            </li>
          )
        })}
      </ol>

      <div className="flex-1" />

      <button
        type="button"
        onClick={onSearch}
        className="hidden h-7 w-72 items-center gap-2 px-2 text-left text-[12.5px] sm:flex"
        style={{ background: 'var(--inset)', border: '1px solid var(--border-strong)', borderRadius: 2, color: 'var(--faint)' }}
      >
        <Icon name="search" size={14} />
        <span className="flex-1">Go to…</span>
        <kbd className="mono px-1 text-[11px]" style={{ border: '1px solid var(--border)', borderRadius: 2, color: 'var(--muted)' }}>
          Ctrl K
        </kbd>
      </button>

      <div className="relative" ref={ref}>
        <button
          type="button"
          onClick={() => setMenu((m) => !m)}
          className="flex h-7 items-center gap-2 pl-1 pr-2 text-[12.5px]"
          style={{ border: '1px solid var(--border-strong)', borderRadius: 2, background: 'var(--panel)' }}
          aria-haspopup="menu"
          aria-expanded={menu}
        >
          <span
            className="flex h-5 w-5 items-center justify-center text-[11px] font-semibold"
            style={{ background: 'var(--green-dim)', color: 'var(--on-green-dim)', borderRadius: 2 }}
          >
            {user.display_name.slice(0, 1).toUpperCase()}
          </span>
          <span className="hidden max-w-40 truncate sm:inline">{user.display_name}</span>
          <Icon name="chevronDown" size={12} />
        </button>
        {menu && (
          <div
            role="menu"
            className="absolute right-0 top-8 z-50 w-56 py-1"
            style={{ background: 'var(--panel)', border: '1px solid var(--border-strong)', borderRadius: 2 }}
          >
            <div className="px-3 py-2" style={{ borderBottom: '1px solid var(--border)' }}>
              <p className="truncate text-[13px] font-medium">{user.display_name}</p>
              <p className="text-[12px]" style={{ color: 'var(--muted)' }}>
                {ROLE_LABEL[user.role]} · <span className="mono">@{user.username}</span>
              </p>
            </div>
            <button
              type="button"
              role="menuitem"
              onClick={logout}
              className="flex w-full items-center gap-2 px-3 py-1.5 text-left text-[13px] hover:bg-[var(--hover)]"
            >
              <Icon name="logout" size={14} /> Log out
            </button>
          </div>
        )}
      </div>
    </header>
  )
}

function useOnline() {
  const [online, setOnline] = useState(navigator.onLine)
  useEffect(() => {
    const on = () => setOnline(true)
    const off = () => setOnline(false)
    window.addEventListener('online', on)
    window.addEventListener('offline', off)
    return () => {
      window.removeEventListener('online', on)
      window.removeEventListener('offline', off)
    }
  }, [])
  return online
}

function ago(iso: string) {
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000)
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.round(s / 60)} min ago`
  if (s < 86400) return `${Math.round(s / 3600)} h ago`
  return `${Math.round(s / 86400)} d ago`
}

/**
 * Desktop app only: one line saying whether this computer is in step with
 * the cloud, what is still waiting, and a button to sync now.
 */
function useSyncStatus() {
  const [desktop, setDesktop] = useState(false)
  const [status, setStatus] = useState<SyncStatus | null>(null)
  const [busy, setBusy] = useState(false)
  const refresh = useCallback(() => {
    getSyncStatus().then(setStatus).catch(() => undefined)
  }, [])
  useEffect(() => {
    getSyncInfo().then((i) => setDesktop(i.role === 'edge'))
  }, [])
  useEffect(() => {
    if (!desktop) return
    refresh()
    const t = window.setInterval(refresh, 15000)
    return () => window.clearInterval(t)
  }, [desktop, refresh])
  const run = useCallback(async () => {
    setBusy(true)
    try {
      await syncNow()
    } catch {
      /* the status line shows the error */
    } finally {
      setBusy(false)
      refresh()
    }
  }, [refresh])
  return { desktop, status, busy, run }
}

function SyncIndicator({ status, busy, run }: { status: SyncStatus | null; busy: boolean; run: () => void }) {
  if (!status) return null
  const waiting = (status.pending ?? 0) + (status.files_to_send ?? 0)
  const fetching = status.files_to_fetch ?? 0
  const offline = !!status.last_error
  const colour = busy ? 'var(--select)' : offline ? 'var(--warn)' : waiting ? 'var(--muted)' : 'var(--green)'
  const label = busy
    ? 'Syncing…'
    : offline
      ? 'Not synced: cloud unreachable'
      : status.last_sync_at
        ? `Synced ${ago(status.last_sync_at)}`
        : 'Not synced yet'
  const parts = []
  if (status.pending) parts.push(`${status.pending} change${status.pending > 1 ? 's' : ''}`)
  if (status.files_to_send) parts.push(`${status.files_to_send} file${status.files_to_send > 1 ? 's' : ''}`)
  return (
    <span className="flex items-center gap-3">
      <span className="flex items-center gap-1.5" style={{ color: colour }} title={status.last_error ?? undefined}>
        <span className="dot" /> {label}
      </span>
      {waiting > 0 && <span>{parts.join(' · ')} waiting to send</span>}
      {fetching > 0 && <span>{fetching} file{fetching > 1 ? 's' : ''} to download</span>}
      {!!status.conflicts && <span style={{ color: 'var(--warn)' }}>{status.conflicts} edit conflict{status.conflicts > 1 ? 's' : ''}</span>}
      <button
        type="button"
        onClick={run}
        disabled={busy}
        className="underline-offset-2 hover:underline disabled:opacity-50"
        style={{ color: 'var(--text)' }}
      >
        Sync now
      </button>
    </span>
  )
}

function StatusBar() {
  const { user } = useAuth()
  const online = useOnline()
  const sync = useSyncStatus()
  return (
    <footer
      className="mono flex h-6 flex-none items-center gap-4 px-4 text-[11px]"
      style={{ background: 'var(--panel)', borderTop: '1px solid var(--border)', color: 'var(--muted)' }}
    >
      {sync.desktop ? (
        <SyncIndicator status={sync.status} busy={sync.busy} run={sync.run} />
      ) : (
        <>
          <span className="flex items-center gap-1.5" style={{ color: online ? 'var(--green)' : 'var(--warn)' }}>
            <span className="dot" /> {online ? 'Online' : 'Offline'}
          </span>
          <span>{window.location.host}</span>
        </>
      )}
      <div className="flex-1" />
      {user && <span>{ROLE_LABEL[user.role]}</span>}
    </footer>
  )
}

// ------------------------------------------------------------- Ctrl+K

interface Command {
  label: string
  hint: string
  icon: IconName
  run: () => void
}

function CommandPalette({ items, onClose }: { items: NavItem[]; onClose: () => void }) {
  const navigate = useNavigate()
  const { toggle } = useTheme()
  const { logout } = useAuth()
  const [q, setQ] = useState('')
  const [idx, setIdx] = useState(0)

  const commands = useMemo<Command[]>(
    () => [
      ...items.map((i) => ({ label: `Go to ${i.label}`, hint: i.key ?? '', icon: i.icon, run: () => navigate(i.to) })),
      { label: 'Toggle light / dark theme', hint: 'T', icon: 'theme', run: toggle },
      { label: 'Log out', hint: '', icon: 'logout', run: logout },
    ],
    [items, navigate, toggle, logout],
  )
  const shown = commands.filter((c) => c.label.toLowerCase().includes(q.toLowerCase()))
  const sel = Math.min(idx, Math.max(shown.length - 1, 0))

  const exec = (c?: Command) => {
    if (!c) return
    onClose()
    c.run()
  }

  return (
    <div className="fixed inset-0 z-[60] flex justify-center pt-[12vh]" style={{ background: 'rgba(25,26,24,0.35)' }} onMouseDown={onClose}>
      <div
        className="h-fit w-full max-w-lg"
        style={{ background: 'var(--panel)', border: '1px solid var(--border-strong)', borderRadius: 2 }}
        onMouseDown={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-2 px-3" style={{ borderBottom: '1px solid var(--border)' }}>
          <Icon name="search" size={14} style={{ color: 'var(--faint)' }} />
          <input
            autoFocus
            value={q}
            onChange={(e) => {
              setQ(e.target.value)
              setIdx(0)
            }}
            onKeyDown={(e) => {
              if (e.key === 'Escape') onClose()
              if (e.key === 'ArrowDown') setIdx((i) => Math.min(i + 1, shown.length - 1))
              if (e.key === 'ArrowUp') setIdx((i) => Math.max(i - 1, 0))
              if (e.key === 'Enter') exec(shown[sel])
            }}
            placeholder="Type a command or page…"
            className="h-10 flex-1 bg-transparent text-[13px] outline-none"
            style={{ color: 'var(--text)' }}
          />
          <kbd className="mono text-[11px]" style={{ color: 'var(--faint)' }}>Esc</kbd>
        </div>
        <ul className="max-h-80 overflow-y-auto py-1">
          {shown.length === 0 && (
            <li className="px-3 py-2 text-[13px]" style={{ color: 'var(--faint)' }}>No match</li>
          )}
          {shown.map((c, i) => (
            <li key={c.label}>
              <button
                type="button"
                onMouseEnter={() => setIdx(i)}
                onClick={() => exec(c)}
                className="flex w-full items-center gap-2.5 px-3 py-1.5 text-left text-[13px]"
                style={
                  i === sel
                    ? { background: 'var(--select-dim)', color: 'var(--on-select-dim)' }
                    : { color: 'var(--text)' }
                }
              >
                <Icon name={c.icon} size={14} />
                <span className="flex-1">{c.label}</span>
                {i === sel ? (
                  <span className="mono text-[11px]">Enter</span>
                ) : (
                  c.hint && <span className="mono text-[11px]" style={{ color: 'var(--faint)' }}>{c.hint}</span>
                )}
              </button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}

/** Standard page header: eyebrow, title, description and actions on the right. */
export function PageHeader({
  eyebrow,
  title,
  description,
  actions,
}: {
  eyebrow?: string
  title: ReactNode
  description?: ReactNode
  actions?: ReactNode
}) {
  return (
    <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        {eyebrow && <p className="eyebrow mb-1">{eyebrow}</p>}
        <h1 className="text-[18px] font-semibold leading-tight" style={{ color: 'var(--text)' }}>{title}</h1>
        {description && <p className="mt-1 text-[13px]" style={{ color: 'var(--muted)' }}>{description}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  )
}
