import { useEffect, useState, type ReactNode } from 'react'
import { ApiError, get } from '../api/client'
import { type Meta, MetaContext, type MetaState } from './metaContext'

/**
 * 后端比前端晚几秒启动是常态（npm run dev 同时拉起两个进程）。
 * 网络层连不上时按这些间隔自动重试，用完仍失败才提示用户。
 */
const RETRY_DELAYS_MS = [500, 1000, 1500, 2000]

/** 运行信息在应用级只请求，顶栏的模式标识和首页的环境说明共用。手动重试会重新请求。 */
export function MetaProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<MetaState>({ status: 'loading', retrying: false })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    let timer: number | undefined
    let retries = 0

    const load = () => {
      get<Meta>('/meta', { signal: controller.signal }).then(
        (meta) => setState({ status: 'ready', meta }),
        (error: unknown) => {
          if (controller.signal.aborted) return
          const delay = RETRY_DELAYS_MS[retries]
          if (error instanceof ApiError && error.code === 'network_error' && delay !== undefined) {
            retries += 1
            setState({ status: 'loading', retrying: true })
            timer = window.setTimeout(load, delay)
            return
          }
          setState({
            status: 'error',
            message: error instanceof Error ? error.message : '加载失败',
          })
        },
      )
    }

    load()
    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [attempt])

  /** 手动重试：先回到加载态，再重新请求。 */
  const reload = () => {
    setState({ status: 'loading', retrying: false })
    setAttempt((n) => n + 1)
  }

  return <MetaContext.Provider value={{ state, reload }}>{children}</MetaContext.Provider>
}
