/** 文案生成的请求与状态类型。与具体组件分开，便于测试与复用。 */
import { ApiError, post, type Schemas } from '../../shared/api/client'
import type { FactSheet } from './types'

export type GenerateResponse = Schemas['GenerateResponse']

export type Outcome =
  | { kind: 'done'; result: GenerateResponse }
  | { kind: 'failed'; message: string; fieldErrors: Record<string, string> }

export type SheetState =
  | { phase: 'idle' }
  | { phase: 'generating' }
  | { phase: 'done'; outcome: Outcome; lastFacts: FactSheet }

export function requestCopy(facts: FactSheet): Promise<GenerateResponse> {
  return post<GenerateResponse>('/marketing/generate', facts)
}

/** 把后端指出的字段问题整理成"字段名 → 说明"，由表单显示在对应字段下面。 */
export function toOutcome(error: unknown): Outcome {
  if (error instanceof ApiError) {
    const fieldErrors: Record<string, string> = {}
    for (const detail of error.details) fieldErrors[detail.field] = detail.message
    return { kind: 'failed', message: error.message, fieldErrors }
  }
  return { kind: 'failed', message: '请求没有成功，请稍后重试', fieldErrors: {} }
}
