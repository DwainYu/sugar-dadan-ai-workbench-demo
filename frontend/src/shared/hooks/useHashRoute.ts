import { useEffect, useState } from 'react'

/**
 * 极简的 hash 路由：只把 `#/` 开头的 hash 当作路由，
 * 其余 hash（例如"跳到主要内容"的 `#main`）保留浏览器原生行为。
 */
export type Route = { name: 'home' }

const ROUTE_PATTERN = /^#\/([a-z]*)(\?.*)?$/

export function parseHash(hash: string): Route {
  if (!ROUTE_PATTERN.test(hash)) return { name: 'home' }
  return { name: 'home' }
}

export function useHashRoute(): Route {
  const [route, setRoute] = useState<Route>(() => parseHash(window.location.hash))

  useEffect(() => {
    const onHashChange = () => setRoute(parseHash(window.location.hash))
    window.addEventListener('hashchange', onHashChange)
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [])

  return route
}

export const PAGE_TITLES: Readonly<Record<Route['name'], string>> = {
  home: '工作台',
}
