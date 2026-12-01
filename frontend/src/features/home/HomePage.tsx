import { describeMode, useMeta } from '../../shared/meta/metaContext'
import { Spinner } from '../../components/Spinner'

/** 当前环境：模型模式、知识库规模、免责声明。后端连不上时给出排查方向。 */
function Environment() {
  const { state, reload } = useMeta()

  if (state.status === 'loading') {
    return (
      <section className="env" aria-labelledby="env-title">
        <h2 id="env-title" className="env__title">
          当前环境
        </h2>
        <p className="env__loading">
          <Spinner label={state.retrying ? '后端正在启动' : '正在获取运行信息'} />
          {state.retrying ? '后端正在启动，请稍候…' : '正在获取运行信息…'}
        </p>
      </section>
    )
  }

  if (state.status === 'error') {
    return (
      <section className="env" aria-labelledby="env-title">
        <h2 id="env-title" className="env__title">
          当前环境
        </h2>
        <div className="alert" role="alert">
          <p>连不上后端服务。请确认后端已经启动（默认地址 http://127.0.0.1:8000），然后重试。</p>
          <button type="button" className="button button--secondary" onClick={reload}>
            重试
          </button>
        </div>
      </section>
    )
  }

  const { meta } = state
  const knowledge = `${meta.knowledge.document_count} 条，${meta.knowledge.categories.length} 个分类`

  return (
    <section className="env" aria-labelledby="env-title">
      <h2 id="env-title" className="env__title">
        当前环境
      </h2>
      <dl className="env__list">
        <dt>模型</dt>
        <dd>
          {describeMode(meta)}
          {meta.llm.is_mock && '（规则模拟，不调用真实模型）'}
        </dd>
        <dt>知识库</dt>
        <dd>{knowledge}</dd>
        <dt>说明</dt>
        <dd>{meta.disclaimer}</dd>
      </dl>
    </section>
  )
}

export function HomePage() {
  return (
    <>
      <section className="board" aria-labelledby="board-title">
        <div className="board__inner">
          <h1 id="board-title" className="board__title">
            问一句，就有依据。
          </h1>
          <p className="board__lead">门店的知识查询和营销文案，放在同一个台面上。</p>
        </div>
      </section>

      <div className="page__inner">
        <Environment />
      </div>
    </>
  )
}
