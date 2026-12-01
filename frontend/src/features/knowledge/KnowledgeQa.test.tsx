import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { Schemas } from '../../shared/api/client'
import { installFetchStub, type FetchStub, type Responder } from '../../test/fetchStub'
import { KNOWLEDGE_META } from '../../test/fixtures'
import { MetaProvider } from '../../shared/meta/MetaProvider'
import { KnowledgePage } from './KnowledgePage'

type AskResponse = Schemas['AskResponse']

const TOAST: Schemas['DocumentRef'] = {
  id: 'product-yunduo-cheese-toast',
  title: '云朵芝士吐司',
  category: 'products',
  category_name: '商品信息',
  source: '模拟产品手册（虚构数据）',
}
const ROLL: Schemas['DocumentRef'] = {
  ...TOAST,
  id: 'product-swiss-cake-roll',
  title: '原味瑞士蛋糕卷',
}

const ANSWERED: AskResponse = {
  question: '云朵芝士吐司多少钱',
  status: 'answered',
  answer: '价格：22 元/袋，会员价 19.8 元[1]。',
  sources: [{ n: 1, document: TOAST, quote: '价格：22 元/袋，会员价 19.8 元' }],
  checked: [TOAST],
  reason: '',
  candidates: [],
}
const NOT_FOUND: AskResponse = {
  question: '今天谁值班',
  status: 'not_found',
  answer: '',
  sources: [],
  checked: [TOAST, ROLL],
  reason: '',
  candidates: [],
}
const BLOCKED: AskResponse = {
  question: '云朵芝士吐司多少钱',
  status: 'blocked',
  answer: '',
  sources: [],
  checked: [TOAST],
  reason: '回答里的数字 88 在所引用的知识原文里找不到',
  candidates: [TOAST],
}

const SUGGESTIONS = [
  { label: '商品价格', question: '云朵芝士吐司多少钱' },
  { label: '保质期', question: '蛋糕卷能放几天' },
]

/** 只预设计论接口和运行信息；知识库浏览接口返回空列表即可。 */
function stubAskApi(reply: Responder): FetchStub {
  const stub = installFetchStub()
  stub.on('GET /api/meta', KNOWLEDGE_META)
  stub.on('GET /api/knowledge/suggestions', SUGGESTIONS)
  stub.on('GET /api/knowledge/documents', { category: null, q: null, total: 0, items: [] })
  stub.on('POST /api/knowledge/ask', reply)
  return stub
}

const answerStub =
  (result: AskResponse): Responder =>
  () =>
    Response.json(result)

function renderPage() {
  return render(
    <MetaProvider>
      <KnowledgePage />
    </MetaProvider>,
  )
}

/** 问答区域。jsdom 不把带名称的 <section> 暴露为 landmark，所以按标题的 id 定位。 */
const qa = () => document.getElementById('kb-qa-title')!.closest('section')!

const asks = (stub: FetchStub) =>
  stub
    .requests()
    .filter((request) => request.url.endsWith('/api/knowledge/ask'))
    .map((request) => request.method)

const askQuestion = async (question: string) => {
  const user = userEvent.setup()
  await user.type(screen.getByRole('searchbox', { name: '输入你的问题' }), `${question}{Enter}`)
}

