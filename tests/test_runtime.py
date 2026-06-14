import json
import io

from mini_agent.console import safe_print, sanitize_unicode
from mini_agent.memory import SessionStore
from mini_agent.runtime import AgentRuntime
from mini_agent.tools import build_default_registry


class FakeLLM:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def complete(self, messages, tools):
        self.calls.append({"messages": messages, "tools": tools})
        if not self.responses:
            raise AssertionError("FakeLLM has no responses left")
        response = self.responses.pop(0)
        if callable(response):
            return response(messages, tools)
        return response


def tool_call(name, arguments, call_id="call-1"):
    return {
        "role": "assistant",
        "content": "",
        "tool_calls": [
            {
                "id": call_id,
                "type": "function",
                "function": {
                    "name": name,
                    "arguments": json.dumps(arguments, ensure_ascii=False),
                },
            }
        ],
    }


def final_answer(content):
    return {"role": "assistant", "content": content}


def make_runtime(tmp_path, llm, max_steps=6):
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    (docs_dir / "agent_runtime.md").write_text(
        "# Runtime\nruntime and memory docs",
        encoding="utf-8",
    )
    store = SessionStore(tmp_path / "data")
    return AgentRuntime(
        llm=llm,
        store=store,
        tools=build_default_registry(docs_dir),
        trace_dir=tmp_path / "data" / "traces",
        max_steps=max_steps,
        show_trace=False,
    )


def test_runtime_direct_answer(tmp_path):
    llm = FakeLLM([final_answer("直接回答")])
    runtime = make_runtime(tmp_path, llm)

    response = runtime.run_turn("s", "你好")

    assert response.answer == "直接回答"
    assert response.stopped_by_limit is False
    assert response.trace[-1]["llm_action"] == "final_answer"


def test_runtime_executes_tool_then_final_answer(tmp_path):
    llm = FakeLLM(
        [
            tool_call("calculator", {"expression": "2 + 2"}),
            final_answer("2 + 2 = 4。"),
        ]
    )
    runtime = make_runtime(tmp_path, llm)

    response = runtime.run_turn("s", "计算 2 + 2")

    assert response.answer == "2 + 2 = 4。"
    assert any(item["tool_name"] == "calculator" for item in response.trace)
    tool_messages = [
        message
        for call in llm.calls
        for message in call["messages"]
        if message["role"] == "tool"
    ]
    assert "4" in tool_messages[0]["content"]


def test_runtime_records_tool_error_and_continues(tmp_path):
    llm = FakeLLM(
        [
            tool_call("calculator", {"expression": "1 / 0"}),
            final_answer("计算失败：除数不能为 0。"),
        ]
    )
    runtime = make_runtime(tmp_path, llm)

    response = runtime.run_turn("s", "计算 1 / 0")

    assert "计算失败" in response.answer
    assert any(item["error"] and "ZeroDivisionError" in item["error"] for item in response.trace)


def test_runtime_stops_at_max_steps(tmp_path):
    llm = FakeLLM(
        [
            tool_call("search", {"query": "loop"}, call_id="call-1"),
            tool_call("search", {"query": "loop"}, call_id="call-2"),
            tool_call("search", {"query": "loop"}, call_id="call-3"),
        ]
    )
    runtime = make_runtime(tmp_path, llm, max_steps=2)

    response = runtime.run_turn("s", "一直搜索")

    assert response.stopped_by_limit is True
    assert "最大步数" in response.answer
    assert response.trace[-1]["llm_action"] == "max_steps_exceeded"


def test_runtime_persists_and_recalls_todo_across_turns(tmp_path):
    llm = FakeLLM(
        [
            tool_call(
                "todo",
                {
                    "action": "create",
                    "title": "准备笔试提交材料",
                    "note": "还缺 README 和录屏",
                },
            ),
            final_answer("已创建任务。"),
            tool_call("todo", {"action": "get"}),
            final_answer("刚才的任务还在，下一步继续补录屏。"),
        ]
    )
    runtime = make_runtime(tmp_path, llm)

    first = runtime.run_turn("exam-demo", "创建一个准备笔试提交材料的任务")
    second = runtime.run_turn("exam-demo", "刚才那个任务进度怎样？继续推进")

    assert first.answer == "已创建任务。"
    assert "继续补录屏" in second.answer

    second_turn_first_call = llm.calls[2]["messages"]
    memory_context = "\n".join(message["content"] for message in second_turn_first_call)
    assert "准备笔试提交材料" in memory_context
    assert "last_active_task_id: task-1" in memory_context


def test_safe_print_replaces_unencodable_console_characters():
    buffer = io.BytesIO()
    writer = io.TextIOWrapper(buffer, encoding="ascii", errors="strict")

    safe_print("answer 😊", file=writer)
    writer.flush()

    assert buffer.getvalue().decode("ascii").splitlines() == ["answer ?"]


def test_sanitize_unicode_replaces_lone_surrogates():
    assert sanitize_unicode("bad\udc80text") == "bad?text"
