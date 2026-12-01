/**
 * 生成的文案与校验结果。
 * 文案写在黄油纸上——"这是你要发出去的东西"。校验结果紧跟在文案下面：
 * 哪几处没有依据、哪几个词有合规风险，都指着原文说。
 */
import type { Schemas } from '../../shared/api/client'
import { Spinner } from '../../components/Spinner'
import type { GenerateResponse, SheetState } from './marketingApi'

type Issue = Schemas['ValidationIssueResponse']

function ValidationPanel({ result }: { result: GenerateResponse }) {
  const issues: Issue[] = result.validation.issues
  const unverified = issues.filter((issue) => issue.kind === 'unverified')
  const risks = issues.filter((issue) => issue.kind === 'risk')

  return (
    <section className="check" aria-labelledby="check-title">
      <h3 id="check-title" className="check__title">
        校验
      </h3>
      <section className="check__body" aria-label="校验结果">
        <p className="check__summary">
          {unverified.length === 0 ? (
            <>
              <span className="status status--ok">校验通过</span>
              文案里的价格和优惠都来自你填写的信息
            </>
          ) : (
            <>
              <span className="status status--warn">需要核对</span>有 {unverified.length}{' '}
              处内容不在你填写的信息里
            </>
          )}
        </p>
        {unverified.length > 0 && (
          <ul className="check__list">
            {unverified.map((issue, index) => (
              <li key={`u${index}`}>{issue.message}</li>
            ))}
          </ul>
        )}
        {risks.length > 0 && (
          <>
            <p className="check__heading">提示</p>
            <ul className="check__list">
              {risks.map((issue, index) => (
                <li key={`r${index}`}>{issue.message}</li>
              ))}
            </ul>
          </>
        )}
      </section>
    </section>
  )
}

function EmptySheet() {
  return (
    <section className="sheet" aria-labelledby="copy-title">
      <h2 id="copy-title" className="sheet__title">
        文案
      </h2>
      <p className="sheet__empty">还没有文案。在左边填写商品信息，然后点"生成文案"。</p>
    </section>
  )
}

export function CopySheet({ state, onRetry }: { state: SheetState; onRetry: () => void }) {
  if (state.phase === 'idle') return <EmptySheet />

  const outcome = state.phase === 'done' ? state.outcome : null
  const result = outcome?.kind === 'done' ? outcome.result : null
  const failure = outcome?.kind === 'failed' ? outcome : null

  return (
    <section className="sheet" aria-labelledby="copy-title">
      <h2 id="copy-title" className="sheet__title">
        文案
      </h2>

      {state.phase === 'generating' && (
        <p className="sheet__pending">
          <Spinner label="正在生成文案" />
          正在生成，通常需要几秒钟…
        </p>
      )}

      {failure && (
        <div className="alert" role="alert">
          <p>{failure.message}</p>
          <button type="button" className="button button--secondary" onClick={onRetry}>
            重试
          </button>
        </div>
      )}

      {result && (
        <>
          {result.repaired && (
            <output className="sheet__note">
              模型第一次写的文案含有没有依据的内容，已自动修正一次。
            </output>
          )}
          <p className="sheet__label">{result.repaired ? '修正后' : '生成的文案'}</p>
          <div className="paper">
            <p className="paper__text" data-testid="copy-text">
              {result.text}
            </p>
          </div>
          <ValidationPanel result={result} />
          {result.status === 'needs_review' && (
            <p className="sheet__warning">复制前请逐项核对价格和优惠。</p>
          )}
        </>
      )}
    </section>
  )
}
