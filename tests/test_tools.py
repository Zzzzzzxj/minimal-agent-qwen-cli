import json

from mini_agent.memory import new_session
from mini_agent.tools import build_default_registry


def make_registry(tmp_path):
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    (docs_dir / "agent_runtime.md").write_text(
        "# Runtime\nThe Agent runtime executes tool_calls and stores trace.",
        encoding="utf-8",
    )
    return build_default_registry(docs_dir)


def test_calculator_evaluates_basic_expression(tmp_path):
    registry = make_registry(tmp_path)
    result = registry.execute(
        "calculator", {"expression": "23 * (17 + 5)"}, new_session("s")
    )

    assert result["ok"] is True
    assert result["data"]["value"] == 506


def test_calculator_rejects_unsafe_expression(tmp_path):
    registry = make_registry(tmp_path)
    result = registry.execute(
        "calculator",
        {"expression": "__import__('os').system('echo unsafe')"},
        new_session("s"),
    )

    assert result["ok"] is False
    assert "Unsupported expression node" in result["error"]


def test_search_returns_mock_results(tmp_path):
    registry = make_registry(tmp_path)
    result = registry.execute(
        "search", {"query": "Agent 作业 提交物"}, new_session("s")
    )

    assert result["ok"] is True
    assert result["data"]["source"] == "mock"
    assert result["data"]["results"]


def test_read_docs_returns_matching_doc(tmp_path):
    registry = make_registry(tmp_path)
    result = registry.execute("read_docs", {"topic": "runtime"}, new_session("s"))

    assert result["ok"] is True
    assert result["data"]["doc"] == "agent_runtime.md"
    assert "tool_calls" in result["data"]["content"]


def test_todo_create_get_update_and_list(tmp_path):
    registry = make_registry(tmp_path)
    session = new_session("todo")

    created = registry.execute(
        "todo",
        {
            "action": "create",
            "title": "准备笔试提交材料",
            "note": "还缺 README 和录屏",
        },
        session,
    )
    assert created["ok"] is True
    assert created["data"]["task"]["id"] == "task-1"
    assert session["last_active_task_id"] == "task-1"

    got = registry.execute("todo", {"action": "get"}, session)
    assert got["data"]["task"]["title"] == "准备笔试提交材料"

    updated = registry.execute(
        "todo",
        {"action": "update", "status": "in_progress", "note": "开始录屏"},
        session,
    )
    assert updated["data"]["task"]["status"] == "in_progress"
    assert updated["data"]["task"]["notes"][-1] == "开始录屏"

    listed = registry.execute("todo", {"action": "list"}, session)
    assert len(listed["data"]["tasks"]) == 1


def test_tool_schemas_are_openai_compatible(tmp_path):
    registry = make_registry(tmp_path)
    schemas = registry.schemas()

    assert len(schemas) == 4
    json.dumps(schemas)
    assert all(schema["type"] == "function" for schema in schemas)

