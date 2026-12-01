import { useEffect, useState } from 'react'

/**
 * 极简的 hash 路由：只把 `#/` 开头的 hash 当作路由，
 * 其余 hash（例如"跳到主要内容"的 `#main`）保留浏览器原生行为。
 * 路径与查询串分开解析，例如 `#/knowledge?q=吐司` → name 为 knowledge，q 为“吐司”。
 */
export type RouteName = 'home' | 'knowledge' | 'marketing'

export interface Route {
  name: RouteName
  query: Readonly<Record<string, string>>
}

const ROUTE_NAMES: ReadonlySet<string> = new Set<RouteName>(['home', 'knowledge', 'marketing'])

export function parseHash(hash: string): Route {
  if (!hash.startsWith('#/')) return { name: 'home', query: {} }
  const questionMark = hash.indexOf('?')
  const path = (questionMark === -1 ? hash : hash.slice(0, questionMark)).slice(2)
  const search = questionMark === -1 ? '' : hash.slice(questionMark + 1)
  const query: Record<string, string> = {}
  for (const [key, value] of new URLSearchParams(search)) query[key] = value
  if (ROUTE_NAMES.has(path)) return { name: path as RouteName, query }
  return { name: 'home', query }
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

export const PAGE_TITLES: Readonly<Record<RouteName, string>> = {
  home: '工作台',
  knowledge: '门店知识助手',
  marketing: '营销文案助手',
}

/** 生成站内链接的 hash 地址。 */
export function href(name: RouteName, query?: Record<string, string>): string {
  const search = new URLSearchParams(query).toString()
  return `#/${name === 'home' ? '' : name}${search ? `?${search}` : ''}`
}
