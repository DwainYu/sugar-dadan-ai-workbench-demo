# 前端（frontend）

React 19 + TypeScript + Vite。两个页面：门店知识助手、AI 营销文案助手。

完整的安装、启动与演示说明见仓库根目录的 [README](../README.md)。

## 常用命令

在 `frontend` 目录下执行：

```bash
npm install          # 安装依赖
npm run dev          # 开发服务器 http://localhost:5173，/api 代理到后端 8000 端口
npm run test         # 单元测试与交互测试（Vitest + Testing Library）
npm run typecheck    # TypeScript 类型检查
npm run lint         # oxlint
npm run format       # Prettier 格式化
npm run build        # 产物输出到 dist/
```

## 目录结构

```
src/
  features/     页面与业务组件，按功能划分
  components/   跨页面复用的基础组件
  shared/       接口客户端、运行信息、路由、测试工具
  styles/       设计令牌与通用样式
```

## 接口类型从后端生成

`src/shared/api/schema.d.ts` 由后端导出的 OpenAPI 契约生成，不要手工修改：

```bash
# 在仓库根目录：后端接口变更后先导出契约，再重新生成前端类型
npm run export:openapi
npm --prefix frontend run gen:api
```

`npm run check`（仓库根目录）会校验生成结果是否与已提交的文件一致。
