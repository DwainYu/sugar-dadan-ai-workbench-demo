import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { Schemas } from '../../shared/api/client'
import { installFetchStub, type FetchStub, type Responder } from '../../test/fetchStub'
import { KNOWLEDGE_META } from '../../test/fixtures'
import { MetaProvider } from '../../shared/meta/MetaProvider'
import { MarketingPage } from './MarketingPage'
import type { DraftResponse, DraftSummary } from './marketingApi'

type Scene = Schemas['SceneResponse']
type CatalogItem = Schemas['CatalogItem']

const SCENES: Scene[] = [
  { code: 'moments', name: '朋友圈', suggested_length: 80, hint: '两三句话，像随手发的一条动态' },
  { code: 'group', name: '社群推广', suggested_length: 120, hint: '面向群里的老顾客' },
  { code: 'video', name: '短视频脚本', suggested_length: 150, hint: '分镜头写成三行' },
]

const STYLE = {
  tones: [
    { code: 'friendly', name: '亲切' },
    { code: 'lively', name: '活泼' },
    { code: 'professional', name: '专业' },
  ],
  lengths: [
    { code: 'short', name: '精简' },
    { code: 'standard', name: '标准' },
    { code: 'detailed', name: '详细' },
  ],
}

const TOAST: CatalogItem = {
  document_id: 'product-yunduo-cheese-toast',
  name: '云朵芝士吐司',
  price: '22 元/袋，会员价 19.8 元',
  highlights: ['规格：400 克/袋，每袋 6 片', '过敏原：含小麦、牛奶、鸡蛋'],
  source: '模拟产品手册（虚构数据）',
}

const PASSED_TEXT = '云朵芝士吐司，每袋 6 片。22 元/袋，会员价 19.8 元。'

function makeDraft(over: Partial<DraftResponse> = {}): DraftResponse {
  return {
    id: 1,
    lineage_id: 'lineage-1',
    version: 1,
    scene: 'moments',
    tone: 'friendly',
    length: 'standard',
    text: PASSED_TEXT,
    status: 'passed',
    validation: { status: 'passed', issues: [] },
    repaired: false,
    facts: {
      product_name: '云朵芝士吐司',
      price: '22 元/袋，会员价 19.8 元',
      highlights: [],
      offer: '',
      period: '',
      note: '',
    },
    created_at: '2026-12-02T10:00:00+00:00',
    updated_at: '2026-12-02T10:00:00+00:00',
    ...over,
  }
}

function summarize(draft: DraftResponse): DraftSummary {
  return {
    id: draft.id,
    lineage_id: draft.lineage_id,
    version: draft.version,
    scene: draft.scene,
    product_name: draft.facts.product_name,
    status: draft.status,
    preview: draft.text.slice(0, 40),
    updated_at: draft.updated_at,
  }
}

const NEEDS_REVIEW_TEXT = '今日特价 9.9 元！'
const NEEDS_REVIEW: DraftResponse = makeDraft({
  text: NEEDS_REVIEW_TEXT,
  status: 'needs_review',
  validation: {
    status: 'needs_review',
    issues: [
      {
        kind: 'unverified',
        category: '价格',
        text: '9.9 元',
        message: '价格「9.9 元」不在你填写的信息里',
      },
    ],
  },
})

// 版本列表由各测试按需改写；默认空（页面认为没有历史）
let versions: DraftSummary[] = []

function stubApi(reply: Responder = () => Response.json(makeDraft())): FetchStub {
  const stub = installFetchStub()
  stub.on('GET /api/meta', KNOWLEDGE_META)
  stub.on('GET /api/marketing/scenes', SCENES)
  stub.on('GET /api/marketing/style-options', STYLE)
  stub.on('GET /api/marketing/catalog', [TOAST])
  stub.on('GET /api/marketing/drafts', () => Response.json(versions))
  stub.on('POST /api/marketing/generate', reply)
  return stub
}

function renderPage() {
  return render(
    <MetaProvider>
      <MarketingPage />
    </MetaProvider>,
  )
}

const generateRequests = (stub: FetchStub) =>
  stub.requests().filter((request) => request.url.endsWith('/api/marketing/generate'))

