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

type DocumentSummary = Schemas['DocumentSummary']

/**
 * 知识库浏览接口的样例数据，取自模拟知识库中的四个条目（摘要略作缩短）。
 * matched_terms 只在搜索时出现；这里的固定值模拟搜索“冷藏”后各条目的命中情况。
 */
export const KNOWLEDGE_DOCUMENTS: DocumentSummary[] = [
  {
    id: 'product-egg-tart',
    title: '葡式蛋挞',
    category: 'products',
    category_name: '商品信息',
    kind: 'product',
    keywords: ['蛋挞', '葡式蛋挞', '下午茶'],
    summary: '葡式蛋挞：5 元/个，2 个 10 元，常温保质期 1 天。',
    source: '模拟产品手册（虚构数据）',
    updated_at: '2026-11-10',
    matched_terms: [],
  },
  {
    id: 'product-sea-salt-puff',
    title: '海盐泡芙',
    category: 'products',
    category_name: '商品信息',
    kind: 'product',
    keywords: ['泡芙', '海盐泡芙', '冷藏甜品'],
    summary: '海盐泡芙：每盒 2 个，售价 15 元，冷藏保质期 1 天。',
    source: '模拟产品手册（虚构数据）',
    updated_at: '2026-11-10',
    matched_terms: ['冷藏'],
  },
  {
    id: 'safety-hand-hygiene',
    title: '手部卫生与手套使用',
    category: 'safety',
    category_name: '食品安全',
    kind: 'procedure',
    keywords: ['洗手', '手部卫生', '手套', '戴手套', '一次性手套'],
    summary: '接触食品前、如厕后、接触钱款或垃圾后必须洗手，揉搓不少于 20 秒。',
    source: '模拟食品安全管理制度（虚构数据）',
    updated_at: '2026-11-20',
    matched_terms: [],
  },
  {
    id: 'safety-fridge-temperature',
    title: '冷藏展示柜温度记录',
    category: 'safety',
    category_name: '食品安全',
    kind: 'procedure',
    keywords: ['温度记录', '冷藏柜', '展示柜温度', '冷链温度', '冷藏温度'],
    summary: '冷藏展示柜温度应保持在 0–4 ℃，超过 4 ℃ 立即转存商品并报修。',
    source: '模拟食品安全管理制度（虚构数据）',
    updated_at: '2026-11-20',
    matched_terms: ['冷藏'],
  },
]

/** 运行信息样例：带知识库分类计数，对应上面的 KNOWLEDGE_DOCUMENTS。 */
export const KNOWLEDGE_META: Schemas['MetaResponse'] = {
  ...META,
  knowledge: {
    document_count: KNOWLEDGE_DOCUMENTS.length,
    categories: [
      { code: 'products', name: '商品信息', count: 2 },
      { code: 'safety', name: '食品安全', count: 2 },
    ],
  },
}
