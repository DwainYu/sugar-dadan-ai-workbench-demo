import { KnowledgeRail } from './KnowledgeRail'
import './knowledge.css'

/**
 * 门店知识助手页面：左侧问答，右侧知识库。
 * 问答部分随 T04 实现；这里先立好两栏布局与入口。
 */
export function KnowledgePage() {
  return (
    <div className="page__inner">
      <h1 className="page__title">门店知识助手</h1>
      <div className="kb-layout">
        <section className="kb-qa" aria-labelledby="kb-qa-title">
          <h2 id="kb-qa-title" className="kb-qa__title">
            问一个问题
          </h2>
          <p className="kb-qa__placeholder">知识问答正在建设中，先在右侧浏览知识库。</p>
        </section>
        <KnowledgeRail />
      </div>
    </div>
  )
}