async function clickGenerate() {
  await userEvent.setup().click(screen.getByRole('button', { name: '生成文案' }))
}

/** 表单区域。jsdom 不把带名称的 <section> 暴露为 landmark，所以按标题的 id 定位。 */
const form = () => document.getElementById('facts-title')!.closest('form')!
const sheet = () => document.getElementById('copy-title')!.closest('section')!
const editor = () => screen.getByTestId('copy-text')
const copyTip = () => document.querySelector('.copy__tip')!

beforeEach(() => {
  versions = []
})

describe('文案助手', () => {
  it('空状态：说明该做什么，并列出三种场景', async () => {
    stubApi()
    renderPage()

    await screen.findByRole('radio', { name: '社群推广' })
    await waitFor(() => expect(sheet()).toHaveTextContent('还没有文案'))
    expect(screen.getByRole('radio', { name: '朋友圈' })).toBeChecked()
    expect(screen.getByRole('radio', { name: '短视频脚本' })).toBeInTheDocument()
  })

  it('填写商品名称后生成，文案显示在可编辑的气泡里', async () => {
    stubApi()
    renderPage()
    await screen.findByRole('button', { name: '生成文案' })

    await userEvent.setup().type(screen.getByRole('textbox', { name: '商品名称' }), '云朵芝士吐司')
    await clickGenerate()

    await waitFor(() => expect(editor()).toHaveValue(PASSED_TEXT))
    expect(sheet()).toHaveTextContent('校验通过')
    expect(sheet()).toHaveTextContent('第 1 版')
  })

  it('提交的内容就是表单里填写的事实', async () => {
    const stub = stubApi()
    renderPage()
    await screen.findByRole('button', { name: '生成文案' })
    const user = userEvent.setup()

    await user.type(screen.getByRole('textbox', { name: '商品名称' }), '云朵芝士吐司')
    await user.type(screen.getByRole('textbox', { name: '价格' }), '22 元/袋')
    await user.type(screen.getByRole('textbox', { name: '优惠' }), '周末满 50 元减 8 元')
    await user.click(screen.getByRole('radio', { name: '社群推广' }))
    await user.click(screen.getByRole('radio', { name: '活泼' }))
    await clickGenerate()

    await screen.findByTestId('copy-text')
    const request = generateRequests(stub)[0]
    expect(request).toBeDefined()
    expect(JSON.parse(await request!.text())).toEqual({
      scene: 'group',
      product_name: '云朵芝士吐司',
      price: '22 元/袋',
      highlights: [],
      offer: '周末满 50 元减 8 元',
      period: '',
      note: '',
      tone: 'lively',
      length: 'standard',
    })
  })

  it('从商品目录带入：商品名称和价格自动填好', async () => {
    stubApi()
    renderPage()

    const catalog = await screen.findByRole('combobox', { name: '从商品目录带入' })
    await userEvent.setup().selectOptions(catalog, 'product-yunduo-cheese-toast')

    expect(screen.getByRole('textbox', { name: '商品名称' })).toHaveValue('云朵芝士吐司')
    expect(screen.getByRole('textbox', { name: '价格' })).toHaveValue('22 元/袋，会员价 19.8 元')
  })

  it('文案需要核对时：标出未核实内容，勾选前不能复制', async () => {
    stubApi(() => Response.json(NEEDS_REVIEW))
    renderPage()
    await screen.findByRole('button', { name: '生成文案' })

    await userEvent.setup().type(screen.getByRole('textbox', { name: '商品名称' }), '云朵芝士吐司')
    await clickGenerate()

    const panel = await screen.findByRole('region', { name: '校验结果' })
    expect(panel).toHaveTextContent('需要核对')
    expect(panel).toHaveTextContent('价格「9.9 元」不在你填写的信息里')
    expect(sheet()).toHaveTextContent('复制前请逐项核对价格和优惠')
    expect(screen.getByRole('button', { name: '复制' })).toBeDisabled()

    await userEvent
      .setup()
      .click(screen.getByRole('checkbox', { name: '我已逐项核对过价格和优惠' }))
    expect(screen.getByRole('button', { name: '复制' })).toBeEnabled()
  })

  it('保存后正文变了，之前的核对勾选失效，要重新确认才能复制', async () => {
    const EDITED = '全场 5 折！欢迎到店！'
    const afterSave = makeDraft({
      text: EDITED,
      status: 'needs_review',
      validation: { status: 'needs_review', issues: NEEDS_REVIEW.validation.issues },
    })
    const stub = stubApi(() => Response.json(NEEDS_REVIEW))
    stub.on('PATCH /api/marketing/drafts/1', () => Response.json(afterSave))
    renderPage()
    await screen.findByRole('button', { name: '生成文案' })
    const user = userEvent.setup()

    await user.type(screen.getByRole('textbox', { name: '商品名称' }), '云朵芝士吐司')
    await clickGenerate()
    await waitFor(() => expect(editor()).toHaveValue(NEEDS_REVIEW_TEXT))

    // 先确认一次，复制可用
    await user.click(screen.getByRole('checkbox', { name: '我已逐项核对过价格和优惠' }))
    expect(screen.getByRole('button', { name: '复制' })).toBeEnabled()

    // 改写正文并保存，保存后仍是 needs_review，但内容已不是之前确认过的那段
    await user.clear(editor())
    await user.type(editor(), EDITED)
    await user.click(screen.getByRole('button', { name: '保存' }))
    await waitFor(() => expect(editor()).toHaveValue(EDITED))

    const checkbox = screen.getByRole('checkbox', { name: '我已逐项核对过价格和优惠' })
    expect(checkbox).not.toBeChecked()
    expect(screen.getByRole('button', { name: '复制' })).toBeDisabled()
  })

  it('修正过一次才通过的文案会注明', async () => {
    stubApi(() => Response.json(makeDraft({ repaired: true })))
    renderPage()
    await screen.findByRole('button', { name: '生成文案' })

    await userEvent.setup().type(screen.getByRole('textbox', { name: '商品名称' }), '云朵芝士吐司')
    await clickGenerate()

    expect(await screen.findByTestId('copy-text')).toBeInTheDocument()
    expect(sheet()).toHaveTextContent('模型第一次写的文案含有没有依据的内容，已自动修正一次')
  })

  it('编辑后显示"待保存后校验"，保存时重新校验并显示新状态', async () => {
    const stub = stubApi()
    stub.on('PATCH /api/marketing/drafts/1', () => Response.json(NEEDS_REVIEW))
    renderPage()
    await screen.findByRole('button', { name: '生成文案' })
    const user = userEvent.setup()

    await user.type(screen.getByRole('textbox', { name: '商品名称' }), '云朵芝士吐司')
    await clickGenerate()
    await waitFor(() => expect(editor()).toHaveValue(PASSED_TEXT))

    await user.clear(editor())
    await user.type(editor(), NEEDS_REVIEW_TEXT)
    expect(sheet()).toHaveTextContent('待保存后校验')
    expect(screen.getByRole('button', { name: '保存' })).toBeEnabled()

    await user.click(screen.getByRole('button', { name: '保存' }))

    await waitFor(() => expect(sheet()).toHaveTextContent('需要核对'))
    const patch = stub.requests().find((request) => request.method === 'PATCH')
    expect(patch).toBeDefined()
    expect(JSON.parse(await patch!.text())).toEqual({ text: NEEDS_REVIEW_TEXT })
  })

  it('重新生成产生下一个版本，并出现在历史版本里', async () => {
    const stub = stubApi()
    const v2 = makeDraft({ id: 2, version: 2 })
    stub.on('POST /api/marketing/drafts/1/regenerate', () => Response.json(v2))
    renderPage()
    await screen.findByRole('button', { name: '生成文案' })
    const user = userEvent.setup()

    await user.type(screen.getByRole('textbox', { name: '商品名称' }), '云朵芝士吐司')
    await clickGenerate()
    await waitFor(() => expect(editor()).toHaveValue(PASSED_TEXT))

    versions = [summarize(v2), summarize(makeDraft())]
    await user.click(screen.getByRole('button', { name: '重新生成' }))

    await waitFor(() => expect(sheet()).toHaveTextContent('第 2 版'))
    expect(screen.getByRole('button', { name: '第 2 版（当前）' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '第 1 版' })).toBeInTheDocument()
    expect(sheet()).toHaveTextContent('已生成第 2 版')
  })

  it('切换历史版本：显示被选中的那一版正文', async () => {
    const stub = stubApi()
    const v2 = makeDraft({ id: 2, version: 2, text: '第二版的文案。' })
    stub.on('POST /api/marketing/drafts/1/regenerate', () => Response.json(v2))
    stub.on('GET /api/marketing/drafts/1', () => Response.json(makeDraft()))
    renderPage()
    await screen.findByRole('button', { name: '生成文案' })
    const user = userEvent.setup()

    await user.type(screen.getByRole('textbox', { name: '商品名称' }), '云朵芝士吐司')
    await clickGenerate()
    await waitFor(() => expect(editor()).toHaveValue(PASSED_TEXT))

    versions = [summarize(v2), summarize(makeDraft())]
    await user.click(screen.getByRole('button', { name: '重新生成' }))
    await waitFor(() => expect(editor()).toHaveValue('第二版的文案。'))

    await user.click(screen.getByRole('button', { name: '第 1 版' }))

    await waitFor(() => expect(editor()).toHaveValue(PASSED_TEXT))
    expect(sheet()).toHaveTextContent('第 1 版')
  })

  it('复制成功：写入剪贴板并显示"已复制"，按钮保持可用', async () => {
    const user = userEvent.setup()
    // user-event 在 setup 时会给 navigator.clipboard 装一个可用的桩，直接观察它的写入
    const writeText = vi.spyOn(navigator.clipboard, 'writeText')
    stubApi()
    renderPage()
    await screen.findByRole('button', { name: '生成文案' })

    await user.type(screen.getByRole('textbox', { name: '商品名称' }), '云朵芝士吐司')
    await user.click(screen.getByRole('button', { name: '生成文案' }))
    await waitFor(() => expect(editor()).toHaveValue(PASSED_TEXT))

    const button = screen.getByRole('button', { name: '复制' })
    await user.click(button)

    expect(writeText).toHaveBeenCalledWith(PASSED_TEXT)
    await waitFor(() => expect(copyTip()).toHaveTextContent('已复制'))
    expect(button).toBeEnabled()
  })

  it('没有剪贴板 API 时回退到 execCommand', async () => {
    const user = userEvent.setup()
    Object.defineProperty(navigator, 'clipboard', { value: undefined, configurable: true })
    const exec = vi.fn(() => true)
    Object.defineProperty(document, 'execCommand', { value: exec, configurable: true })
    stubApi()
    renderPage()
    await screen.findByRole('button', { name: '生成文案' })

    await user.type(screen.getByRole('textbox', { name: '商品名称' }), '云朵芝士吐司')
    await user.click(screen.getByRole('button', { name: '生成文案' }))
    await waitFor(() => expect(editor()).toHaveValue(PASSED_TEXT))

    await user.click(screen.getByRole('button', { name: '复制' }))

    expect(exec).toHaveBeenCalledWith('copy')
    await waitFor(() => expect(copyTip()).toHaveTextContent('已复制'))
  })

  it('清空历史：先确认，清空后回到空状态', async () => {
    const stub = stubApi()
    stub.on('DELETE /api/marketing/drafts', () => new Response(null, { status: 204 }))
    renderPage()
    await screen.findByRole('button', { name: '生成文案' })

    await userEvent.setup().type(screen.getByRole('textbox', { name: '商品名称' }), '云朵芝士吐司')
    await clickGenerate()
    await waitFor(() => expect(editor()).toHaveValue(PASSED_TEXT))

    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: '清空历史' }))
    await user.click(screen.getByRole('button', { name: '确认清空' }))

    await waitFor(() => expect(sheet()).toHaveTextContent('还没有文案'))
  })

  it('刷新后找回最近一次草稿', async () => {
    const draft = makeDraft({ text: '上次没写完的文案。' })
    versions = [summarize(draft)]
    const stub = stubApi()
    stub.on('GET /api/marketing/drafts/1', () => Response.json(draft))
    renderPage()

    await waitFor(() => expect(editor()).toHaveValue('上次没写完的文案。'))
  })

  it('生成中显示加载状态并禁用按钮', async () => {
    const stub = installFetchStub()
    stub.on('GET /api/meta', KNOWLEDGE_META)
    stub.on('GET /api/marketing/scenes', SCENES)
    stub.on('GET /api/marketing/style-options', STYLE)
    stub.on('GET /api/marketing/catalog', [TOAST])
    stub.on('GET /api/marketing/drafts', () => Response.json(versions))
    let release!: () => void
    const gate = new Promise<void>((resolve) => {
      release = resolve
    })
    stub.on('POST /api/marketing/generate', async () => {
      await gate
      return Response.json(makeDraft())
    })
    renderPage()
    await screen.findByRole('button', { name: '生成文案' })
    await userEvent.setup().type(screen.getByRole('textbox', { name: '商品名称' }), '云朵芝士吐司')

    await clickGenerate()

    expect(screen.getByRole('progressbar', { name: '正在生成文案' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '生成文案' })).toBeDisabled()

    release()
    await waitFor(() => expect(editor()).toHaveValue(PASSED_TEXT))
    expect(screen.getByRole('button', { name: '生成文案' })).toBeEnabled()
  })

  it('生成失败：显示原因，重试后恢复', async () => {
    const stub = stubApi(() =>
      Response.json(
        { error: { code: 'llm_timeout', message: '模型服务响应超时，请稍后重试', details: [] } },
        { status: 504 },
      ),
    )
    renderPage()
    await screen.findByRole('button', { name: '生成文案' })
    await userEvent.setup().type(screen.getByRole('textbox', { name: '商品名称' }), '云朵芝士吐司')
    await clickGenerate()

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('模型服务响应超时')

    stub.on('POST /api/marketing/generate', () => Response.json(makeDraft()))
    await userEvent.setup().click(within(alert).getByRole('button', { name: '重试' }))

    await waitFor(() => expect(editor()).toHaveValue(PASSED_TEXT))
    expect(generateRequests(stub)).toHaveLength(2)
  })

  it('后端指出某个字段有问题时，错误显示在对应字段下', async () => {
    stubApi(() =>
      Response.json(
        {
          error: {
            code: 'validation_error',
            message: '提交的内容有误，请检查后重试',
            details: [{ field: 'price', message: '最多 120 个字符' }],
          },
        },
        { status: 422 },
      ),
    )
    renderPage()
    await screen.findByRole('button', { name: '生成文案' })
    await userEvent.setup().type(screen.getByRole('textbox', { name: '商品名称' }), '吐司')
    await clickGenerate()

    expect(await screen.findByText('最多 120 个字符')).toHaveAttribute('id', 'price-error')
    expect(screen.getByRole('textbox', { name: '价格' })).toHaveAttribute(
      'aria-describedby',
      'price-error',
    )
  })

  it('场景切换后，表单显示该场景的填写提示', async () => {
    stubApi()
    renderPage()

    await userEvent.setup().click(await screen.findByRole('radio', { name: '短视频脚本' }))

    await waitFor(() => expect(form()).toHaveTextContent('分镜头写成三行'))
  })

  it('目录读取失败不影响手动填写', async () => {
    const stub = installFetchStub()
    stub.on('GET /api/meta', KNOWLEDGE_META)
    stub.on('GET /api/marketing/scenes', SCENES)
    stub.on('GET /api/marketing/style-options', STYLE)
    stub.on('GET /api/marketing/catalog', () => Response.json({}, { status: 500 }))
    stub.on('GET /api/marketing/drafts', () => Response.json(versions))
    stub.on('POST /api/marketing/generate', () => Response.json(makeDraft()))
    renderPage()
    await screen.findByRole('button', { name: '生成文案' })

    expect(await screen.findByText(/商品目录暂时读取不到/)).toBeInTheDocument()
    expect(screen.queryByRole('combobox', { name: '从商品目录带入' })).not.toBeInTheDocument()

    await userEvent.setup().type(screen.getByRole('textbox', { name: '商品名称' }), '吐司')
    await clickGenerate()
    await waitFor(() => expect(editor()).toHaveValue(PASSED_TEXT))
  })
})
