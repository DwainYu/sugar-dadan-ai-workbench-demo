/** 文案助手的数据请求与状态类型。与具体组件分开，便于测试与复用。 */
import { ApiError, del, get, patch, post, type Schemas } from '../../shared/api/client'
import type { FactSheet } from './types'

export type DraftResponse = Schemas['DraftResponse']
export type DraftSummary = Schemas['DraftSummary']

export type Outcome =
  | { kind: 'done'; result: DraftResponse }
  | { kind: 'failed'; message: string; fieldErrors: Record<string, string> }

export function requestCopy(facts: FactSheet): Promise<DraftResponse> {
  return post<DraftResponse>('/marketing/generate', facts)
}

export function listDrafts(lineageId?: string): Promise<DraftSummary[]> {
  const query = lineageId ? `?lineage_id=${encodeURIComponent(lineageId)}` : ''
  return get<DraftSummary[]>(`/marketing/drafts${query}`)
}

export function getDraft(id: number): Promise<DraftResponse> {
  return get<DraftResponse>(`/marketing/drafts/${id}`)
}

export function saveDraft(id: number, text: string): Promise<DraftResponse> {
  return patch<DraftResponse>(`/marketing/drafts/${id}`, { text })
}

export function regenerateDraft(id: number): Promise<DraftResponse> {
  return post<DraftResponse>(`/marketing/drafts/${id}/regenerate`, {})
}

export function deleteDraft(id: number): Promise<void> {
  return del<void>(`/marketing/drafts/${id}`)
}

export function clearDrafts(): Promise<void> {
  return del<void>('/marketing/drafts')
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

/** 只取一句能展示给使用者的说明（用于保存、重新生成这类不涉及表单字段的失败）。 */
export function failureMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : '请求没有成功，请稍后重试'
}
