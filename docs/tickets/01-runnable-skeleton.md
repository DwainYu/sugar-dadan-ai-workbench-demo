# 01: 可运行的最小纵切（前后端骨架 + 运行信息）

**What to build:** 开发者执行一条命令即可同时启动后端与前端。前端首页展示应用名称、演示环境与模拟数据声明，并通过 `/api/meta` 显示当前模型模式（Mock / 真实）与知识库规模。`/api/health` 可用。接口错误统一为 `{"error": {...}}` 结构。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] 一条命令启动前后端，前端经代理访问后端接口
- [x] `GET /api/health`、`GET /api/meta` 可用，`meta` 不暴露任何密钥
- [x] 未知路由 / 入参错误 / 未预期异常都返回统一错误结构，且不含堆栈
- [x] 后端具备 pytest、ruff、mypy 配置；前端具备 TypeScript 严格模式、oxlint、Vitest 配置
- [x] 一键检查脚本可跑通（此时测试数量可以很少，但必须真实通过）

实现说明：

- 前端 lint 用的是 Vite 模板自带的 oxlint，没有再引入 ESLint（见决策日志 D-18）。
- 前端比后端先启动是常态，运行信息加载失败时会自动重试几次再提示"连不上后端"。
- 检查脚本在本地与 CI 共用同一份 `scripts/check.py`。
