/**
 * "填写事实"表单：这一栏的内容就是文案唯一允许使用的事实。
 * 商品目录可以一键带入商品名称和价格；带入的值仍然可以改。
 */
import { useId, useState, type FormEvent, type ReactNode } from 'react'
import { EMPTY_FACTS, type CatalogItem, type FactSheet } from './types'
import type { Scene, StyleOptions } from './useMarketingOptions'

/** 把目录里的"标签：内容"行还原成"内容"，例如"规格：400 克/袋" → "400 克/袋"。 */
function stripLabel(line: string): string {
  const separator = line.indexOf('：')
  return separator > 0 && separator <= 6 ? line.slice(separator + 1) : line
}

export interface FactFormProps {
  scenes: Scene[]
  style: StyleOptions
  catalog: { status: 'ready'; items: CatalogItem[] } | { status: 'error'; message: string }
  busy: boolean
  /** 后端指出的字段问题，键是字段名。 */
  fieldErrors: Readonly<Record<string, string>>
  onGenerate: (facts: FactSheet) => void
}

function TextField({
  id,
  label,
  value,
  onChange,
  error,
  hint,
  maxLength,
  placeholder,
}: {
  id: string
  label: string
  value: string
  onChange: (value: string) => void
  error?: string
  hint?: ReactNode
  maxLength: number
  placeholder?: string
}) {
  return (
    <div className="field">
      <label className="field__label" htmlFor={id}>
        {label}
      </label>
      <input
        id={id}
        className="input"
        type="text"
        value={value}
        maxLength={maxLength}
        placeholder={placeholder}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${id}-error` : undefined}
        onChange={(event) => onChange(event.target.value)}
      />
      {error ? (
        <p id={`${id}-error`} className="field__error" role="alert">
          {error}
        </p>
      ) : (
        hint && <p className="field__hint">{hint}</p>
      )}
    </div>
  )
}

function ChoiceGroup<T extends string>({
  name,
  label,
  options,
  value,
  onChange,
}: {
  name: string
  label: string
  options: ReadonlyArray<{ code: T; name: string }>
  value: T
  onChange: (value: T) => void
}) {
  return (
    <fieldset className="field">
      <legend className="field__label">{label}</legend>
      <div className="choice-row">
        {options.map((option) => (
          <label key={option.code} className="choice">
            <input
              type="radio"
              name={name}
              value={option.code}
              checked={value === option.code}
              onChange={() => onChange(option.code)}
            />
            {option.name}
          </label>
        ))}
      </div>
    </fieldset>
  )
}

export function FactForm({ scenes, style, catalog, busy, fieldErrors, onGenerate }: FactFormProps) {
  const id = useId()
  const [facts, setFacts] = useState<FactSheet>(EMPTY_FACTS)
  const [highlightsText, setHighlightsText] = useState('')
  const [tried, setTried] = useState(false)

  const set = <K extends keyof FactSheet>(key: K, value: FactSheet[K]) =>
    setFacts((previous) => ({ ...previous, [key]: value }))

  const scene = scenes.find((item) => item.code === facts.scene) ?? scenes[0]

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setTried(true)
    if (!facts.product_name.trim()) return
    // 卖点一行一条，最多 6 条
    const highlights = highlightsText
      .split('\n')
      .map((line) => line.trim())
      .filter(Boolean)
      .slice(0, 6)
    onGenerate({ ...facts, highlights, product_name: facts.product_name.trim() })
  }

  const bringIn = (documentId: string) => {
    const item =
      catalog.status === 'ready'
        ? catalog.items.find((entry) => entry.document_id === documentId)
        : undefined
    if (!item) return
    setFacts((previous) => ({ ...previous, product_name: item.name, price: item.price }))
    // 目录里的卖点以"标签：内容"的行给出；带进来时去掉标签，只留内容
    if (item.highlights.length) {
      setHighlightsText(item.highlights.map(stripLabel).join('\n'))
    }
  }

  // 空白商品名称的原生 required 拦不住，这里自己判断
  const nameError =
    fieldErrors.product_name ?? (tried && !facts.product_name.trim() ? '请填写商品名称' : undefined)

  return (
    <form className="facts" onSubmit={submit} noValidate aria-labelledby="facts-title">
      <h2 id="facts-title" className="facts__title">
        填写事实
      </h2>

      <fieldset className="field">
        <legend className="field__label">场景</legend>
        <div className="choice-row">
          {scenes.map((item) => (
            <label key={item.code} className="choice">
              <input
                type="radio"
                name="scene"
                value={item.code}
                checked={facts.scene === item.code}
                onChange={() => set('scene', item.code)}
              />
              {item.name}
            </label>
          ))}
        </div>
        {scene?.hint && <p className="field__hint">{scene.hint}</p>}
      </fieldset>

      <div className="field">
        <label className="field__label" htmlFor={`${id}-catalog`}>
          从商品目录带入
        </label>
        {catalog.status === 'error' ? (
          <p className="field__hint">商品目录暂时读取不到，可以直接填写商品信息。</p>
        ) : (
          <select
            id={`${id}-catalog`}
            className="select"
            value=""
            onChange={(event) => bringIn(event.target.value)}
          >
            <option value="">选择商品，自动填入名称和价格</option>
            {catalog.items.map((item) => (
              <option key={item.document_id} value={item.document_id}>
                {item.name}
              </option>
            ))}
          </select>
        )}
      </div>

      <TextField
        id="product_name"
        label="商品名称"
        value={facts.product_name}
        onChange={(value) => set('product_name', value)}
        error={nameError}
        maxLength={40}
        placeholder="例如：云朵芝士吐司"
      />
      <TextField
        id="price"
        label="价格"
        value={facts.price}
        onChange={(value) => set('price', value)}
        error={fieldErrors.price}
        maxLength={120}
        placeholder="例如：22 元/袋，会员价 19.8 元"
      />
      <div className="field">
        <label className="field__label" htmlFor="highlights">
          卖点
        </label>
        <textarea
          id="highlights"
          className="textarea textarea--short"
          value={highlightsText}
          maxLength={720}
          placeholder="每行一条，例如：每袋 6 片"
          aria-invalid={fieldErrors.highlights ? true : undefined}
          aria-describedby={fieldErrors.highlights ? 'highlights-error' : undefined}
          onChange={(event) => setHighlightsText(event.target.value)}
        />
        {fieldErrors.highlights && (
          <p id="highlights-error" className="field__error" role="alert">
            {fieldErrors.highlights}
          </p>
        )}
      </div>
      <TextField
        id="offer"
        label="优惠"
        value={facts.offer}
        onChange={(value) => set('offer', value)}
        error={fieldErrors.offer}
        maxLength={120}
        placeholder="例如：周末满 50 元减 8 元"
      />
      <TextField
        id="period"
        label="活动时间"
        value={facts.period}
        onChange={(value) => set('period', value)}
        error={fieldErrors.period}
        maxLength={120}
        placeholder="例如：2026 年 12 月 1 日至 12 月 31 日"
      />
      <TextField
        id="note"
        label="备注"
        value={facts.note}
        onChange={(value) => set('note', value)}
        error={fieldErrors.note}
        maxLength={300}
        placeholder="其他想写进去的内容，例如：只限本店、每天下午三点出炉"
      />

      <ChoiceGroup
        name="tone"
        label="语气"
        options={style.tones}
        value={facts.tone}
        onChange={(value) => set('tone', value)}
      />
      <ChoiceGroup
        name="length"
        label="篇幅"
        options={style.lengths}
        value={facts.length}
        onChange={(value) => set('length', value)}
      />

      <button type="submit" className="button" disabled={busy}>
        生成文案
      </button>
    </form>
  )
}
