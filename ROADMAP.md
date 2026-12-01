# ROADMAP

记录实际完成情况、测试结果和剩余问题。每完成一个 ticket 更新一次，里面的数字都来自真实运行，不写预期值。

## 当前状态

T01–T03 已完成：前后端骨架可用一条命令启动，模型适配层（Mock / OpenAI 兼容 / Anthropic）就绪，模拟知识库（50 条）与检索、知识库浏览可用。知识问答与文案生成尚未开始，见下表。

## 进度

| Ticket | 内容 | 状态 | 说明 |
| --- | --- | --- | --- |
| — | 需求、决策日志、接口清单、界面设计稿 | 完成 | [SPEC](docs/SPEC.md)、[DECISIONS](docs/DECISIONS.md)、[UI-SPEC](docs/UI-SPEC.md) |
| — | 能力盘点（Skills / MCP / 本机工具） | 完成 | 本机没有配置 GitHub MCP 与 CodeGraph MCP，GitHub 相关操作只能用 `gh` CLI；推送与建库需要你授权 |
| [01](docs/tickets/01-runnable-skeleton.md) | 可运行骨架：前后端 + 运行信息 + 检查脚本 | 完成 | `npm run dev` 一条命令启动；`npm run check` 11 项检查全过 |
| [02](docs/tickets/02-llm-adapter.md) | 模型适配层：Mock / OpenAI 兼容 / Anthropic | 基本完成 | 三种实现、配置校验、错误归类已有测试覆盖；Mock 的「编造」故障随 T04、T05 落地 |
| [03](docs/tickets/03-knowledge-base-and-retrieval.md) | 模拟知识库、检索、知识库浏览 | 完成 | 6 个分类 50 条虚构知识；BM25 + 同义词扩展，可解释；词法检索的已知局限记录在 ticket 内 |
| [04](docs/tickets/04-knowledge-qa-loop.md) | 知识问答闭环（引用、未收录、拦截） | 未开始 | |
| [05](docs/tickets/05-marketing-generation-loop.md) | 文案生成闭环（事实校验、修正） | 未开始 | |
| [06](docs/tickets/06-marketing-edit-version-persist.md) | 文案编辑、多版本、本地保存、复制 | 未开始 | |
| [07](docs/tickets/07-quality-gate-and-delivery.md) | 代码评审、安全检查、文档、完整演示 | 未开始 | |
| — | README、架构说明、接口说明、JD 能力映射、演示脚本 | 未开始 | |

## 测试与检查结果

最近一次运行：2026-12-01，Windows 11，Python 3.12 / Node 24。

| 检查 | 结果 |
| --- | --- |
| `npm run check`（仓库根目录） | 11 项全部通过 |
| 后端 pytest | 83 passed |
| 前端 vitest | 14 passed |
| ruff / mypy（strict） / tsc / oxlint / prettier | 无错误、无警告 |
| `vite build` | 通过 |
| 冒烟脚本（真实 uvicorn 进程） | 4 项通过：健康检查、运行信息、统一错误格式、知识库列表与全文 |

复现方式见 [README](README.md) 的「质量检查」一节。

## 剩余问题

- 知识问答、文案助手尚未实现（T04–T07）。
- 知识检索是词法的，部分口语化或"某类商品"式的问题会召回不相关的条目，明细见 [ticket 03](docs/tickets/03-knowledge-base-and-retrieval.md) 的「已知局限」。
- 知识库侧栏目前把 50 条全部列出，页面偏长；T04 做问答时会调整（依据直接显示在答案旁）。
- GitHub Actions 的 CI 配置已写好，但仓库还没有推送到 GitHub，**CI 没有实际运行过**。
- 真实模型适配器（OpenAI 兼容 / Anthropic）还没有用真实密钥联调过，只在模拟 HTTP 传输下验证了请求组装、响应解析和错误归类。
- Vite 模板自带的示例图片（`frontend/src/assets/` 与 `frontend/public/` 下的 `react.svg`、`vite.svg`、`hero.png`、`icons.svg`）没有被引用，也没有被删除：自动删除被安全检查拦截，留待你确认后手动删除。它们已在本地 `.git/info/exclude` 中排除，不会进入提交。

## 完成后的下一步（不在本次范围）

- 用真实密钥联调两种模型协议，记录延迟与失败率。
- 多轮追问（问题改写）、流式输出。
- 知识库规模变大后，用评估用例集对比是否引入向量检索。
- 走向企业部署还需要的：数据接入、账号与权限、审计日志、监控告警、人工审核流程。
