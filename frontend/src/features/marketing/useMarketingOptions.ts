/**
 * 文案表单需要的三个只读数据源：场景、语气与篇幅、商品目录。
 * 三者互不依赖，各自失败各自处理——目录读不到不影响手写商品名称。
 */
import { useEffect, useState } from 'react'
import { get, type Schemas } from '../../shared/api/client'

export type Scene = Schemas['SceneResponse']
export type CatalogItem = Schemas['CatalogItem']
export type StyleOptions = Schemas['StyleOptions']

type Loaded<T> = { status: 'ready'; items: T[] } | { status: 'error'; message: string }

const DEFAULT_SCENES: Scene[] = [
  { code: 'moments', name: '朋友圈', suggested_length: 80, hint: '' },
  { code: 'group', name: '社群推广', suggested_length: 120, hint: '' },
  { code: 'video', name: '短视频脚本', suggested_length: 150, hint: '' },
]

const DEFAULT_STYLE: StyleOptions = {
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

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : '读取失败'
}

/** 场景与语气篇幅：读不到时退回一份与后端一致的本地定义，表单仍然可用。 */
export function useMarketingOptions() {
  const [scenes, setScenes] = useState<Scene[]>(DEFAULT_SCENES)
  const [style, setStyle] = useState<StyleOptions>(DEFAULT_STYLE)
  const [catalog, setCatalog] = useState<Loaded<CatalogItem>>({ status: 'ready', items: [] })
  const [catalogLoaded, setCatalogLoaded] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    const alive = () => !controller.signal.aborted

    get<Scene[]>('/marketing/scenes', { signal: controller.signal }).then(
      (body) => alive() && setScenes(body),
      () => alive() && undefined,
    )
    get<StyleOptions>('/marketing/style-options', { signal: controller.signal }).then(
      (body) => alive() && setStyle(body),
      () => alive() && undefined,
    )
    get<CatalogItem[]>('/marketing/catalog', { signal: controller.signal }).then(
      (body) => {
        if (!alive()) return
        setCatalog({ status: 'ready', items: body })
        setCatalogLoaded(true)
      },
      (error: unknown) => {
        if (!alive()) return
        setCatalog({ status: 'error', message: messageOf(error) })
        setCatalogLoaded(true)
      },
    )
    return () => controller.abort()
  }, [])

  return { scenes, style, catalog, catalogLoaded }
}
