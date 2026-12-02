# ROADMAP

记录实际完成情况、测试结果和剩余问题。每完成一个 ticket 更新一次，里面的数字都来自真实运行，不写预期值。

## 当前状态

T01–T07 已完成：前后端骨架可用一条命令启动，模型适配层（Mock / OpenAI 兼容 / Anthropic）就绪，模拟知识库（50 条）与检索、知识库浏览、知识问答闭环（带引用的回答、未收录、拦截、失败重试）、营销文案生成（三种场景、事实校验、自动修正一次），以及文案的编辑保存（重新校验）、多版本、复制与 SQLite 持久化。交付文档（README、架构、接口、JD 映射、演示脚本、UI 规格）齐全，`npm run check` 一条命令跑完全部质量门禁。

## 进度

| Ticket                                                  | 内容                                              | 状态   | 说明                                                                                                                       |
| ------------------------------------------------------- | ------------------------------------------------- | ------ | -------------------------------------------------------------------------------------------------------------------------- |
| —                                                       | 需求、决策日志、接口清单、界面设计稿              | 完成   | [SPEC](docs/SPEC.md)、[DECISIONS](docs/DECISIONS.md)、[UI-SPEC](docs/UI-SPEC.md)                                           |
| —                                                       | 能力盘点（Skills / MCP / 本机工具）               | 完成   | 本机没有配置 GitHub MCP 与 CodeGraph MCP，GitHub 相关操作用 `gh` CLI；仓库已推送到 https://github.com/DwainYu/sugar-dadan-ai-workbench-demo（public，默认分支 main） |
| [01](docs/tickets/01-runnable-skeleton.md)              | 可运行骨架：前后端 + 运行信息 + 检查脚本          | 完成   | `npm run dev` 一条命令启动；`npm run check` 13 项检查全过                                                                  |
| [02](docs/tickets/02-llm-adapter.md)                    | 模型适配层：Mock / OpenAI 兼容 / Anthropic        | 完成   | 三种实现、配置校验、错误归类已有测试覆盖；「编造」故障注入已在知识问答与文案生成两处落地                                   |
| [03](docs/tickets/03-knowledge-base-and-retrieval.md)   | 模拟知识库、检索、知识库浏览                      | 完成   | 6 个分类 50 条虚构知识；BM25 + 同义词扩展，可解释；词法检索的已知局限记录在 ticket 内                                      |
| [04](docs/tickets/04-knowledge-qa-loop.md)              | 知识问答闭环（引用、未收录、拦截）                | 完成   | 不依赖模型的回答校验器：引用必须是原文子串、逐句带引用、数字必须有据；不通过即拦截。Mock 支持注入「编造」故障来演示拦截    |
| [05](docs/tickets/05-marketing-generation-loop.md)      | 文案生成闭环（事实校验、修正）                    | 完成   | 事实清单 → 生成 → 确定性校验（价格/折扣/日期/促销逐类核对）→ 修正一次；风险词提示；Mock 把事实按场景排列并支持「编造」故障 |
| [06](docs/tickets/06-marketing-edit-version-persist.md) | 文案编辑、多版本、本地保存、复制                  | 完成   | 生成即存草稿；保存编辑时重新校验；重新生成同 lineage 新版本；复制（含 execCommand 回退）；SQLite 持久化，重启仍在；清空历史 |
| [07](docs/tickets/07-quality-gate-and-delivery.md)      | 代码评审、安全检查、文档、完整演示                | 完成   | 双轴评审（规范/规格）、安全扫描、13 项门禁全过、浏览器走通完整演示；文档齐全                                              |
| —                                                       | README、架构说明、接口说明、JD 能力映射、演示脚本 | 完成   | [README](README.md)、[ARCHITECTURE](docs/ARCHITECTURE.md)、[API](docs/API.md)、[JD-MAPPING](docs/JD-MAPPING.md)、[DEMO-SCRIPT](docs/DEMO-SCRIPT.md) |

## 测试与检查结果

最近一次运行：2026-12-02，Windows 11，Python 3.12 / Node 24。

