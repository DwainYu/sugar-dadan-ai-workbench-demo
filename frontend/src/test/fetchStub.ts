import { vi } from 'vitest'

export type Responder = (request: Request) => Response | Promise<Response>

export interface FetchStub {
  /** 为「方法 + 路径」预设响应；值可以是响应体，或一个返回 Response 的函数。 */
  on(key: string, response: unknown | Responder): void
  /** 模拟网络层直接失败（后端未启动、断网）。传入次数时只失败前几次，之后恢复正常。 */
  failNetwork(times?: number): void
  /** 网络恢复，之后的请求按预设响应。 */
  recoverNetwork(): void
  requests(): Request[]
}

/**
 * 在网络边界替换 fetch：只有预设过的请求才会成功，其余一律报错，
 * 这样测试里不会悄悄依赖到真实后端。
 */
export function installFetchStub(): FetchStub {
  const responders = new Map<string, Responder>()
  const seen: Request[] = []
  let networkFailures = 0

  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(input instanceof Request ? input.url : String(input), 'http://localhost')
    const request = new Request(url, init)
    seen.push(request)
    if (networkFailures > 0) {
      networkFailures -= 1
      throw new TypeError('Failed to fetch')
    }
    const respond = responders.get(`${request.method} ${url.pathname}`)
    if (!respond) throw new Error(`测试没有为 ${request.method} ${url.pathname} 预设响应`)
    return respond(request)
  })

  vi.stubGlobal('fetch', fetchMock)

  return {
    on(key, response) {
      responders.set(
        key,
        typeof response === 'function' ? (response as Responder) : () => Response.json(response),
      )
    },
    failNetwork(times = Number.POSITIVE_INFINITY) {
      networkFailures = times
    },
    recoverNetwork() {
      networkFailures = 0
    },
    requests: () => seen,
  }
}
