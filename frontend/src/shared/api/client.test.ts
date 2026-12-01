import { describe, expect, it } from 'vitest'
import { installFetchStub } from '../../test/fetchStub'
import { get, post } from './client'

describe('接口客户端的错误归类', () => {
  it('开发代理或网关在后端不可达时返回 502：按「连不上后端」处理', async () => {
    installFetchStub().on('GET /api/meta', () => new Response('Bad Gateway', { status: 502 }))

    await expect(get('/meta')).rejects.toMatchObject({ status: 0, code: 'network_error' })
  })

  it('后端自己返回的 502：保留状态码、错误码和字段明细', async () => {
    installFetchStub().on(
      'POST /api/example',
      () =>
        new Response(
          JSON.stringify({
            error: {
              code: 'llm_provider_error',
              message: '模型服务返回异常，请稍后重试',
              details: [{ field: 'question', message: '示例' }],
            },
          }),
          { status: 502, headers: { 'Content-Type': 'application/json' } },
        ),
    )

    await expect(post('/example', {})).rejects.toMatchObject({
      status: 502,
      code: 'llm_provider_error',
      message: '模型服务返回异常，请稍后重试',
      details: [{ field: 'question', message: '示例' }],
    })
  })

  it('成功响应原样返回解析后的 JSON', async () => {
    installFetchStub().on('GET /api/health', { status: 'ok' })

    await expect(get<{ status: string }>('/health')).resolves.toEqual({ status: 'ok' })
  })
})
