import { CopySheet } from './CopySheet'
import { FactForm } from './FactForm'
import { useMarketingDraft } from './useMarketingDraft'
import { useMarketingOptions } from './useMarketingOptions'
import './marketing.css'

/**
 * 营销文案助手页面：左边填写事实，右边是文案、校验与版本。
 * 文案里的价格和优惠只能来自左边填写的内容——校验结果就在文案下面，当场能核对。
 */
export function MarketingPage() {
  const options = useMarketingOptions()
  const sheet = useMarketingDraft()
  const sceneName = options.scenes.find((scene) => scene.code === sheet.draft?.scene)?.name ?? ''

  return (
    <div className="page__inner">
      <h1 className="page__title">营销文案助手</h1>
      <div className="mk-layout">
        <FactForm
          scenes={options.scenes}
          style={options.style}
          catalog={options.catalog}
          busy={sheet.busy === 'generating'}
          fieldErrors={sheet.fieldErrors}
          onGenerate={sheet.actions.generate}
        />
        <CopySheet key={sheet.draft?.id ?? 'empty'} sheet={sheet} sceneName={sceneName} />
      </div>
    </div>
  )
}
