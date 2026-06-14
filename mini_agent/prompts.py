from __future__ import annotations

from typing import Any, Dict, List


SYSTEM_PROMPT = """你是一个最小可用 Agent 的运行时测试助手。

你可以直接回答，也可以调用工具。请遵守：
1. 需要精确计算时调用 calculator。
2. 只要用户要求“创建任务”“记录待办”“查询进度”“更新状态”，或说“刚才那个任务”“继续推进”“进度怎样”，必须优先调用 todo。即使任务标题或备注中出现 README、文档、录屏等词，也仍然调用 todo。
3. 需要查找作业要求、示例资料或外部信息时调用 search。当前 search 是 mock 工具，回答时可以说明来源是本地 mock。
4. 只有用户明确要求查看或读取本项目设计文档时，才调用 read_docs。不要因为任务内容提到 README 就调用 read_docs。
5. 工具结果足够回答时，给出最终答案；不要无限调用工具。
6. 回答要简洁、具体，并说明已经完成的动作或下一步。
"""


def build_memory_context(session: Dict[str, Any]) -> str:
    tasks = session.get("tasks", {})
    last_active = session.get("last_active_task_id")
    lines: List[str] = [
        "SESSION MEMORY",
        f"session_id: {session.get('session_id', 'default')}",
        f"last_active_task_id: {last_active or 'None'}",
    ]

    warning = session.get("memory_warning")
    if warning:
        lines.append(f"memory_warning: {warning}")

    if not tasks:
        lines.append("tasks: none")
    else:
        lines.append("tasks:")
        for task_id, task in tasks.items():
            title = task.get("title", "")
            status = task.get("status", "pending")
            notes = task.get("notes", [])
            last_note = notes[-1] if notes else ""
            lines.append(
                f"- {task_id}: title={title}; status={status}; last_note={last_note}"
            )

    return "\n".join(lines)


def build_messages(
    session: Dict[str, Any], recent_messages: List[Dict[str, str]], user_input: str
) -> List[Dict[str, str]]:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "system", "content": build_memory_context(session)},
        *recent_messages,
        {"role": "user", "content": user_input},
    ]
