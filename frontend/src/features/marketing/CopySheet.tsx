/**
 * 文案与版本：可直接编辑的黄油纸、校验结果、复制 / 重新生成 / 保存、历史版本。
 *
 * 复制遵循 copy-button 指南：确认气泡就是 live region（role="status"），用 opacity 显示，
 * 不隐藏按钮、不在反馈期间禁用按钮；仅当 navigator.clipboard 缺失或被拒绝时才同步回退到
 * execCommand。
 */
import { useEffect, useRef, useState } from 'react'
import type { Schemas } from '../../shared/api/client'
import { Spinner } from '../../components/Spinner'
import type { DraftResponse } from './marketingApi'
import type { Workbench } from './useMarketingDraft'

type Issue = Schemas['ValidationIssueResponse']

function ValidationPanel({ result }: { result: DraftResponse }) {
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

/** execCommand 回退：必须同步执行，只在 navigator.clipboard 缺失或被拒绝时使用。 */
function legacyCopy(value: string): boolean {
  const previousFocus = document.activeElement
  const field = Object.assign(document.createElement('textarea'), { value })
  field.setAttribute('readonly', '')
  field.style.cssText = 'position:fixed;inset-block-start:0;opacity:0'
  document.body.append(field)
  field.select()
  try {
    return document.execCommand('copy')
  } catch {
    return false
  } finally {
    field.remove()
    if (previousFocus instanceof HTMLElement) previousFocus.focus({ preventScroll: true })
  }
}

async function writeToClipboard(value: string): Promise<boolean> {
  try {
    if (!navigator.clipboard?.writeText) return legacyCopy(value)
    await navigator.clipboard.writeText(value)
    return true
  } catch {
    return legacyCopy(value)
  }
}

export function CopySheet({ sheet, sceneName }: { sheet: Workbench; sceneName: string }) {
  const { draft, text, dirty, busy, message, versions, flash, actions } = sheet
  // 记"确认过的是哪一段正文"，而不是一个布尔值：正文一变（编辑、保存后内容变化），
  // 确认自动失效，避免把没重新核对过的新正文直接复制出去。
  const [acknowledgedFor, setAcknowledgedFor] = useState<string | null>(null)
  const [confirmingClear, setConfirmingClear] = useState(false)
  const copyButton = useRef<HTMLButtonElement | null>(null)
  const copyTip = useRef<HTMLOutputElement | null>(null)
  const copyTimer = useRef<number | null>(null)
  const lastMessage = useRef('')

  useEffect(
    () => () => {
      if (copyTimer.current) window.clearTimeout(copyTimer.current)
    },
    [],
  )

  if (!draft) {
    if (busy === 'generating' || busy === 'loading') {
      const label = busy === 'generating' ? '正在生成文案' : '正在读取上次草稿'
      return (
        <section className="sheet" aria-labelledby="copy-title">
          <h2 id="copy-title" className="sheet__title">
            文案
          </h2>
          <p className="sheet__pending">
            <Spinner label={label} />
            {busy === 'generating' ? '正在生成，通常需要几秒钟…' : '正在读取上次草稿…'}
          </p>
        </section>
      )
    }
    if (message) {
      return (
        <section className="sheet" aria-labelledby="copy-title">
          <h2 id="copy-title" className="sheet__title">
            文案
          </h2>
          <div className="alert" role="alert">
            <p>{message}</p>
            <button type="button" className="button button--secondary" onClick={actions.retry}>
              重试
            </button>
          </div>
        </section>
      )
    }
    return <EmptySheet />
  }

  const canCopy = !dirty && (draft.status === 'passed' || acknowledgedFor === text)
  const needsAcknowledgement = draft.status === 'needs_review' && !dirty

  const report = (ok: boolean) => {
    const button = copyButton.current
    const tip = copyTip.current
    if (!button || !tip) return
    if (copyTimer.current) window.clearTimeout(copyTimer.current)
    button.removeAttribute('data-copied')
    button.removeAttribute('data-failed')
    let note = ok ? '已复制' : '复制失败'
    // VoiceOver 会跳过与上一次相同的消息：重复时补一个不换行空格
    if (note === lastMessage.current) note += ' '
    lastMessage.current = note
    tip.textContent = ''
    void button.offsetWidth // 重启动画
    button.setAttribute(ok ? 'data-copied' : 'data-failed', '')
    requestAnimationFrame(() => {
      tip.textContent = note
    })
    copyTimer.current = window.setTimeout(() => {
      button.removeAttribute('data-copied')
      button.removeAttribute('data-failed')
      tip.textContent = ''
    }, 2000)
  }

  const copy = () => {
    if (!canCopy) return
    void writeToClipboard(text).then(report)
  }

  const pendingLabel =
    busy === 'saving' ? '正在保存' : busy === 'regenerating' ? '正在生成新版本' : '正在读取'

  return (
    <section className="sheet" aria-labelledby="copy-title">
      <div className="sheet__head">
        <h2 id="copy-title" className="sheet__title">
          {sceneName ? `${sceneName}文案` : '文案'}
        </h2>
        <span className="sheet__version">第 {draft.version} 版</span>
      </div>

      {flash && <output className="sheet__flash">{flash}</output>}

      {(busy === 'saving' || busy === 'regenerating' || busy === 'loading') && (
        <p className="sheet__pending">
          <Spinner label={pendingLabel} />
          {pendingLabel}…
        </p>
      )}

      {message && (
        <div className="alert" role="alert">
          <p>{message}</p>
        </div>
      )}

      {draft.repaired && !dirty && (
        <output className="sheet__note">
          模型第一次写的文案含有没有依据的内容，已自动修正一次。
        </output>
      )}

      <label className="visually-hidden" htmlFor="copy-editor">
        文案内容
      </label>
      <textarea
        id="copy-editor"
        data-testid="copy-text"
        className="paper paper__editor"
        aria-label="文案内容"
        value={text}
        maxLength={4000}
        spellCheck={false}
        onChange={(event) => actions.setText(event.target.value)}
      />

      {dirty ? (
        <p className="check__summary">
          <span className="status status--warn">待保存后校验</span>
          修改后需要保存才会重新校验。
        </p>
      ) : (
        <ValidationPanel result={draft} />
      )}

      {needsAcknowledgement && (
        <>
          <p className="sheet__warning">复制前请逐项核对价格和优惠。</p>
          <label className="sheet__ack">
            <input
              type="checkbox"
              checked={acknowledgedFor === text}
              onChange={(event) => setAcknowledgedFor(event.target.checked ? text : null)}
            />
            我已逐项核对过价格和优惠
          </label>
        </>
      )}

      <div className="sheet__actions">
        <span className="copy">
          <button
            ref={copyButton}
            type="button"
            className="button"
            onClick={copy}
            disabled={!canCopy || busy !== null}
          >
            复制
          </button>
          <output ref={copyTip} className="copy__tip" />
        </span>
        <button
          type="button"
          className="button button--secondary"
          onClick={actions.regenerate}
          disabled={busy !== null || dirty}
          title={dirty ? '先保存或撤销修改，再重新生成' : undefined}
        >
          重新生成
        </button>
        <button
          type="button"
          className="button button--secondary"
          onClick={actions.save}
          disabled={!dirty || busy !== null}
        >
          保存
        </button>
        <span className="sheet__count">{text.length} 字</span>
      </div>

      <div className="versions">
        <div className="versions__head">
          <h3 className="versions__title">历史版本</h3>
          {confirmingClear ? (
            <span className="versions__confirm">
              确认清空全部历史？
              <button
                type="button"
                className="link-button"
                onClick={() => {
                  setConfirmingClear(false)
                  actions.clearHistory()
                }}
              >
                确认清空
              </button>
              <button
                type="button"
                className="link-button"
                onClick={() => setConfirmingClear(false)}
              >
                取消
              </button>
            </span>
          ) : (
            <button
              type="button"
              className="link-button"
              onClick={() => setConfirmingClear(true)}
              disabled={busy !== null}
            >
              清空历史
            </button>
          )}
        </div>
        <ol className="versions__list">
          {versions.map((version) => {
            const current = version.id === draft.id
            return (
              <li key={version.id}>
                <button
                  type="button"
                  className={current ? 'version version--current' : 'version'}
                  aria-current={current ? 'true' : undefined}
                  onClick={() => actions.selectVersion(version.id)}
                  disabled={busy !== null || dirty}
                  title={dirty ? '先保存或撤销修改，再切换版本' : undefined}
                >
                  第 {version.version} 版{current ? '（当前）' : ''}
                </button>
              </li>
            )
          })}
        </ol>
      </div>
    </section>
  )
}
