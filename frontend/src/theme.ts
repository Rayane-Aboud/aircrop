import { useCallback, useSyncExternalStore } from 'react'

export type Theme = 'light' | 'dark'

const KEY = 'aircrop_theme'
const listeners = new Set<() => void>()

/** Light is the default; only an explicit stored 'dark' opts into dark mode. */
export function getStoredTheme(): Theme {
  return localStorage.getItem(KEY) === 'dark' ? 'dark' : 'light'
}

export function applyTheme(theme: Theme): void {
  document.documentElement.setAttribute('data-theme', theme)
  localStorage.setItem(KEY, theme)
  listeners.forEach((l) => l())
}

function subscribe(l: () => void) {
  listeners.add(l)
  return () => listeners.delete(l)
}

/** One shared theme for the whole app: every caller sees the same value. */
export function useTheme(): { theme: Theme; toggle: () => void } {
  const theme = useSyncExternalStore(subscribe, getStoredTheme)
  const toggle = useCallback(() => applyTheme(getStoredTheme() === 'dark' ? 'light' : 'dark'), [])
  return { theme, toggle }
}
