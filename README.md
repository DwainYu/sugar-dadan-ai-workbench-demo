# 糖大丹门店 AI 工作台（演示）

> **个人作品集项目，不是糖大丹官方产品。** 所有门店、商品、价格、活动与员工数据均为虚构，不接入任何真实企业系统。文中出现的"糖大丹"仅作品牌化占位。

面向烘焙连锁门店一线员工的内部 AI 工作台演示，聚焦两个真实业务场景：

1. **门店知识助手** —— 用大白话提问，从模拟知识库检索答案，**回答带来源引用**；知识库没有依据时说"未收录"，模型编造时**拦截**。
2. **AI 营销文案助手** —— 按朋友圈 / 社群 / 短视频脚本场景生成文案；文案里的价格、优惠、日期必须能在员工填写的事实清单里找到依据，否则标出并要求人工核对；支持编辑保存（重新校验）、多版本、复制、本地持久化。

设计主线只有一句：**让 AI 的输出"有据可查、可以被质疑"**。这个项目演示的不是模型多聪明，而是如何用工程手段守住事实与合规的底线。

---

## 技术栈

| 层     | 选择                                                              |
| ------ | ----------------------------------------------------------------- |
| 前端   | React 19 + TypeScript + Vite                                      |
| 后端   | Python 3.11+ + FastAPI + Pydantic v2                              |
| 存储   | SQLite（标准库 `sqlite3`）保存文案草稿；知识库为版本化的 JSON 文件 |
| 模型   | 独立适配层：Mock（默认）/ OpenAI 兼容 / Anthropic，后端调用       |
| 检索   | 内存 BM25（中文二元切分 + 字段加权 + 同义词扩展），可解释         |
| 质量   | ruff / mypy(strict) / pytest · prettier / oxlint / tsc / vitest / vite build · 接口契约校验 · 真实进程冒烟 · 密钥扫描 · 离线评测 |

模型调用只发生在后端；密钥只从环境变量读取，永远不出现在接口响应里。

---

## 快速开始

### 前置条件

