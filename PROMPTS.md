# PROMPTS 与问题解决记录

## Agent System Prompt

```text
你是一个最小可用 Agent 的运行时测试助手。

你可以直接回答，也可以调用工具。请遵守：
1. 需要精确计算时调用 calculator。
2. 只要用户要求“创建任务”“记录待办”“查询进度”“更新状态”，或说“刚才那个任务”“继续推进”“进度怎样”，必须优先调用 todo。即使任务标题或备注中出现 README、文档、录屏等词，也仍然调用 todo。
3. 需要查找作业要求、示例资料或外部信息时调用 search。
4. 只有用户明确要求查看或读取本项目设计文档时，才调用 read_docs。不要因为任务内容提到 README 就调用 read_docs。
5. 工具结果足够回答时，给出最终答案；不要无限调用工具。
6. 回答要简洁、具体，并说明已经完成的动作或下一步。
```

## Tool Schemas

工具 schema 由 `mini_agent/tools.py` 生成，并传给 OpenAI-compatible `chat.completions.create(tools=...)`。

- `calculator(expression: string)`：安全计算四则表达式。
- `search(query: string)`：从本地 mock index 返回搜索结果。
- `read_docs(topic: string)`：读取项目 markdown 文档。
- `todo(action, title?, task_id?, status?, note?)`：管理 session 内任务。

## Development Prompts Used

开发时使用的核心 AI 提示：

```text
从零实现一个最小可用 Agent。要求支持多轮 session、自研 runtime、真实 Qwen LLM API、tool calling、最大步数、异常处理、trace、至少 3 个工具，以及跨轮次继续执行的 todo 场景。不要使用 LangChain/OpenHands 等 Agent 框架。
```

```text
优化成 9 分以上的计划：补齐 README、录屏 checklist、memory 召回时机、PROMPTS.md、测试计划，并明确使用 OpenAI-compatible tools/tool_calls。
```

## Problems And Fixes

1. tool calling 兼容性  
   问题：不能依赖模型输出裸 JSON，否则容易解析失败，也不符合真实工具调用流程。  
   解决：使用 OpenAI-compatible `tools` / `tool_calls` 协议，runtime 只解析标准 `function.arguments`。

2. session 持久化  
   问题：每轮都当成新对话会无法证明跨轮继续执行。  
   解决：按 `session_id` 保存 `messages`、`tasks`、`last_active_task_id`，每轮开始注入 memory summary。

3. calculator 安全性  
   问题：直接 `eval` 有执行任意代码风险。  
   解决：使用 Python AST 白名单，只允许数字、括号、基础二元运算和正负号。

4. trace 可验收性  
   问题：只在终端输出不方便复查。  
   解决：trace 同时打印，并写入 JSONL，评审可以查看每一步工具调用。

5. Windows 系统代理干扰  
   问题：Python `httpx` 自动继承系统代理后，DashScope TLS 握手可能失败。  
   解决：默认使用 `trust_env=false` 直连，并提供 `DASHSCOPE_TRUST_ENV=true` 开关。

6. Windows 控制台编码  
   问题：模型输出 emoji 时，GBK 控制台可能抛出 `UnicodeEncodeError`。  
   解决：统一使用安全终端输出，不可编码字符替换显示，同时保留 UTF-8 JSONL 原始日志。

7. 工具路由歧义  
   问题：“创建任务并记录还缺 README”曾被模型误判为读取文档。  
   解决：在 system prompt 和 tool description 中明确，创建任务、待办和进度请求必须优先调用 `todo`。

## Design Tradeoffs

- 选择 CLI：实现最小、录屏直接、能清楚展示 trace。
- 选择 mock search：避免外部搜索 API key，让重点放在 Agent runtime。
- 选择 JSON memory：简单可读，评审能直接打开 session 文件验证。
- 默认 `max_steps=6`：足够完成常见工具链路，同时防止无限循环。
- 选择 DashScope/Qwen OpenAI-compatible API：满足真实 LLM API，同时保留标准 tool calling 写法。
