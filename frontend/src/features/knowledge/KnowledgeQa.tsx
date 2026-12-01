import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { ApiError, get, post, type Schemas } from '../../shared/api/client'
import { Spinner } from '../../components/Spinner'

type AskResponse = Schemas['AskResponse']
type Suggestion = Schemas['Suggestion']
type DocumentRef = Schemas['DocumentRef']
type Source = Schemas['AnswerSource']

/** 一张小票的结果：后端给出的三种回答状态，加上请求本身失败。 */
type Outcome =
  | { kind: 'answered' | 'not_found' | 'blocked'; result: AskResponse }
  | { kind: 'failed'; message: string }

type QaState =
  | { phase: 'idle' }
  | { phase: 'asking'; question: string }
  | { phase: 'done'; question: string; outcome: Outcome }

type Tone = 'ok' | 'warn' | 'danger'

interface ReceiptStatus {
  label: string
  tone: Tone
  /** 状态标签下面的一句话说明；answered 不需要，回答本身就是说明 */
  detail: string
}

const STATUS: Readonly<Record<Outcome['kind'], ReceiptStatus>> = {
  answered: { label: '有依据', tone: 'ok', detail: '' },
  not_found: {
    label: '未收录',
    tone: 'warn',
    detail: '知识库里没有找到能回答这个问题的内容。可以换个说法再问，或向区域督导确认。',
  },
  blocked: {
    label: '已拦截',
    tone: 'danger',
    detail: '模型给出的回答没有通过依据校验，已经拦下，没有显示。可以对照下面的条目自行确认。',
  },
  failed: { label: '请求失败', tone: 'danger', detail: '' },
}

const FOOTER = '回答来自模拟知识库，具体以门店最新公告为准'

/** 回答正文里的引用标记，如 [1]。带捕获组的 split 会把标记留在结果里。 */
const MARKER = /(\[\d+\])/g
const MARKER_ONLY = /^\[(\d+)\]$/

function useSuggestions(): Suggestion[] | null {
  const [items, setItems] = useState<Suggestion[] | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    get<Suggestion[]>('/knowledge/suggestions', { signal: controller.signal }).then(
      (list) => setItems(list),
      () => {
        if (!controller.signal.aborted) setItems([])
      },
    )
    return () => controller.abort()
  }, [])
  return items
}

/** 提问的状态与请求。连着问两次时，先发的后到不会盖住后发的。 */
function useAsk() {
  const [state, setState] = useState<QaState>({ phase: 'idle' })
  const controller = useRef<AbortController | null>(null)

  const ask = useCallback((question: string) => {
    controller.current?.abort()
    const current = new AbortController()
    controller.current = current
    setState({ phase: 'asking', question })

    const settle = (outcome: Outcome) => {
      // 被更新的提问取代的请求，结果一律丢弃
      if (controller.current !== current) return
      setState({ phase: 'done', question, outcome })
    }

    post<AskResponse>('/knowledge/ask', { question }, { signal: current.signal }).then(
      (result) => settle({ kind: result.status, result }),
      (error: unknown) =>
        settle({
          kind: 'failed',
          message: error instanceof ApiError ? error.message : '请求没有成功，请稍后重试',
        }),
    )
  }, [])

  useEffect(() => () => controller.current?.abort(), [])
  return { state, ask }
}

/** 回答正文：[n] 渲染成小标签，点一下把焦点移到对应的来源。 */
function AnswerText({ answer }: { answer: string }) {
  return (
    <>
      {answer.split(MARKER).map((part, index) => {
        const marker = MARKER_ONLY.exec(part)
        return marker ? (
          <button
            key={index}
            type="button"
            className="qa__marker"
            aria-label={`来源 ${marker[1]}`}
            onClick={() => document.getElementById(`qa-source-${marker[1]}`)?.focus()}
          >
            {marker[1]}
          </button>
        ) : (
          part
        )
      })}
    </>
  )
}

/** 一处来源：价签的样子。id 供回答里的标签跳转过来，tabIndex 让它能接收焦点。 */
function SourceItem({ source }: { source: Source }) {
  return (
    <li id={`qa-source-${source.n}`} tabIndex={-1} className="qa-source">
      <p className="qa-source__head">
        <span className="qa__marker qa__marker--static" aria-hidden="true">
          {source.n}
        </span>
        <span className="qa-source__title">{source.document.title}</span>
        <span className="qa-source__meta">
          {source.document.category_name}，{source.document.source}
        </span>
      </p>
      <blockquote className="qa-source__quote">{source.quote}</blockquote>
    </li>
  )
}

function RefList({ title, items }: { title: string; items: DocumentRef[] }) {
  return (
    <ul className="qa-refs" aria-label={title}>
      {items.map((item) => (
        <li key={item.id}>
          {item.title}
          <span className="qa-refs__meta">（{item.category_name}）</span>
        </li>
      ))}
    </ul>
  )
}

