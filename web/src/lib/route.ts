// Hash views (#/, #/results, #/list, #/about). The Z-score is never put in a URL.
import { useSyncExternalStore } from 'react'

export type Route = 'home' | 'results' | 'list' | 'about'

export const HREF: Record<Route, string> = {
  home: '#/',
  results: '#/results',
  list: '#/list',
  about: '#/about',
}

export function routeOf(hash: string): Route {
  const found = (Object.keys(HREF) as Route[]).find((r) => HREF[r] === hash)
  return found ?? 'home'
}

function subscribe(onChange: () => void) {
  window.addEventListener('hashchange', onChange)
  return () => window.removeEventListener('hashchange', onChange)
}

export function useHashRoute(): Route {
  return routeOf(useSyncExternalStore(subscribe, () => window.location.hash))
}

export function navigate(route: Route) {
  window.location.hash = HREF[route]
}
