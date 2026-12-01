/**
 * 接口调用封装：统一的超时、错误结构与类型。
 * 响应类型来自 contracts/openapi.json 生成的 schema.d.ts，接口一变编译期就会报错。
 */
import type { components } from './schema'

export type Schemas = components['schemas']

export interface FieldError {
  field: string
  message: string
}

/** 后端统一错误结构，或网络层失败（status 为 0）。 */
export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details: readonly FieldError[]

  constructor(status: number, code: string, message: string, details: readonly FieldError[] = []) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? '/api'
const REQUEST_TIMEOUT_MS = 60_000

/** 响应体不是统一错误结构时（例如网关返回的错误页），按状态码给出兜底说明。 */
const FALLBACK_BY_STATUS: Readonly<Record<number, readonly [string, string]>> = {
  404: ['not_found', '没有找到对应的内容'],
  422: ['validation_error', '提交的内容有误，请检查后重试'],
  502: ['llm_provider_error', '模型服务返回异常，请稍后重试'],
  504: ['llm_timeout', '模型服务响应超时，请稍后重试'],
}

/**
 * 开发代理或网关在后端不可达时会返回这几个状态码，且响应体不是后端的统一错误结构。
 * 这种情况说明请求根本没有到达后端，按网络失败处理（status 为 0）。
 */
const UNREACHABLE_STATUSES: ReadonlySet<number> = new Set([502, 503, 504])

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function parseErrorBody(
  value: unknown,
): { code: string; message: string; details: FieldError[] } | null {
  if (!isRecord(value) || !isRecord(value.error)) return null
  const { code, message, details } = value.error
  if (typeof code !== 'string' || typeof message !== 'string') return null
  const fields = Array.isArray(details)
    ? details.flatMap((item) =>
        isRecord(item) && typeof item.field === 'string' && typeof item.message === 'string'
          ? [{ field: item.field, message: item.message }]
          : [],
      )
    : []
  return { code, message, details: fields }
}

function parseJson(text: string): unknown {
  try {
    return JSON.parse(text)
  } catch {
    return undefined
  }
}

export interface RequestOptions {
  signal?: AbortSignal
}

async function send<T>(path: string, init: RequestInit, options: RequestOptions): Promise<T> {
  const timeout = AbortSignal.timeout(REQUEST_TIMEOUT_MS)
  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      signal: options.signal ? AbortSignal.any([options.signal, timeout]) : timeout,
      headers: { Accept: 'application/json', ...init.headers },
    })
  } catch (error) {
    if (options.signal?.aborted) throw error
    if (timeout.aborted) throw new ApiError(0, 'timeout', '请求超时，请稍后重试')
    throw new ApiError(0, 'network_error', '连不上后端服务，请确认后端已经启动')
  }

  if (response.status === 204) return undefined as T

  const text = await response.text()
  const body: unknown = text ? parseJson(text) : undefined
  if (!response.ok) {
    const parsed = parseErrorBody(body)
    if (!parsed && UNREACHABLE_STATUSES.has(response.status)) {
      throw new ApiError(0, 'network_error', '连不上后端服务，请确认后端已经启动')
    }
    const [code, message] = FALLBACK_BY_STATUS[response.status] ?? [
      'http_error',
      '请求没有成功，请稍后重试',
    ]
    throw new ApiError(
      response.status,
      parsed?.code ?? code,
      parsed?.message ?? message,
      parsed?.details ?? [],
    )
  }
  return body as T
}

const JSON_HEADERS = { 'Content-Type': 'application/json' } as const

export function get<T>(path: string, options: RequestOptions = {}): Promise<T> {
  return send<T>(path, { method: 'GET' }, options)
}

export function post<T>(path: string, body: unknown, options: RequestOptions = {}): Promise<T> {
  return send<T>(
    path,
    { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify(body) },
    options,
  )
}

export function patch<T>(path: string, body: unknown, options: RequestOptions = {}): Promise<T> {
  return send<T>(
    path,
    { method: 'PATCH', headers: JSON_HEADERS, body: JSON.stringify(body) },
    options,
  )
}

export function del<T>(path: string, options: RequestOptions = {}): Promise<T> {
  return send<T>(path, { method: 'DELETE' }, options)
}
