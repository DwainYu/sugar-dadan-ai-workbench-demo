import type { Schemas } from '../shared/api/client'

/** 与后端 Mock 模式下的真实响应保持一致的样例数据。 */
export const META: Schemas['MetaResponse'] = {
  app_name: '糖大丹门店 AI 工作台',
  version: '0.1.0',
  environment: 'demo',
  llm: { provider: 'mock', model: 'mock-simulator-v1', is_mock: true },
  knowledge: { document_count: 0, categories: [] },
  disclaimer:
    '本项目为个人作品集演示。所有门店、商品、价格、活动与制度均为虚构数据，不是糖大丹官方产品。',
}
