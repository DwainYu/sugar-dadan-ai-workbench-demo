/** 文案助手的共享类型与表单初始值。 */
import type { Schemas } from '../../shared/api/client'

/** 可带入文案表单的商品，来自后端 /marketing/catalog。 */
export type CatalogItem = Schemas['CatalogItem']

/** 表单里填写的事实清单，也就是文案唯一允许使用的内容。 */
export interface FactSheet {
  scene: string
  product_name: string
  price: string
  highlights: string[]
  offer: string
  period: string
  note: string
  tone: string
  length: string
}

export const EMPTY_FACTS: FactSheet = {
  scene: 'moments',
  product_name: '',
  price: '',
  highlights: [],
  offer: '',
  period: '',
  note: '',
  tone: 'friendly',
  length: 'standard',
}
