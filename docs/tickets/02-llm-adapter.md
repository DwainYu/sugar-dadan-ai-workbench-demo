# 02: 模型适配层（Mock / OpenAI 兼容 / Anthropic）

**What to build:** 应用通过统一的 `LLMClient` 接口调用模型。默认使用不需要密钥的 Mock；通过环境变量可切换到 OpenAI 兼容接口或 Anthropic，缺少必要配置时启动即报错。模型调用只发生在后端。超时、服务端错误、输出无法解析分别映射为不同的领域错误。Mock 支持故障注入以便演示与测试。

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] 三种实现满足同一接口，调用方无需感知具体服务商
- [ ] 真实适配器：请求包含正确的鉴权头、模型名与消息结构；能解析正常响应
- [ ] 超时 → `LLMTimeoutError`；服务端错误 → `LLMProviderError`；两者消息中不含密钥
- [ ] 选择真实模型但缺少 `LLM_API_KEY` / `LLM_MODEL` 时，构建失败并给出明确提示；Mock 模式不需要任何密钥
- [ ] Mock 的四种故障（超时、服务错误、坏输出、编造）可分别触发