- Node.js **20+**（本仓库在 Node 24 上验证）
- Python **3.11+** 与 [uv](https://docs.astral.sh/uv/)（本仓库在 Python 3.12 上验证）。没有 uv 也行，见文末「不用 uv」。
- 不需要任何模型密钥：默认就是 Mock 模式，两个功能都能完整演示。

### 一条命令启动

```powershell
npm install
npm run dev
```

- 前端：http://localhost:5173
- 后端接口文档：http://localhost:8000/api/docs
- 前端已把 `/api` 代理到后端，同源，无需处理跨域。

`npm run dev` 会同时拉起后端（uvicorn，端口 8000）和前端（Vite，端口 5173）。

### 安装后端的两种方式

`npm run dev` 里的后端命令是 `uv run uvicorn ...`，uv 会自动创建虚拟环境并安装依赖。若本机没有 uv：

```powershell
cd backend
python -m venv .venv
. .venv/Scripts/Activate.ps1
pip install -e .
pip install --group dev
uvicorn app.main:create_app --factory --reload --port 8000
```

然后把前端单独跑起来：

```powershell
cd frontend
npm install
npm run dev
```

---

## 配置（可选）

不配置任何东西即以 Mock 运行。要接真实模型，复制 `.env.example` 为仓库根目录的 `.env` 再改：

```powershell
Copy-Item .env.example .env
```

关键变量（详见 `.env.example` 的注释）：

| 变量 | 说明 |
| --- | --- |
| `LLM_PROVIDER` | `mock`（默认）/ `openai_compatible` / `anthropic` |
| `LLM_MODEL` `LLM_BASE_URL` `LLM_API_KEY` | 使用真实模型时填写；`LLM_API_KEY` 是**应用运行时**的推理密钥，不要填编程助手的凭证 |
| `LLM_MOCK_FAULT` | Mock 故障演练：`timeout` / `provider_error` / `malformed` / `hallucination` |
| `DATABASE_PATH` | 草稿 SQLite 路径，默认 `var/app.db`（已忽略提交） |

> 缺少真实模型配置而选了真实服务商时，后端会在启动阶段直接报错，而不是演示到一半才失败。选择真实服务商但缺 `LLM_API_KEY` / `LLM_MODEL` 的报错信息会明确指出缺哪一项。

### 演示"模型编造"被拦截

编辑 `.env` 设 `LLM_MOCK_FAULT=hallucination` 后重启后端：知识问答会故意返回一个错误数字，校验器发现"回答里的数字不在原文里"，状态变为**已拦截**；文案助手会故意加一句"今日特价 9.9 元"，被事实校验识别并触发一次修正。

---

## 质量检查

```powershell
npm run check
```

一条命令跑完全部检查（任何一步失败即停止）：

1. 后端 ruff（代码规范）、ruff format（格式）、mypy strict（类型）、pytest
2. 知识问答离线评测（Mock，一组标准问题核对状态与引用）
3. 仓库密钥 / 凭证扫描
4. 前端 prettier、oxlint、tsc、vitest、vite build
5. 接口契约：用后端重新导出的 OpenAPI 校验前端类型是否同步
6. 冒烟：用真实 uvicorn 进程 + 临时数据库走通关键接口（不是 TestClient）

单独运行：

```powershell
# 后端测试
cd backend
uv run python -m pytest

# 知识问答评测（7 个用例）
uv run python scripts/eval_knowledge.py

# 真实进程冒烟
uv run python scripts/smoke.py
```

---

## 目录结构

```
backend/
  app/
    api/           接口层：Pydantic 模型、路由、错误映射
    knowledge/     知识库：加载校验、分词、BM25 检索、回答编排、引用校验器
    marketing/     文案：生成编排、事实校验器、草稿仓库（SQLite）
    llm/           模型适配层：统一接口 + Mock / OpenAI 兼容 / Anthropic
    config.py      配置（全部来自环境变量）
  data/knowledge/  模拟知识库（虚构数据，见其 README）
  scripts/         export_openapi.py / smoke.py / eval_knowledge.py
  tests/           pytest：接口、校验器、适配层、契约、草稿仓库
contracts/openapi.json   前后端唯一契约（前端类型由它生成）
docs/              规格、决策日志、界面规格、架构、接口、JD 映射、演示脚本、tickets
frontend/src/
  features/knowledge/  知识助手页面
  features/marketing/  文案助手页面（表单 / 可编辑文案 / 校验 / 版本 / 复制）
  shared/              接口封装、契约生成的类型、通用组件
scripts/check.py   一键质量检查；scan_secrets.py 密钥扫描
```

更多： [架构说明](docs/ARCHITECTURE.md) · [接口说明](docs/API.md) · [JD 能力映射](docs/JD-MAPPING.md) · [演示脚本](docs/DEMO-SCRIPT.md) · [决策日志](docs/DECISIONS.md) · [进度与结果](ROADMAP.md)

---

## 两个功能怎么守住"事实"

**知识助手**：检索 → 把检索到的条目交给模型 → 模型必须逐句标引用 → 校验器检查引用是否为原文子串、每句是否带引用、每个数字是否出现在被引用的条目里。不通过就**整篇拦截**，只给候选条目让人自己查。检索不到条目不调用模型。

**文案助手**：员工填写的事实清单是文案唯一允许使用的信息。生成后，校验器把文案里的金额 / 折扣 / 百分比 / 日期 / 促销说法抽出来，逐类与事实清单比对（数字不能跨类借用）。有对不上的就自动修正一次，仍对不上则标 `needs_review`，界面要求勾选"我已逐项核对"后才允许复制。编辑保存会用同一份事实清单重新校验。

同一套"确定性校验"思路，两种处置：知识是"可信才下发"，文案是"指出问题交给人改"。原因见 [DECISIONS](docs/DECISIONS.md) D-34。

---

## 已知限制

- 校验是**字面级**的，不理解"立减 vs 满减"、"会员价 vs 特价"等语义差别；风险词表也不全。真实合规是"机器初筛 + 人工终审"，本项目把初筛做扎实，并把人工核对放进流程。
- Mock 的"文案"是把事实排列成句，不体现写作能力；它的价值在于把"提示词 → JSON → 校验 → 修正"的链路完整跑通。真实文案质量需接入真实模型。
- 检索是词法的，部分口语化问题的召回不理想，明细见 [ROADMAP](ROADMAP.md)。
- 真实模型适配器只在模拟 HTTP 传输下验证了请求组装与错误归类，**未用真实密钥联调**。
- 草稿仓库每次操作开一个 SQLite 连接，演示规模足够，不是高并发方案。

---

## 声明

- 本项目为个人作品集演示，**不是糖大丹官方产品**，未接入任何真实企业系统。
- 知识库、商品、价格、活动、制度均为虚构数据。
- 模型调用只发生在后端，密钥只经环境变量进入进程，不出现在接口响应与日志中。
- 许可证：[MIT](LICENSE)
