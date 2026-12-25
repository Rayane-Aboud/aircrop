import { createContext, useContext, useEffect } from 'react'

export interface Crumb {
  label: string
  to?: string
}

export const CrumbContext = createContext<(c: Crumb[] | null) => void>(() => {})

/** Set the top-bar breadcrumb for the current page. */
export function useCrumbs(crumbs: Crumb[] | null) {
  const set = useContext(CrumbContext)
  const key = JSON.stringify(crumbs)
  useEffect(() => {
    set(crumbs)
    return () => set(null)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, set])
}
