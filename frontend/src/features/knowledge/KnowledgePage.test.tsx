import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { installFetchStub, type FetchStub, type Responder } from '../../test/fetchStub'
import { KNOWLEDGE_DOCUMENTS, KNOWLEDGE_META } from '../../test/fixtures'
import { MetaProvider } from '../../shared/meta/MetaProvider'
import { KnowledgePage } from './KnowledgePage'

/**
 * 按真实接口的语义模拟：分类精确筛选；关键词出现在标题、关键词或摘要里才算命中，
 * 命中的条目带 matched_terms，没有命中的不返回。
 */
const listDocuments: Responder = (request) => {
  const params = new URL(request.url).searchParams
  const category = params.get('category')
  const q = params.get('q') ?? ''
  const items = KNOWLEDGE_DOCUMENTS.filter(
    (item) =>
      (category === null || item.category === category) &&
      [item.title, ...item.keywords, item.summary].some((text) => text.includes(q)),
  ).map((item) => ({ ...item, matched_terms: q ? [q] : [] }))
  return Response.json({ category, q: q || null, total: items.length, items })
}

/** 按真实接口的语义模拟知识库接口：分类精确筛选；搜索时只有命中的条目带 matched_terms。 */
function stubKnowledgeApi(): FetchStub {
  const stub = installFetchStub()
  stub.on('GET /api/meta', KNOWLEDGE_META)
  stub.on('GET /api/knowledge/documents', listDocuments)
  for (const document of KNOWLEDGE_DOCUMENTS) {
    stub.on(`GET /api/knowledge/documents/${document.id}`, {
      ...document,
      details: [`《${document.title}》的明细第一行`, '明细第二行'],
    })
  }
  return stub
}

const renderPage = () =>
  render(
    <MetaProvider>
      <KnowledgePage />
    </MetaProvider>,
  )

/** 知识库区域。jsdom 不把带名称的 <section> 暴露为 landmark，所以按标题的 id 定位。 */
const rail = () => document.getElementById('kb-title')!.closest('section')!

const lastDocumentsRequest = (stub: FetchStub) =>
  new URL(
    stub
      .requests()
      .filter((request) => new URL(request.url).pathname === '/api/knowledge/documents')
      .at(-1)!.url,
  )

describe('知识库浏览', () => {
  it('列出全部条目，每条都注明来源为模拟', async () => {
    stubKnowledgeApi()

    renderPage()
    await within(rail()).findByText('葡式蛋挞')

    const items = within(rail()).getAllByRole('listitem')
    expect(items).toHaveLength(KNOWLEDGE_DOCUMENTS.length)
    expect(within(rail()).getByText('共 4 条')).toBeInTheDocument()
    expect(items[0]).toHaveTextContent('商品')
    expect(items[0]).toHaveTextContent('模拟产品手册（虚构数据）')
    // 没有搜索就不显示命中词
    expect(within(rail()).queryByText(/命中：/)).not.toBeInTheDocument()
  })

  it('点分类后只显示该分类的条目', async () => {
    const stub = stubKnowledgeApi()

    renderPage()
    await within(rail()).findByText('葡式蛋挞')

    await userEvent.setup().click(screen.getByRole('radio', { name: /食品安全/ }))

    expect(await within(rail()).findByText('手部卫生与手套使用')).toBeInTheDocument()
    expect(within(rail()).queryByText('葡式蛋挞')).not.toBeInTheDocument()
    expect(lastDocumentsRequest(stub).searchParams.get('category')).toBe('safety')
  })

  it('搜索时把关键词发给后端，并显示命中的词', async () => {
    const stub = stubKnowledgeApi()

    renderPage()
    await within(rail()).findByText('葡式蛋挞')

    await userEvent
      .setup()
      .type(screen.getByRole('searchbox', { name: '搜索知识库' }), '冷藏{Enter}')

    expect(await within(rail()).findByText('海盐泡芙')).toBeInTheDocument()
    expect(within(rail()).queryByText('葡式蛋挞')).not.toBeInTheDocument()
    expect(within(rail()).getAllByText('命中：冷藏')).toHaveLength(2)
    expect(lastDocumentsRequest(stub).searchParams.get('q')).toBe('冷藏')
  })

  it('展开条目后从后端取回全文', async () => {
    const stub = stubKnowledgeApi()

    renderPage()
    await within(rail()).findByText('葡式蛋挞')

    await userEvent.setup().click(within(rail()).getByText('葡式蛋挞'))

    expect(await within(rail()).findByText('《葡式蛋挞》的明细第一行')).toBeInTheDocument()
    expect(
      stub
        .requests()
        .some((request) => request.url.endsWith('/api/knowledge/documents/product-egg-tart')),
    ).toBe(true)
  })

  it('没有结果时说明原因，清除筛选后恢复', async () => {
    stubKnowledgeApi()

    renderPage()
    await within(rail()).findByText('葡式蛋挞')

    const user = userEvent.setup()
    const searchBox = () => screen.getByRole('searchbox', { name: '搜索知识库' })
    await user.type(searchBox(), '泡芙{Enter}')
    expect(await within(rail()).findByText('海盐泡芙')).toBeInTheDocument()

    // 再搜一个知识库里没有的词
    await user.type(searchBox(), '不存在{Enter}')

    expect(await within(rail()).findByText(/没有找到相关的知识条目/)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: '清除筛选' }))

    expect(await within(rail()).findByText('葡式蛋挞')).toBeInTheDocument()
    expect(screen.queryByText(/没有找到相关的知识条目/)).not.toBeInTheDocument()
  })

  it('读取失败时显示后端给出的信息，重试后恢复', async () => {
    const stub = installFetchStub()
    stub.on('GET /api/meta', KNOWLEDGE_META)
    stub.on('GET /api/knowledge/documents', () =>
      Response.json(
        { error: { code: 'internal_error', message: '服务出现未预期的错误', details: [] } },
        { status: 500 },
      ),
    )

    renderPage()

    expect(await screen.findByRole('alert')).toHaveTextContent('服务出现未预期的错误')

    // 后端恢复：同一路径改回正常响应，再点重试
    stub.on('GET /api/knowledge/documents', listDocuments)
    await userEvent.setup().click(screen.getByRole('button', { name: '重试' }))

    expect(await within(rail()).findAllByRole('listitem')).toHaveLength(KNOWLEDGE_DOCUMENTS.length)
  })

  it('读取过程中显示加载状态', async () => {
    const stub = installFetchStub()
    stub.on('GET /api/meta', KNOWLEDGE_META)
    let release!: () => void
    const gate = new Promise<void>((resolve) => {
      release = resolve
    })
    stub.on('GET /api/knowledge/documents', async () => {
      await gate
      return Response.json({ category: null, q: null, total: 0, items: [] })
    })

    renderPage()

    expect(screen.getByRole('progressbar', { name: '正在读取知识库' })).toBeInTheDocument()

    release()
    expect(await screen.findByText(/没有找到相关的知识条目/)).toBeInTheDocument()
  })
})
