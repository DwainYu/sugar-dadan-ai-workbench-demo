import { useRef, useState } from 'react'
import { CopySheet } from './CopySheet'
import { FactForm } from './FactForm'
import { requestCopy, toOutcome, type SheetState } from './marketingApi'
import type { FactSheet } from './types'
import { useMarketingOptions } from './useMarketingOptions'
import './marketing.css'

/**
 * 营销文案助手页面：左边填写事实，右边是文案与校验结果。
 * 文案里的价格和优惠只能来自左边填写的内容——校验结果就在文案下面，当场能核对。
 */
export function MarketingPage() {
  const options = useMarketingOptions()
  const [state, setState] = useState<SheetState>({ phase: 'idle' })
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  // 重试要带上一次提交的内容
  const lastFacts = useRef<FactSheet | null>(null)

  const generate = (facts: FactSheet) => {
    lastFacts.current = facts
    setFieldErrors({})
    setState({ phase: 'generating' })
    requestCopy(facts).then(
      (result) => setState({ phase: 'done', outcome: { kind: 'done', result }, lastFacts: facts }),
      (error: unknown) => {
        const failed = toOutcome(error)
        if (failed.kind === 'failed') setFieldErrors(failed.fieldErrors)
        setState({ phase: 'done', outcome: failed, lastFacts: facts })
      },
    )
  }

  const retry = () => {
    if (lastFacts.current) generate(lastFacts.current)
  }

  return (
    <div className="page__inner">
      <h1 className="page__title">营销文案助手</h1>
      <div className="mk-layout">
        <FactForm
          scenes={options.scenes}
          style={options.style}
          catalog={options.catalog}
          busy={state.phase === 'generating'}
          fieldErrors={fieldErrors}
          onGenerate={generate}
        />
        <CopySheet state={state} onRetry={retry} />
      </div>
    </div>
  )
}