function Receipt({ outcome, onRetry }: { outcome: Outcome; onRetry: () => void }) {
  const status = STATUS[outcome.kind]
  const failed = outcome.kind === 'failed'
  const answered = outcome.kind === 'answered'

  let body: ReactNode
  if (failed) {
    body = <p className="receipt__note">{outcome.message}</p>
  } else if (answered) {
    body = (
      <p className="receipt__answer">
        <AnswerText answer={outcome.result.answer} />
      </p>
    )
  } else if (outcome.kind === 'not_found') {
    body = (
      <>
        <p className="receipt__note">{status.detail}</p>
        <h3 className="receipt__heading">查阅过的条目</h3>
        <RefList title="查阅过的条目" items={outcome.result.checked} />
      </>
    )
  } else {
    body = (
      <>
        <p className="receipt__note">{status.detail}</p>
        <p className="receipt__note">拦截原因：{outcome.result.reason}</p>
        <h3 className="receipt__heading">候选条目</h3>
        <RefList title="候选条目" items={outcome.result.candidates} />
      </>
    )
  }

  // 回答到达时整体播报用 status；请求失败需要立即注意，用 alert
  const live = failed ? ({ role: 'alert' } as const) : ({ role: 'status' } as const)

  return (
    <article className="receipt" {...live}>
      <span className="receipt__corner" aria-hidden="true" />
      <p className="receipt__status">
        <span className={`status status--${status.tone}`}>{status.label}</span>
        <span className="visually-hidden">：</span>
      </p>
      {body}
      {answered && (
        <>
          <div className="receipt__tear" aria-hidden="true" />
          <h3 className="receipt__heading">来源</h3>
          <ul className="receipt__sources" aria-label="来源">
            {outcome.result.sources.map((source) => (
              <SourceItem key={source.n} source={source} />
            ))}
          </ul>
        </>
      )}
      <p className="receipt__footer">{FOOTER}</p>
      {failed && (
        <p className="receipt__actions">
          <button type="button" className="button button--secondary" onClick={onRetry}>
            重试
          </button>
        </p>
      )}
    </article>
  )
}

function AskForm({ busy, onSubmit }: { busy: boolean; onSubmit: (question: string) => void }) {
  const [value, setValue] = useState('')
  const [blank, setBlank] = useState(false)

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const question = value.trim()
    // 原生 required 拦不住纯空格，这里自己判断
    if (!question) {
      setBlank(true)
      return
    }
    setBlank(false)
    onSubmit(question)
  }

  return (
    <form className="qa-form" onSubmit={submit} noValidate>
      <label className="visually-hidden" htmlFor="qa-input">
        输入你的问题
      </label>
      <input
        id="qa-input"
        className="input"
        type="search"
        value={value}
        maxLength={200}
        placeholder="例如：云朵芝士吐司多少钱"
        aria-invalid={blank || undefined}
        aria-describedby={blank ? 'qa-input-error' : undefined}
        onChange={(event) => {
          setValue(event.target.value)
          setBlank(false)
        }}
      />
      <button type="submit" className="button" disabled={busy}>
        提问
      </button>
      {blank && (
        <p id="qa-input-error" className="field__error">
          请输入问题
        </p>
      )}
    </form>
  )
}

/** 进入页面时地址里带着的问题（#/knowledge?q=…），只在进入时读一次。 */
function questionFromAddress(): string | null {
  const q = new URLSearchParams(window.location.hash.split('?')[1] ?? '').get('q')
  return q?.trim() || null
}

export function KnowledgeQa() {
  const { state, ask } = useAsk()
  const suggestions = useSuggestions()

  // ask 用 useCallback 固定身份，这个 effect 每次挂载只跑一次（StrictMode 的开发期
  // 双挂载会跑两次：第一次的请求被卸载清理中止，第二次重新发起，结果正好落在第二次上）。
  useEffect(() => {
    const question = questionFromAddress()
    if (question) ask(question)
  }, [ask])

  const asking = state.phase === 'asking'

  return (
    <section className="kb-qa" aria-labelledby="kb-qa-title">
      <h2 id="kb-qa-title" className="kb-qa__title">
        问一个问题
      </h2>

      <AskForm busy={asking} onSubmit={ask} />

      {state.phase === 'idle' && <p className="qa__empty">问商品、制度或流程，回答会带来源。</p>}

      {suggestions && suggestions.length > 0 && (
        <div className="qa-suggestions">
          <h3 className="qa-suggestions__title">大家在问</h3>
          <ul className="qa-suggestions__list">
            {suggestions.map((item) => (
              <li key={item.question}>
                <button
                  type="button"
                  className="button button--secondary button--small"
                  onClick={() => ask(item.question)}
                >
                  {item.label}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {asking && (
        <p className="qa__pending">
          <Spinner label="正在查询知识库" />
          <span className="qa__question">{state.question}</span>
        </p>
      )}

      {state.phase === 'done' && (
        <div className="qa__thread">
          <p className="qa__question">{state.question}</p>
          <Receipt outcome={state.outcome} onRetry={() => ask(state.question)} />
        </div>
      )}
    </section>
  )
}
