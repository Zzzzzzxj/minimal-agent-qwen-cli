from __future__ import annotations

import ast
import math
import operator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .memory import now_iso


ToolArgs = Dict[str, Any]
ToolData = Dict[str, Any]
ToolFn = Callable[[ToolArgs, "ToolContext"], ToolData]


@dataclass
class ToolContext:
    session: Dict[str, Any]
    docs_dir: Path


@dataclass
class Tool:
    name: str
    description: str
    parameters: Dict[str, Any]
    handler: ToolFn

    def schema(self) -> Dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class ToolRegistry:
    def __init__(self, docs_dir: Path) -> None:
        self.docs_dir = Path(docs_dir)
        self._tools: Dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def schemas(self) -> List[Dict[str, Any]]:
        return [tool.schema() for tool in self._tools.values()]

    def execute(
        self, name: str, arguments: ToolArgs, session: Dict[str, Any]
    ) -> Dict[str, Any]:
        tool = self._tools.get(name)
        if tool is None:
            return {"ok": False, "error": f"Unknown tool: {name}"}

        try:
            data = tool.handler(arguments, ToolContext(session=session, docs_dir=self.docs_dir))
            return {"ok": True, "data": data}
        except Exception as exc:
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}
_UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def _eval_math_node(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval_math_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.Num):
        return node.n
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
        left = _eval_math_node(node.left)
        right = _eval_math_node(node.right)
        return _BIN_OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return _UNARY_OPS[type(node.op)](_eval_math_node(node.operand))
    raise ValueError(f"Unsupported expression node: {type(node).__name__}")


def calculator_tool(arguments: ToolArgs, _: ToolContext) -> ToolData:
    expression = str(arguments.get("expression", "")).strip()
    if not expression:
        raise ValueError("expression is required")
    if len(expression) > 200:
        raise ValueError("expression is too long")

    parsed = ast.parse(expression, mode="eval")
    value = _eval_math_node(parsed)
    if not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("result is not finite")

    normalized = int(value) if isinstance(value, float) and value.is_integer() else value
    return {"expression": expression, "value": normalized}


MOCK_SEARCH_INDEX = [
    {
        "title": "最小 Agent 作业提交要求",
        "url": "mock://assignment/submission",
        "content": "提交内容包括代码链接、终端或网页操作录屏 README、运行方式、系统设计、memory 召回时机与放置方式、AI Prompt 与问题解决记录。",
    },
    {
        "title": "Agent runtime 基本循环",
        "url": "mock://agent/runtime-loop",
        "content": "最小 Agent 循环包括接收用户输入、判断是否调用工具、执行工具、读取工具结果、继续下一步并最终回答。",
    },
    {
        "title": "工具与 trace",
        "url": "mock://agent/tools-trace",
        "content": "一个可验收 Agent 应提供多个工具、最大步数限制、异常处理，以及每一步工具调用 trace 或执行日志。",
    },
]


def search_tool(arguments: ToolArgs, _: ToolContext) -> ToolData:
    query = str(arguments.get("query", "")).strip()
    if not query:
        raise ValueError("query is required")

    lowered = query.lower()
    scored = []
    for item in MOCK_SEARCH_INDEX:
        haystack = f"{item['title']} {item['content']}".lower()
        score = sum(1 for token in lowered.split() if token and token in haystack)
        if score == 0 and any(char in haystack for char in lowered):
            score = 1
        scored.append((score, item))

    results = [item for score, item in sorted(scored, key=lambda pair: pair[0], reverse=True) if score > 0]
    if not results:
        results = MOCK_SEARCH_INDEX[:1]

    return {"query": query, "source": "mock", "results": results[:3]}


def read_docs_tool(arguments: ToolArgs, context: ToolContext) -> ToolData:
    topic = str(arguments.get("topic", "")).strip().lower()
    docs_dir = context.docs_dir
    if not docs_dir.exists():
        raise FileNotFoundError(f"docs directory not found: {docs_dir}")

    docs = sorted(docs_dir.glob("*.md"))
    if not docs:
        raise FileNotFoundError("no markdown docs found")

    if not topic:
        return {
            "available_docs": [path.name for path in docs],
            "hint": "Call read_docs again with a topic or file-like keyword.",
        }

    best_path: Optional[Path] = None
    best_score = -1
    for path in docs:
        text = path.read_text(encoding="utf-8")
        haystack = f"{path.stem} {text}".lower()
        score = haystack.count(topic)
        for token in topic.split():
            score += haystack.count(token)
        if score > best_score:
            best_score = score
            best_path = path

    if best_path is None:
        raise FileNotFoundError("no matching doc found")

    content = best_path.read_text(encoding="utf-8")
    return {
        "topic": topic,
        "doc": best_path.name,
        "content": content[:1200],
        "truncated": len(content) > 1200,
    }


