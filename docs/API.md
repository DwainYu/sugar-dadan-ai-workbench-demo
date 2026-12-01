# 接口说明

后端是 FastAPI 应用，运行时可用交互式文档：<http://localhost:8000/api/docs>。
机器可读契约： [`contracts/openapi.json`](../contracts/openapi.json)（前端类型由它生成）。

所有接口挂在 `/api` 前缀下。错误响应统一为：

```json
{ "error": { "code": "validation_error", "message": "提交的内容有误，请检查后重试", "details": [{ "field": "product_name", "message": "请填写商品名称" }] } }
```

| HTTP | code | 场景 |
| --- | --- | --- |
| 404 | `not_found` | 资源不存在（如草稿 id） |
| 422 | `validation_error` | 字段校验失败；`details` 指出字段与原因 |
| 502 | `llm_provider_error` / `llm_bad_output` | 模型服务异常 / 模型输出无法解析 |
| 504 | `llm_timeout` | 模型服务超时 |
| 500 | `internal_error` | 未预期错误（内部细节只进日志） |

---

## 通用

### GET /api/health

存活探针。`{ "status": "ok" }`

### GET /api/meta

运行信息。不暴露任何密钥。

```json
{
  "app_name": "糖大丹门店 AI 工作台",
  "version": "0.1.0",
  "environment": "demo",
  "llm": { "provider": "mock", "model": "mock-simulator-v1", "is_mock": true },
  "knowledge": { "document_count": 50, "categories": [{ "code": "products", "name": "商品信息", "count": 12 }] },
  "disclaimer": "本项目为个人作品集演示……"
}
```

---

## 门店知识助手

### GET /api/knowledge/documents

知识库浏览。查询参数：`category`（可选，分类 code）、`q`（可选，关键词）。

```json
{ "category": null, "q": "冷藏", "total": 2,
  "items": [ { "id": "safety-fridge-temperature", "title": "冷藏展示柜温度记录",
    "category": "safety", "category_name": "食品安全", "kind": "procedure",
    "keywords": ["冷藏柜"], "summary": "…", "source": "模拟食品安全管理制度（虚构数据）",
    "updated_at": "2026-11-20", "matched_terms": ["冷藏"] } ] }
```

非法 `category` → 422。

### GET /api/knowledge/documents/{id}

条目详情：在摘要字段基础上增加 `details: string[]`。不存在 → 404。

### GET /api/knowledge/suggestions

推荐问题。`[{ "label": "查价格", "question": "云朵芝士吐司多少钱" }, …]`

### POST /api/knowledge/ask

```json
{ "question": "云朵芝士吐司多少钱" }
```

响应：

```json
{
  "question": "云朵芝士吐司多少钱",
  "status": "answered",
  "answer": "云朵芝士吐司 22 元/袋。[1]",
  "sources": [ { "n": 1, "document": { "id": "product-yunduo-cheese-toast", "title": "云朵芝士吐司", "category": "products", "category_name": "商品信息", "source": "模拟产品手册（虚构数据）" }, "quote": "价格：22 元/袋，会员价 19.8 元" } ],
  "checked": [ { "id": "…", "title": "…", "category": "…", "category_name": "…", "source": "…" } ],
  "reason": "",
  "candidates": []
}
```

`status`：

| 值 | 含义 | 其他字段 |
| --- | --- | --- |
| `answered` | 有依据且通过引用校验 | `answer` 含 `[n]`；`sources[].quote` 是原文子串 |
| `not_found` | 检索不到条目（不调用模型） | `answer` 为空；`checked` 列出查阅过的条目 |
| `blocked` | 模型输出未通过引用校验，已拦截 | `reason` 说明原因；`candidates` 供人工查阅 |

空白问题 → 422。

---

## AI 营销文案助手

### GET /api/marketing/scenes

`[{ "code": "moments", "name": "朋友圈", "suggested_length": 80, "hint": "…" }, …]`
三种：`moments` / `group` / `video`。