| 检查                                            | 结果                                                                                                       |
| ----------------------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| `npm run check`（仓库根目录）                   | 13 项全部通过                                                                                              |
| 后端 pytest                                     | 221 passed                                                                                                 |
| 前端 vitest                                     | 45 passed                                                                                                  |
| ruff / mypy（strict） / tsc / oxlint / prettier | 无错误、无警告                                                                                             |
| `vite build`                                    | 通过                                                                                                       |
| 冒烟脚本（真实 uvicorn 进程）                   | 8 项通过：健康检查、运行信息、统一错误格式、知识库列表与全文、知识问答带原文引用、文案生成与校验、草稿编辑与版本持久化、进程启动 |
| 知识问答离线评测（Mock）                        | 7/7 通过（5 个有依据、2 个未收录）                                                                         |
| 仓库密钥与敏感信息扫描                          | 通过，未发现明文密钥 / 凭证                                                                                |

浏览器里实际验证过：知识问答的回答小票（有依据、未收录）；文案助手从目录带入 → 生成 → 校验通过，短视频脚本的三行分镜，以及 390px 宽度下的单栏布局；文案编辑后"待保存后校验"→ 保存变 `needs_review`，重新生成第 2 版并在历史版本里来回切换，复制提示"已复制"，清空历史回到空状态，刷新后找回最近草稿。

双轴代码审查（两个独立上下文的只读 agent）完成：规范轴 12 项、规格轴 5 项，逐项处理记录见 [ticket 07](docs/tickets/07-quality-gate-and-delivery.md) 的「审查与修复记录」。

复现方式见 [README](README.md) 的「质量检查」一节。

## 剩余问题

- 草稿仓库每次操作开一个 SQLite 连接，对演示足够；真实并发需要连接池或单写者模型（见 D-39 附近的说明与 ticket 06「已知局限」）。生成新版本时已用 `BEGIN IMMEDIATE` 把「取最大版本号 + 插入」放进同一个写锁，避免并发撞版本号。
- 知识检索是词法的，部分口语化或"某类商品"式的问题会召回不相关的条目，明细见 [ticket 03](docs/tickets/03-knowledge-base-and-retrieval.md) 的「已知局限」。
- 知识问答的校验器只查数字与引用，不懂语义；Mock 分不清「问流程」和「问条目里没有的事实」；"吃了拉肚子"一类问题的依据排序不理想。明细见 [ticket 04](docs/tickets/04-knowledge-qa-loop.md) 的「已知局限」。
- 文案校验只做字面核对，不懂"立减 vs 满减"这类语义差别；风险词表不全；Mock 的文案是事实排列而非写作。明细见 [ticket 05](docs/tickets/05-marketing-generation-loop.md) 的「已知局限」。
- 「已拦截」状态只在后端测试和故障注入下验证过，没有在浏览器里演示；`needs_review` 的界面状态由前端测试覆盖，未专门在浏览器演示。
- 仓库已推送到 GitHub（public，默认分支 `main`）。GitHub Actions 首次运行因 `astral-sh/setup-uv@v10` 无法解析而在 Set up job 失败；已固定到 v10.3.3 的完整 commit SHA（`ccf097e`），重跑成功（42 秒，13 项检查、221/45 测试、评测 7/7 全过）。
- Git 推送时遇到过连接被重置，重试后成功；如果后续 push 失败，通常是网络问题而非权限问题。
- 真实模型适配器（OpenAI 兼容 / Anthropic）还没有用真实密钥联调过，只在模拟 HTTP 传输下验证了请求组装、响应解析和错误归类。
- Vite 模板自带的示例图片（`frontend/src/assets/` 与 `frontend/public/` 下的 `react.svg`、`vite.svg`、`hero.png`、`icons.svg`）没有被引用，也没有被删除：自动删除被安全检查拦截，留待你确认后手动删除。它们已在本地 `.git/info/exclude` 中排除，不会进入提交。

## 完成后的下一步（不在本次范围）

- 用真实密钥联调两种模型协议，记录延迟与失败率。
- 多轮追问（问题改写）、流式输出。
- 知识库规模变大后，用评估用例集对比是否引入向量检索。
- 走向企业部署还需要的：数据接入、账号与权限、审计日志、监控告警、人工审核流程。
