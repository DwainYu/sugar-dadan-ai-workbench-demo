import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import App from './App'
import { installFetchStub } from './test/fetchStub'
import { META } from './test/fixtures'

const banner = () => screen.getByRole('banner')

/** 推进虚拟时间，并等这段时间内触发的请求与界面更新全部完成。 */
const elapse = (ms: number) =>
  act(async () => {
    await vi.advanceTimersByTimeAsync(ms)
  })

describe('应用外壳', () => {
  it('标明这是演示项目，并显示当前是 Mock 模式', async () => {
    installFetchStub().on('GET /api/meta', META)

    render(<App />)

    expect(await within(banner()).findByText('Mock 模式')).toBeInTheDocument()
    expect(within(banner()).getByText(/个人作品集项目/)).toBeInTheDocument()
  })

  it('连接真实模型时显示服务商和模型名，而不是 Mock', async () => {
    installFetchStub().on('GET /api/meta', {
      ...META,
      llm: { provider: 'anthropic', model: 'claude-sonnet-5-5', is_mock: false },
    })

    render(<App />)

    expect(await within(banner()).findByText(/anthropic\/claude-sonnet-5-5/)).toBeInTheDocument()
    expect(within(banner()).queryByText('Mock 模式')).not.toBeInTheDocument()
  })

  it('启动时后端还没就绪：先自动重试，不急着报错', async () => {
    vi.useFakeTimers()
    const stub = installFetchStub()
    stub.on('GET /api/meta', META)
    stub.failNetwork(2)

    render(<App />)
    await elapse(0)

    expect(screen.getByText('后端正在启动，请稍候…')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()

    await elapse(5000)

    expect(within(banner()).getByText('Mock 模式')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(screen.queryByText('后端正在启动，请稍候…')).not.toBeInTheDocument()
    expect(stub.requests().filter((request) => request.url.endsWith('/api/meta'))).toHaveLength(3)
  })

  it('后端一直连不上时说明原因，手动重试成功后恢复', async () => {
    vi.useFakeTimers()
    const stub = installFetchStub()
    stub.failNetwork()

    render(<App />)
    await elapse(10_000)

    expect(screen.getByRole('alert')).toHaveTextContent('连不上后端服务')
    expect(within(banner()).getByText('后端未连接')).toBeInTheDocument()
    expect(screen.queryByText('后端正在启动，请稍候…')).not.toBeInTheDocument()

    // 模拟用户操作时回到真实时间：user-event 的点击依赖真实计时器
    vi.useRealTimers()
    const user = userEvent.setup()
    stub.on('GET /api/meta', META)
    stub.recoverNetwork()
    await user.click(screen.getByRole('button', { name: '重试' }))

    expect(await screen.findByText('Mock 模式')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})