### GET /api/marketing/style-options

`{ "tones": [{ "code": "friendly", "name": "亲切" }, …], "lengths": [{ "code": "standard", "name": "标准" }, …] }`

### GET /api/marketing/catalog

可带入表单的商品（来自知识库商品条目）。

```json
[ { "document_id": "product-yunduo-cheese-toast", "name": "云朵芝士吐司",
    "price": "22 元/袋，会员价 19.8 元", "highlights": ["规格：…", "食用提示：…"],
    "source": "模拟产品手册（虚构数据）" } ]
```

### POST /api/marketing/generate

请求（事实清单）：

```json
{
  "scene": "moments",
  "product_name": "云朵芝士吐司",
  "price": "22 元/袋，会员价 19.8 元",
  "highlights": ["每袋 6 片"],
  "offer": "周末满 50 元减 8 元",
  "period": "2026 年 12 月 1 日至 12 月 31 日",
  "note": "",
  "tone": "friendly",
  "length": "standard"
}
```

`scene` ∈ moments/group/video；`tone` ∈ friendly/lively/professional；`length` ∈ short/standard/detailed。`product_name` 必填（≤40 字），`price/highlights/offer/period/note` 可选。非法枚举 / 缺商品名 / 超长 → 422 并指出字段。

响应是**一份已保存的草稿**（见下）：生成即存第 1 版：

```json
{
  "id": 1, "lineage_id": "cdfa95…", "version": 1,
  "scene": "moments", "tone": "friendly", "length": "standard",
  "text": "云朵芝士吐司，每袋 6 片。22 元/袋，会员价 19.8 元。",
  "status": "passed",
  "validation": { "status": "passed", "issues": [] },
  "repaired": false,
  "facts": { "product_name": "云朵芝士吐司", "price": "22 元/袋，会员价 19.8 元", "highlights": ["每袋 6 片"], "offer": "", "period": "", "note": "" },
  "created_at": "2026-12-02T10:00:00+00:00", "updated_at": "2026-12-02T10:00:00+00:00"
}
```

`status` 为 `passed` 或 `needs_review`。`validation.issues[]` 每项 `{ kind: "unverified" | "risk", category, text, message }`：`unverified` 是事实清单里找不到依据的内容（影响状态），`risk` 是极限词/功效词提示（不影响状态）。

### 草稿

| 方法   | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/marketing/drafts` | 草稿历史（新→旧）；可选 `?lineage_id=` 只看同一需求的各版本 |
| GET | `/api/marketing/drafts/{id}` | 草稿详情（结构同生成响应） |
| PATCH | `/api/marketing/drafts/{id}` | 保存编辑：`{ "text": "…" }`，用原事实清单重新校验并落库 |
| POST | `/api/marketing/drafts/{id}/regenerate` | 用原事实清单生成同 lineage 的下一个版本 |
| DELETE | `/api/marketing/drafts/{id}` | 删除某个版本，204 |
| DELETE | `/api/marketing/drafts` | 清空全部草稿，204 |

草稿历史列表项：

```json
{ "id": 2, "lineage_id": "cdfa95…", "version": 2, "scene": "moments",
  "product_name": "云朵芝士吐司", "status": "passed", "preview": "云朵芝士吐司，每袋 6 片…", "updated_at": "…" }
```

编辑正文为空 → 422（字段 `text`）。草稿不存在 → 404 `not_found`。

---

## 用 curl 试一下

```bash
curl -s http://127.0.0.1:8000/api/meta

curl -s -X POST http://127.0.0.1:8000/api/knowledge/ask \
  -H "Content-Type: application/json" \
  -d '{"question":"云朵芝士吐司多少钱"}'

curl -s -X POST http://127.0.0.1:8000/api/marketing/generate \
  -H "Content-Type: application/json" \
  -d '{"scene":"moments","product_name":"云朵芝士吐司","price":"22 元/袋"}'
```
