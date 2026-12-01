import { createContext, useContext } from 'react'
import type { Schemas } from '../api/client'

export type Meta = Schemas['MetaResponse']

/** `retrying` 为真表示后端暂时连不上，正在自动重试。 */
export type MetaState =
  | { status: 'loading'; retrying: boolean }
  | { status: 'ready'; meta: Meta }
  | { status: 'error'; message: string }

export interface MetaContextValue {
  state: MetaState
  reload: () => void
}

export const MetaContext = createContext<MetaContextValue | null>(null)

export function useMeta(): MetaContextValue {
  const context = useContext(MetaContext)
  if (!context) throw new Error('useMeta 只能在 MetaProvider 内使用')
  return context
}

/** 顶栏与首页共用的模型模式文案。 */
export function describeMode(meta: Meta): string {
  return meta.llm.is_mock ? 'Mock 模式' : `真实模型 ${meta.llm.provider}/${meta.llm.model}`
}
