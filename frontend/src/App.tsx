import { useEffect, useRef } from 'react'
import './App.css'
import './styles/ui.css'
import { HomePage } from './features/home/HomePage'
import { MarketingPage } from './features/marketing/MarketingPage'
import { KnowledgePage } from './features/knowledge/KnowledgePage'
import { href, PAGE_TITLES, useHashRoute, type RouteName } from './shared/hooks/useHashRoute'
import { MetaProvider } from './shared/meta/MetaProvider'
import { describeMode, useMeta } from './shared/meta/metaContext'

/** 顶栏右侧的模型模式标识：让人一眼看出当前是 Mock 还是真实模型。 */
function ModeChip() {
  const { state } = useMeta()

  if (state.status === 'loading') {
    return (
      <p className="mode">
        <span className="mode__dot" aria-hidden="true" />
        连接中…
      </p>
    )
  }
  if (state.status === 'error') {
    return (
      <p className="mode mode--down">
        <span className="mode__dot" aria-hidden="true" />
        后端未连接
      </p>
    )
  }
  return (
    <p className={state.meta.llm.is_mock ? 'mode' : 'mode mode--live'}>
      <span className="mode__dot" aria-hidden="true" />
      {describeMode(state.meta)}
    </p>
  )
}

const NAV_ITEMS = [
  { name: 'home', label: '工作台' },
  { name: 'knowledge', label: '知识助手' },
  { name: 'marketing', label: '文案助手' },
] as const satisfies readonly { name: RouteName; label: string }[]

function Shell() {
  const route = useHashRoute()
  const mainRef = useRef<HTMLElement>(null)
  const isFirstRender = useRef(true)

  // 切换视图时更新标题，并把键盘焦点移到新内容：读屏与键盘用户才知道页面变了
  useEffect(() => {
    document.title = `${PAGE_TITLES[route.name]}｜糖大丹门店 AI 工作台（演示）`
    if (isFirstRender.current) {
      isFirstRender.current = false
      return
    }
    mainRef.current?.focus()
  }, [route.name])

  return (
    <div className={route.name === 'home' ? 'app app--home' : 'app'}>
      <a className="skip-link visually-hidden" href="#main">
        跳到主要内容
      </a>

      <header className="masthead">
        <div className="masthead__inner">
          <a className="brand" href="#/">
            <span className="brand__seal" aria-hidden="true">
              <span>演</span>
              <span>示</span>
            </span>
            <span>糖大丹 门店 AI 工作台</span>
          </a>
          <p className="masthead__note">个人作品集项目，数据均为虚构</p>

          <nav className="masthead__nav" aria-label="主导航">
            {NAV_ITEMS.map((item) => (
              <a
                key={item.name}
                className="masthead__link"
                href={href(item.name)}
                aria-current={route.name === item.name ? 'page' : undefined}
              >
                {item.label}
              </a>
            ))}
          </nav>

          <ModeChip />
        </div>
      </header>

      <main id="main" className="page" tabIndex={-1} ref={mainRef}>
        {route.name === 'home' && <HomePage />}
        {route.name === 'knowledge' && <KnowledgePage />}
        {route.name === 'marketing' && <MarketingPage />}
      </main>

      <footer className="footer">
        <div className="footer__inner">
          <p>
            本项目是个人作品集演示，不是糖大丹官方产品，也未接入任何真实企业系统。答案与文案仅供参考，请以门店最新公告为准。
          </p>
          <a href="/api/docs">接口文档</a>
        </div>
      </footer>
    </div>
  )
}

export default function App() {
  return (
    <MetaProvider>
      <Shell />
    </MetaProvider>
  )
}
