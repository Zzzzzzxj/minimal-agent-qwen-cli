# Agent Runtime

This project implements the Agent loop directly in `mini_agent/runtime.py`.

The loop is:

1. Load the JSON session by `session_id`.
2. Build LLM messages from the system prompt, memory summary, recent messages, and the new user input.
3. Call DashScope/Qwen through the OpenAI-compatible Chat Completions API.
4. If the model returns `tool_calls`, execute those tools locally.
5. Append each tool result as a `role=tool` message.
6. Continue until the model returns a normal assistant answer or `max_steps` is reached.

The runtime does not use LangChain, LangGraph, OpenHands, or any prebuilt Agent framework.

