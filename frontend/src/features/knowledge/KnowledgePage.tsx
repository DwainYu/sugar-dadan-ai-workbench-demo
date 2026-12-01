import { KnowledgeQa } from './KnowledgeQa'
import { KnowledgeRail } from './KnowledgeRail'
import './knowledge.css'

/**
 * 门店知识助手页面：左侧问答，右侧知识库。
 * 回答里的每一处来源，在右栏都能找到对应的条目并点开原文——"有依据"可以被当场验证。
 */
export function KnowledgePage() {
  return (
    <div className="page__inner">
      <h1 className="page__title">门店知识助手</h1>
      <div className="kb-layout">
        <KnowledgeQa />
        <KnowledgeRail />
      </div>
    </div>
  )
}
