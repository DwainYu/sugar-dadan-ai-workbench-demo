/**
 * 文案助手的状态与动作：生成、编辑保存、重新生成、切换版本、清空历史。
 * 把网络与状态都收在这里，页面组件只负责摆放。
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import {
  clearDrafts,
  failureMessage,
  getDraft,
  listDrafts,
  regenerateDraft,
  requestCopy,
  saveDraft,
  toOutcome,
  type DraftResponse,
  type DraftSummary,
} from './marketingApi'
import type { FactSheet } from './types'

export type Busy = 'loading' | 'generating' | 'saving' | 'regenerating' | 'clearing' | null

export interface Workbench {
  draft: DraftResponse | null
  /** 编辑框里的当前文本（可能还没保存） */
  text: string
  dirty: boolean
  busy: Busy
  /** 保存 / 重新生成这类操作的失败说明 */
  message: string | null
  fieldErrors: Record<string, string>
  versions: DraftSummary[]
  /** 短暂的成功提示，如"已保存""已生成第 2 版" */
  flash: string | null
  actions: {
    generate: (facts: FactSheet) => void
    retry: () => void
    save: () => void
    regenerate: () => void
    selectVersion: (id: number) => void
    clearHistory: () => void
    setText: (value: string) => void
  }
}

const FLASH_MS = 2600

export function useMarketingDraft(): Workbench {
  const [draft, setDraft] = useState<DraftResponse | null>(null)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState<Busy>('loading')
  const [message, setMessage] = useState<string | null>(null)
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const [versions, setVersions] = useState<DraftSummary[]>([])
  const [flash, setFlash] = useState<string | null>(null)
  const lastFacts = useRef<FactSheet | null>(null)
  const flashTimer = useRef<number | null>(null)
  // 用户是否已经开始操作。用于防止"刷新后恢复上次草稿"的慢请求覆盖掉
  // 用户刚生成/刚切换的新草稿。
  const acted = useRef(false)

  const announce = useCallback((note: string) => {
    setFlash(note)
    if (flashTimer.current) window.clearTimeout(flashTimer.current)
    flashTimer.current = window.setTimeout(() => setFlash(null), FLASH_MS)
  }, [])

  useEffect(
    () => () => {
      if (flashTimer.current) window.clearTimeout(flashTimer.current)
    },
    [],
  )

  const loadVersions = useCallback((lineageId: string) => {
    listDrafts(lineageId).then(setVersions, () => setVersions([]))
  }, [])

  const showDraft = useCallback(
    (next: DraftResponse) => {
      setDraft(next)
      setText(next.text)
      setMessage(null)
      loadVersions(next.lineage_id)
    },
    [loadVersions],
  )

  const generate = useCallback(
    (facts: FactSheet) => {
      acted.current = true
      lastFacts.current = facts
      setFieldErrors({})
      setMessage(null)
      setBusy('generating')
      requestCopy(facts).then(
        (next) => {
          setBusy(null)
          showDraft(next)
          announce(`已生成第 ${next.version} 版`)
        },
        (error: unknown) => {
          setBusy(null)
          const failed = toOutcome(error)
          if (failed.kind === 'failed') {
            setFieldErrors(failed.fieldErrors)
            setMessage(failed.message)
          }
        },
      )
    },
    [showDraft, announce],
  )

  const retry = useCallback(() => {
    if (lastFacts.current) generate(lastFacts.current)
  }, [generate])

  const save = useCallback(() => {
    if (!draft) return
    acted.current = true
    setBusy('saving')
    setMessage(null)
    saveDraft(draft.id, text).then(
      (next) => {
        setBusy(null)
        showDraft(next)
        announce('已保存')
      },
      (error: unknown) => {
        setBusy(null)
        setMessage(failureMessage(error))
      },
    )
  }, [draft, text, showDraft, announce])

  const regenerate = useCallback(() => {
    if (!draft) return
    acted.current = true
    setBusy('regenerating')
    setMessage(null)
    regenerateDraft(draft.id).then(
      (next) => {
        setBusy(null)
        showDraft(next)
        announce(`已生成第 ${next.version} 版`)
      },
      (error: unknown) => {
        setBusy(null)
        setMessage(failureMessage(error))
      },
    )
  }, [draft, showDraft, announce])

  const selectVersion = useCallback(
    (id: number) => {
      if (draft && id === draft.id) return
      acted.current = true
      setBusy('loading')
      setMessage(null)
      getDraft(id).then(
        (next) => {
          setBusy(null)
          setDraft(next)
          setText(next.text)
        },
        (error: unknown) => {
          setBusy(null)
          setMessage(failureMessage(error))
        },
      )
    },
    [draft],
  )

  const clearHistory = useCallback(() => {
    acted.current = true
    setBusy('clearing')
    setMessage(null)
    clearDrafts().then(
      () => {
        setBusy(null)
        setDraft(null)
        setText('')
        setVersions([])
        announce('历史已清空')
      },
      (error: unknown) => {
        setBusy(null)
        setMessage(failureMessage(error))
      },
    )
  }, [announce])

  // 刷新后找回最近一次编辑过的草稿（新的在前，取第一条）。
  useEffect(() => {
    let alive = true
    listDrafts().then(
      (all) => {
        if (!alive || acted.current) return
        const latest = all[0]
        if (!latest) {
          setBusy(null)
          return
        }
        getDraft(latest.id).then(
          (full) => {
            if (!alive || acted.current) return
            setBusy(null)
            setDraft(full)
            setText(full.text)
            loadVersions(full.lineage_id)
          },
          () => {
            if (alive) setBusy(null)
          },
        )
      },
      () => {
        if (alive) setBusy(null)
      },
    )
    return () => {
      alive = false
    }
  }, [loadVersions])

  return {
    draft,
    text,
    dirty: draft ? text !== draft.text : false,
    busy,
    message,
    fieldErrors,
    versions,
    flash,
    actions: { generate, retry, save, regenerate, selectVersion, clearHistory, setText },
  }
}