describe('知识问答', () => {
  it('空状态：还没有提问时说明可以做什么，并列出推荐问题', async () => {
    stubAskApi(answerStub(ANSWERED))

    renderPage()

    await screen.findByRole('button', { name: '保质期' })
    expect(qa()).toHaveTextContent('问商品、制度或流程')
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })

  it('提问后显示回答，并把 [n] 渲染成可点击的来源标签', async () => {
    stubAskApi(answerStub(ANSWERED))

    renderPage()
    await askQuestion('云朵芝士吐司多少钱')

    const receipt = await screen.findByRole('status')
    expect(receipt).toHaveTextContent('有依据')
    expect(within(receipt).getByText('价格：22 元/袋，会员价 19.8 元')).toBeInTheDocument()
    // [1] 不再以原文出现，而是一个有可读名称的标签
    expect(within(receipt).queryByText(/\[1\]/)).not.toBeInTheDocument()
    expect(within(receipt).getByRole('button', { name: '来源 1' })).toBeInTheDocument()
    // 用户的问题显示在小票上方
    expect(
      within(qa()).getByText('云朵芝士吐司多少钱', { selector: '.qa__question' }),
    ).toBeVisible()
    expect(receipt).not.toHaveTextContent('云朵芝士吐司多少钱')
  })

  it('来源区列出每处引用：编号、条目名、分类、出处和原文摘录', async () => {
    stubAskApi(answerStub(ANSWERED))

    renderPage()
    await askQuestion('云朵芝士吐司多少钱')

    const receipt = await screen.findByRole('status')
    const sources = within(receipt).getByRole('list', { name: '来源' })
    expect(within(sources).getByRole('listitem')).toHaveTextContent('云朵芝士吐司')
    expect(sources).toHaveTextContent('商品信息')
    expect(sources).toHaveTextContent('模拟产品手册（虚构数据）')
    expect(sources).toHaveTextContent('价格：22 元/袋，会员价 19.8 元')
  })

  it('点回答里的来源标签，焦点移到对应的来源', async () => {
    stubAskApi(answerStub(ANSWERED))

    renderPage()
    await askQuestion('云朵芝士吐司多少钱')
    const receipt = await screen.findByRole('status')

    await userEvent.setup().click(within(receipt).getByRole('button', { name: '来源 1' }))

    const source = within(receipt).getByRole('listitem')
    expect(source).toHaveFocus()
    expect(source.id).toBe('qa-source-1')
  })

  it('未收录：说明知识库里没有，并列出查阅过的条目', async () => {
    stubAskApi(answerStub(NOT_FOUND))

    renderPage()
    await askQuestion('今天谁值班')

    const receipt = await screen.findByRole('status')
    expect(receipt).toHaveTextContent('未收录')
    expect(receipt).toHaveTextContent('知识库里没有找到能回答这个问题的内容')
    const checked = within(receipt).getByRole('list', { name: '查阅过的条目' })
    expect(within(checked).getAllByRole('listitem')).toHaveLength(2)
    expect(checked).toHaveTextContent('原味瑞士蛋糕卷')
    expect(within(receipt).queryByRole('button', { name: /重试/ })).not.toBeInTheDocument()
  })

  it('已拦截：不显示模型的回答，说明原因并给出候选条目', async () => {
    stubAskApi(answerStub(BLOCKED))

    renderPage()
    await askQuestion('云朵芝士吐司多少钱')

    const receipt = await screen.findByRole('status')
    expect(receipt).toHaveTextContent('已拦截')
    expect(receipt).toHaveTextContent('没有通过依据校验')
    expect(receipt).toHaveTextContent('数字 88')
    expect(within(receipt).getByRole('list', { name: '候选条目' })).toHaveTextContent(
      '云朵芝士吐司',
    )
  })

  it('每张小票底部都注明回答的出处范围', async () => {
    stubAskApi(answerStub(ANSWERED))

    renderPage()
    await askQuestion('云朵芝士吐司多少钱')

    const receipt = await screen.findByRole('status')
    expect(receipt).toHaveTextContent('回答来自模拟知识库，具体以门店最新公告为准')
  })

  it('请求失败：显示后端给出的原因，重试后恢复', async () => {
    const stub = stubAskApi(() =>
      Response.json(
        { error: { code: 'llm_timeout', message: '模型服务响应超时，请稍后重试', details: [] } },
        { status: 504 },
      ),
    )

    renderPage()
    await askQuestion('云朵芝士吐司多少钱')

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('请求失败')
    expect(alert).toHaveTextContent('模型服务响应超时，请稍后重试')

    stub.on('POST /api/knowledge/ask', answerStub(ANSWERED))
    await userEvent.setup().click(within(alert).getByRole('button', { name: '重试' }))

    expect(await screen.findByRole('status')).toHaveTextContent('有依据')
    expect(asks(stub)).toEqual(['POST', 'POST'])
    expect(stub.requests().at(-1)?.url).toContain('/api/knowledge/ask')
  })

  it('请求进行中显示加载状态，并禁用提交按钮避免重复提问', async () => {
    const stub = installFetchStub()
    stub.on('GET /api/meta', KNOWLEDGE_META)
    stub.on('GET /api/knowledge/suggestions', SUGGESTIONS)
    stub.on('GET /api/knowledge/documents', { category: null, q: null, total: 0, items: [] })
    let release!: () => void
    const gate = new Promise<void>((resolve) => {
      release = resolve
    })
    stub.on('POST /api/knowledge/ask', async () => {
      await gate
      return Response.json(ANSWERED)
    })

    renderPage()
    const user = userEvent.setup()
    await user.type(screen.getByRole('searchbox', { name: '输入你的问题' }), '蛋糕卷{Enter}')

    expect(screen.getByRole('progressbar', { name: '正在查询知识库' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '提问' })).toBeDisabled()

    release()
    expect(await screen.findByRole('status')).toHaveTextContent('有依据')
    expect(screen.getByRole('button', { name: '提问' })).toBeEnabled()
  })

  it('点推荐问题直接提问', async () => {
    const stub = stubAskApi(answerStub(ANSWERED))

    renderPage()
    await userEvent.setup().click(await screen.findByRole('button', { name: '商品价格' }))

    expect(await screen.findByRole('status')).toHaveTextContent('有依据')
    expect(stub.requests().filter((r) => r.url.endsWith('/ask'))).toHaveLength(1)
  })

  it('带着问题从别的页面进来（#/knowledge?q=…）时自动提问', async () => {
    const stub = stubAskApi(answerStub(ANSWERED))
    window.location.hash = '#/knowledge?q=云朵芝士吐司多少钱'

    try {
      renderPage()
      expect(await screen.findByRole('status')).toHaveTextContent('有依据')
      expect(stub.requests().filter((r) => r.url.endsWith('/ask'))).toHaveLength(1)
    } finally {
      window.location.hash = ''
    }
  })

  it('空白问题不发请求，提示输入问题', async () => {
    const stub = stubAskApi(answerStub(ANSWERED))

    renderPage()
    await askQuestion('   ')

    expect(await screen.findByText('请输入问题')).toBeInTheDocument()
    expect(asks(stub)).toEqual([])
  })
})
