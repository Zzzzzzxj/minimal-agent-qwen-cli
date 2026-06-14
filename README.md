# Minimal Qwen CLI Agent

一个从零实现的最小可用 Agent，用于笔试题提交。项目使用真实 DashScope/Qwen LLM API，但 Agent runtime、工具分发、memory、trace 都是自己实现的。

## 1. 安装与运行

```powershell
cd D:\ai\minimal-agent-qwen-cli
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

配置 API key：

```powershell
$env:DASHSCOPE_API_KEY="your_api_key"
```

也可以长期写入环境变量：

```powershell
setx DASHSCOPE_API_KEY "your_api_key"
```

运行 CLI：

```powershell
python -m mini_agent.cli --session exam-demo --show-trace
```

可选环境变量：

```powershell
$env:DASHSCOPE_BASE_URL="https://dashscope.aliyuncs.com/compatible-mode/v1"
$env:DASHSCOPE_MODEL="qwen-plus"
$env:DASHSCOPE_TRUST_ENV="false"
```

`DASHSCOPE_TRUST_ENV` 默认为 `false`，避免本机系统代理破坏 DashScope TLS
连接。如果网络必须通过环境代理访问，可将其设为 `true`。

## 2. 系统设计

核心代码在 `mini_agent/runtime.py`，没有使用 LangChain、LangGraph、OpenHands 等现成 Agent 主流程框架。

```mermaid
flowchart TD
    A["CLI receives user input"] --> B["Load session JSON"]
    B --> C["Build messages: system + memory + recent chat + user"]
    C --> D["Call Qwen Chat Completions"]
    D --> E{"tool_calls?"}
    E -->|yes| F["Execute local tool"]
    F --> G["Append role=tool result"]
    G --> D
    E -->|no| H["Final answer"]
    H --> I["Persist session and trace"]
```

模块职责：

- `mini_agent/llm.py`：DashScope/Qwen OpenAI-compatible API client。
- `mini_agent/runtime.py`：自研 Agent loop、最大步数、异常处理、trace。
- `mini_agent/tools.py`：工具注册表和 4 个工具。
- `mini_agent/memory.py`：JSON session 读写。
- `mini_agent/prompts.py`：system prompt 和 memory 注入。

## 3. 工具

- `calculator(expression)`：安全 AST 四则运算。
- `search(query)`：本地 mock search，不依赖外部搜索 API。
- `read_docs(topic)`：读取 `docs/` 中的项目说明。
- `todo(action, title?, task_id?, status?, note?)`：创建、查询、更新、列出任务。

## 4. Memory 召回时机与放置方式

每一轮开始时，runtime 按 `session_id` 读取：

```text
data/sessions/{session_id}.json
```

然后把结构化摘要放到 system prompt 后面的独立 system message 中，内容包括：

- 当前 `session_id`
- `last_active_task_id`
- 已创建任务列表
- 最近任务备注
- 最近 6 条用户/助手对话

工具执行期间如果修改任务，会立即更新 session 对象并保存一次。最终答案生成后，再把本轮 user/assistant 消息持久化。

跨轮次继续执行依赖 `last_active_task_id`。例如第一轮创建任务后，第二轮用户说“刚才那个任务进度怎样？继续推进”，模型可以从 memory 摘要中看到上一轮任务，并调用 `todo(get)` 或 `todo(update)`。

## 5. Trace 日志

每一步 trace 会打印到终端，并写入：

```text
data/traces/{session_id}.jsonl
```

每条记录包含：

- `step`
- `llm_action`
- `tool_name`
- `arguments`
- `result` 或 `error`
- `final_answer`

## 6. 录屏 checklist

录屏建议按以下 5 段展示：

1. 启动 CLI：

```powershell
python -m mini_agent.cli --session exam-demo --show-trace
```

2. 输入计算问题，展示 `calculator`：

```text
计算 23 * (17 + 5)
```

3. 输入搜索问题，展示 mock `search`：

```text
搜索一下这个 Agent 作业需要什么提交物
```

4. 创建跨轮任务，展示 `todo(create)`：

```text
创建一个准备笔试提交材料的任务，并记录还缺 README 和录屏
```

5. 退出后重新启动同一 session，展示 memory 继续执行：

```powershell
python -m mini_agent.cli --session exam-demo --show-trace
```

```text
刚才那个任务进度怎样？继续推进
```

## 7. 示例 transcript

```text
you> 计算 23 * (17 + 5)
[trace] {"step":1,"llm_action":"tool_call","tool_call_count":1}
[trace] {"step":1,"llm_action":"tool_result","tool_name":"calculator","arguments":{"expression":"23 * (17 + 5)"},"result":{"ok":true,"data":{"value":506}}}
[trace] {"step":2,"llm_action":"final_answer","final_answer":"23 * (17 + 5) = 506。"}
agent> 23 * (17 + 5) = 506。
```

## 8. 测试

```powershell
pytest
```

测试覆盖：

- calculator 安全性
- search/read_docs/todo 工具
- session 保存、读取、损坏 JSON fallback
- runtime 直接回答、工具调用、工具异常、最大步数、跨轮次 memory

## 9. 提交建议

将本目录推送到 GitHub/GitLab 后，把仓库链接作为“代码链接”提交。录屏中展示 README、运行命令、trace 和跨轮 session 文件即可。
