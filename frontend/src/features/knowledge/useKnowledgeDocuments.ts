/**
 * 知识库浏览的数据获取：分类筛选与关键词搜索。
 * 关键词在提交搜索时才发给后端，而不是边输入边请求：
 * 输入法选词过程中输入框的内容每敲一个字都会变，边输边请求既浪费也容易拿到乱序的结果。
 */
import { useEffect, useState } from 'react'
import { get, type Schemas } from '../../shared/api/client'

type DocumentList = Schemas['DocumentListResponse']

export type DocumentSummary = Schemas['DocumentSummary']

export interface KnowledgeBrowserState {
  /** loading 时保留上一次的条目，列表不会在切换分类时闪一下空白。 */
  status: 'loading' | 'ready' | 'error'
  items: DocumentSummary[]
  message: string
}

const FAILED: KnowledgeBrowserState = { status: 'error', items: [], message: '' }

export function useKnowledgeDocuments(category: string | null, q: string | null) {
  const [state, setState] = useState<KnowledgeBrowserState>({
    status: 'loading',
    items: [],
    message: '',
  })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    const params = new URLSearchParams()
    if (category) params.set('category', category)
    if (q) params.set('q', q)
    const suffix = params.size ? `?${params}` : ''

    get<DocumentList>(`/knowledge/documents${suffix}`, { signal: controller.signal }).then(
      (body) => setState({ status: 'ready', items: body.items, message: '' }),
      (error: unknown) => {
        if (controller.signal.aborted) return
        setState({
          ...FAILED,
          message: error instanceof Error ? error.message : '读取失败',
        })
      },
    )
    return () => controller.abort()
  }, [category, q, attempt])

  return {
    state,
    /** 重新发起当前这一次请求。调用方负责先把界面切回加载态。 */
    retry: () => {
      setState((previous) => ({ ...previous, status: 'loading' }))
      setAttempt((n) => n + 1)
    },
  }
}