def _next_task_id(tasks: Dict[str, Any]) -> str:
    index = 1
    while f"task-{index}" in tasks:
        index += 1
    return f"task-{index}"


def todo_tool(arguments: ToolArgs, context: ToolContext) -> ToolData:
    action = str(arguments.get("action", "")).strip().lower()
    session = context.session
    tasks = session.setdefault("tasks", {})
    if not isinstance(tasks, dict):
        session["tasks"] = {}
        tasks = session["tasks"]

    if action == "create":
        title = str(arguments.get("title", "")).strip()
        if not title:
            raise ValueError("title is required for create")
        status = str(arguments.get("status", "pending")).strip() or "pending"
        note = str(arguments.get("note", "")).strip()
        task_id = _next_task_id(tasks)
        task = {
            "id": task_id,
            "title": title,
            "status": status,
            "notes": [note] if note else [],
            "created_at": now_iso(),
            "updated_at": now_iso(),
        }
        tasks[task_id] = task
        session["last_active_task_id"] = task_id
        return {"action": "create", "task": task}

    if action == "list":
        return {"action": "list", "tasks": list(tasks.values())}

    task_id = str(arguments.get("task_id") or session.get("last_active_task_id") or "").strip()
    if not task_id:
        raise ValueError("task_id is required unless last_active_task_id exists")
    if task_id not in tasks:
        raise KeyError(f"task not found: {task_id}")

    task = tasks[task_id]
    session["last_active_task_id"] = task_id

    if action == "get":
        return {"action": "get", "task": task}

    if action == "update":
        status = str(arguments.get("status", "")).strip()
        note = str(arguments.get("note", "")).strip()
        if status:
            task["status"] = status
        if note:
            task.setdefault("notes", []).append(note)
        task["updated_at"] = now_iso()
        return {"action": "update", "task": task}

    raise ValueError("action must be one of create, get, update, list")


def build_default_registry(docs_dir: Path) -> ToolRegistry:
    registry = ToolRegistry(docs_dir=docs_dir)
    registry.register(
        Tool(
            name="calculator",
            description="Safely evaluate a basic arithmetic expression with +, -, *, /, // and %.",
            parameters={
                "type": "object",
                "properties": {
                    "expression": {
                        "type": "string",
                        "description": "Arithmetic expression, for example 23 * (17 + 5).",
                    }
                },
                "required": ["expression"],
                "additionalProperties": False,
            },
            handler=calculator_tool,
        )
    )
    registry.register(
        Tool(
            name="search",
            description="Mock search over a small local index for assignment and Agent facts.",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query."}
                },
                "required": ["query"],
                "additionalProperties": False,
            },
            handler=search_tool,
        )
    )
    registry.register(
        Tool(
            name="read_docs",
            description="Read local project design docs only when the user explicitly asks to inspect project documentation. Do not use this to create tasks that mention README.",
            parameters={
                "type": "object",
                "properties": {
                    "topic": {
                        "type": "string",
                        "description": "Topic or keyword, such as runtime or memory.",
                    }
                },
                "required": ["topic"],
                "additionalProperties": False,
            },
            handler=read_docs_tool,
        )
    )
    registry.register(
        Tool(
            name="todo",
            description="Create, list, get, or update persistent tasks in the current session. Always use this for create-task, todo, progress, or continue-task requests, even when a task mentions README or docs.",
            parameters={
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["create", "list", "get", "update"],
                    },
                    "title": {"type": "string"},
                    "task_id": {"type": "string"},
                    "status": {"type": "string"},
                    "note": {"type": "string"},
                },
                "required": ["action"],
                "additionalProperties": False,
            },
            handler=todo_tool,
        )
    )
    return registry
