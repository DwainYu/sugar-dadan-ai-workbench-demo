import { useState, type FormEvent, type SyntheticEvent } from 'react'
import { get, type Schemas } from '../../shared/api/client'
import { Spinner } from '../../components/Spinner'
import { useMeta } from '../../shared/meta/metaContext'
import { useKnowledgeDocuments, type DocumentSummary } from './useKnowledgeDocuments'

type DocumentDetail = Schemas['DocumentDetailResponse']

const KIND_LABELS: Readonly<Record<string, string>> = {
  product: '商品',
  policy: '制度',
  procedure: '流程',
}

/** 分类筛选：一组单选按钮，“全部”排在最前。 */
function CategoryFilter({
  categories,
  value,
  onChange,
}: {
  categories: ReadonlyArray<{ code: string; name: string }>
  value: string | null
  onChange: (code: string | null) => void
}) {
  return (
    <fieldset className="kb-filter">
      <legend className="kb-filter__legend">按分类查看</legend>
      <div className="kb-filter__options">
        <label className="choice">
          <input
            type="radio"
            name="kb-category"
            checked={value === null}
            onChange={() => onChange(null)}
          />
          全部
        </label>
        {categories.map((category) => (
          <label key={category.code} className="choice">
            <input
              type="radio"
              name="kb-category"
              checked={value === category.code}
              onChange={() => onChange(category.code)}
            />
            {category.name}
          </label>
        ))}
      </div>
    </fieldset>
  )
}

/** 一条知识：收起时显示摘要与命中词，展开后读取并显示全文。 */
function Entry({ item }: { item: DocumentSummary }) {
  const [detail, setDetail] = useState<DocumentDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  // <details> 原生支持“页内查找”：收起的内容仍能被浏览器搜到并展开，不需要自己管展开状态
  const onToggle = (event: SyntheticEvent<HTMLDetailsElement>) => {
    if (!event.currentTarget.open || detail || loading) return
    setLoading(true)
    get<DocumentDetail>(`/knowledge/documents/${item.id}`).then(
      (body) => setDetail(body),
      (failure: unknown) => setError(failure instanceof Error ? failure.message : '读取失败'),
    )
  }

  return (
    <details className="kb-entry" onToggle={onToggle}>
      <summary className="kb-entry__summary">
        <span className="kb-entry__kind">{KIND_LABELS[item.kind] ?? item.kind}</span>
        <span className="kb-entry__title">{item.title}</span>
        {(item.matched_terms ?? []).map((term) => (
          <span key={term} className="kb-entry__match">
            命中：{term}
          </span>
        ))}
      </summary>
      <div className="kb-entry__body">
        {error && (
          <p className="field__error" role="alert">
            读取全文失败：{error}
          </p>
        )}
        {detail ? (
          <>
            <ul className="kb-entry__details">
              {detail.details.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
            <p className="kb-entry__source">
              来源：{detail.source}。更新于 {detail.updated_at}
            </p>
          </>
        ) : (
          <>
            <p className="kb-entry__text">{item.summary}</p>
            <p className="kb-entry__source">来源：{item.source}</p>
          </>
        )}
      </div>
    </details>
  )
}

/**
 * 知识库侧栏：筛选、搜索、展开全文。
 * 让“回答有依据”这件事可以被当场验证——条目就在旁边，点开就能看到原文。
 */
export function KnowledgeRail() {
  const { state: metaState } = useMeta()
  const [category, setCategory] = useState<string | null>(null)
  const [query, setQuery] = useState<string | null>(null)
  const [input, setInput] = useState('')
  const { state, retry } = useKnowledgeDocuments(category, query)

  const search = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setQuery(input.trim() || null)
  }

  const clear = () => {
    setCategory(null)
    setQuery(null)
    setInput('')
  }

  const filtering = category !== null || query !== null

  return (
    <section className="kb" aria-labelledby="kb-title">
      <h2 id="kb-title" className="kb__title">
        知识库
      </h2>

      <search className="kb-search">
        <form onSubmit={search}>
          <label className="visually-hidden" htmlFor="kb-search-input">
            搜索知识库
          </label>
          <input
            id="kb-search-input"
            className="input"
            type="search"
            value={input}
            maxLength={100}
            placeholder="输入关键词，回车搜索"
            onChange={(event) => setInput(event.target.value)}
          />
          <button type="submit" className="button button--secondary button--small">
            搜索
          </button>
        </form>
      </search>

      {metaState.status === 'ready' && (
        <CategoryFilter
          categories={metaState.meta.knowledge.categories}
          value={category}
          onChange={setCategory}
        />
      )}

      <div className="kb__results" aria-live="polite">
        {state.status === 'error' ? (
          <div className="alert" role="alert">
            <p>{state.message}</p>
            <button
              type="button"
              className="button button--secondary button--small"
              onClick={retry}
            >
              重试
            </button>
          </div>
        ) : state.items.length === 0 ? (
          state.status === 'loading' ? (
            <p className="kb__note">
              <Spinner label="正在读取知识库" />
              正在读取知识库…
            </p>
          ) : (
            <p className="kb__note">没有找到相关的知识条目。换个关键词试试，或清除筛选。</p>
          )
        ) : (
          <>
            <p className="kb__count">共 {state.items.length} 条</p>
            <ul className="kb__list">
              {state.items.map((item) => (
                <li key={item.id}>
                  <Entry item={item} />
                </li>
              ))}
            </ul>
          </>
        )}
      </div>

      {filtering && (
        <button type="button" className="button button--ghost button--small" onClick={clear}>
          清除筛选
        </button>
      )}
    </section>
  )
}
