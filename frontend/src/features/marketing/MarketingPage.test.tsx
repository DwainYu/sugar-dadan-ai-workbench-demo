import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { Schemas } from '../../shared/api/client'
import { installFetchStub, type FetchStub, type Responder } from '../../test/fetchStub'
import { KNOWLEDGE_META } from '../../test/fixtures'
import { MetaProvider } from '../../shared/meta/MetaProvider'
import { MarketingPage } from './MarketingPage'

type Scene = Schemas['SceneResponse']
type CatalogItem = Schemas['CatalogItem']
type GenerateResponse = Schemas['GenerateResponse']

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

const PASSED: GenerateResponse = {
  scene: 'moments',
  text: '云朵芝士吐司，每袋 6 片。22 元/袋，会员价 19.8 元。',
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
}

const NEEDS_REVIEW: GenerateResponse = {
  ...PASSED,
  text: '今日特价 9.9 元！',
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
  repaired: false,
}

function stubApi(reply: Responder = () => Response.json(PASSED)): FetchStub {
  const stub = installFetchStub()
  stub.on('GET /api/meta', KNOWLEDGE_META)
  stub.on('GET /api/marketing/scenes', SCENES)
  stub.on('GET /api/marketing/style-options', STYLE)
  stub.on('GET /api/marketing/catalog', [TOAST])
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

describe('文案助手', () => {
  it('空状态：说明该做什么，并列出三种场景', async () => {
    stubApi()
    renderPage()

    await screen.findByRole('radio', { name: '社群推广' })
    expect(sheet()).toHaveTextContent('还没有文案')
    expect(screen.getByRole('radio', { name: '朋友圈' })).toBeChecked()
    expect(screen.getByRole('radio', { name: '短视频脚本' })).toBeInTheDocument()
  })

  it('填写商品名称后生成，文案显示在黄油纸上', async () => {
    stubApi()
    renderPage()
    await screen.findByRole('button', { name: '生成文案' })

    await userEvent.setup().type(screen.getByRole('textbox', { name: '商品名称' }), '云朵芝士吐司')
    await clickGenerate()

    const paper = await screen.findByTestId('copy-text')
    expect(paper).toHaveTextContent('云朵芝士吐司，每袋 6 片。')
    expect(sheet()).toHaveTextContent('校验通过')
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

  it('文案需要核对时：标出未核实的内容，并说明复制前要逐项核对', async () => {
    stubApi(() => Response.json(NEEDS_REVIEW))
    renderPage()
    await screen.findByRole('button', { name: '生成文案' })

    await userEvent.setup().type(screen.getByRole('textbox', { name: '商品名称' }), '云朵芝士吐司')
    await clickGenerate()

    const panel = await screen.findByRole('region', { name: '校验结果' })
    expect(panel).toHaveTextContent('需要核对')
    expect(panel).toHaveTextContent('价格「9.9 元」不在你填写的信息里')
    expect(sheet()).toHaveTextContent('复制前请逐项核对价格和优惠')
  })

  it('修正过一次才通过的文案会注明', async () => {
    stubApi(() => Response.json({ ...PASSED, repaired: true }))
    renderPage()
    await screen.findByRole('button', { name: '生成文案' })

    await userEvent.setup().type(screen.getByRole('textbox', { name: '商品名称' }), '云朵芝士吐司')
    await clickGenerate()

    expect(await screen.findByTestId('copy-text')).toBeInTheDocument()
    expect(sheet()).toHaveTextContent('模型第一次写的文案含有没有依据的内容，已自动修正一次')
  })

  it('生成中显示加载状态并禁用按钮', async () => {
    const stub = installFetchStub()
    stub.on('GET /api/meta', KNOWLEDGE_META)
    stub.on('GET /api/marketing/scenes', SCENES)
    stub.on('GET /api/marketing/style-options', STYLE)
    stub.on('GET /api/marketing/catalog', [TOAST])
    let release!: () => void
    const gate = new Promise<void>((resolve) => {
      release = resolve
    })
    stub.on('POST /api/marketing/generate', async () => {
      await gate
      return Response.json(PASSED)
    })
    renderPage()
    await screen.findByRole('button', { name: '生成文案' })
    await userEvent.setup().type(screen.getByRole('textbox', { name: '商品名称' }), '云朵芝士吐司')

    await clickGenerate()

    expect(screen.getByRole('progressbar', { name: '正在生成文案' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '生成文案' })).toBeDisabled()

    release()
    expect(await screen.findByTestId('copy-text')).toBeInTheDocument()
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

    stub.on('POST /api/marketing/generate', () => Response.json(PASSED))
    await userEvent.setup().click(within(alert).getByRole('button', { name: '重试' }))

    expect(await screen.findByTestId('copy-text')).toBeInTheDocument()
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
    stub.on('POST /api/marketing/generate', () => Response.json(PASSED))
    renderPage()
    await screen.findByRole('button', { name: '生成文案' })

    expect(await screen.findByText(/商品目录暂时读取不到/)).toBeInTheDocument()
    expect(screen.queryByRole('combobox', { name: '从商品目录带入' })).not.toBeInTheDocument()

    await userEvent.setup().type(screen.getByRole('textbox', { name: '商品名称' }), '吐司')
    await clickGenerate()
    expect(await screen.findByTestId('copy-text')).toBeInTheDocument()
  })
})
