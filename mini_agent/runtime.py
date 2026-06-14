from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .console import safe_print, sanitize_unicode
from .memory import SessionStore, now_iso, safe_session_id
from .prompts import build_messages
from .tools import ToolRegistry


@dataclass
class AgentResponse:
    answer: str
    session_id: str
    steps: int
    stopped_by_limit: bool
    trace: List[Dict[str, Any]]


class AgentRuntime:
    """Self-built Agent loop: LLM decision, tool dispatch, tool result, final answer."""

    def __init__(
        self,
        llm: Any,
        store: SessionStore,
        tools: ToolRegistry,
        trace_dir: Path,
        max_steps: int = 6,
        show_trace: bool = False,
    ) -> None:
        self.llm = llm
        self.store = store
        self.tools = tools
        self.trace_dir = Path(trace_dir)
        self.max_steps = max_steps
        self.show_trace = show_trace
        self.trace_dir.mkdir(parents=True, exist_ok=True)

    def run_turn(self, session_id: str, user_input: str) -> AgentResponse:
        safe_id = safe_session_id(session_id)
        user_input = sanitize_unicode(user_input)
        session = self.store.load(safe_id)
        trace: List[Dict[str, Any]] = []
        turn_id = uuid.uuid4().hex[:12]
        messages = build_messages(
            session=session,
            recent_messages=self.store.recent_messages(session),
            user_input=user_input,
        )

        for step in range(1, self.max_steps + 1):
            try:
                assistant_message = self.llm.complete(messages, self.tools.schemas())
            except Exception as exc:
                answer = (
                    "LLM API 调用失败，请检查 DASHSCOPE_API_KEY、网络、base URL 或模型名。"
                    f"\n错误：{type(exc).__name__}: {exc}"
                )
                self._persist_final(session, user_input, answer)
                self._record_trace(
                    safe_id,
                    turn_id,
                    trace,
                    {
                        "step": step,
                        "llm_action": "error",
                        "error": f"{type(exc).__name__}: {exc}",
                        "final_answer": answer,
                    },
                )
                return AgentResponse(answer, safe_id, step, False, trace)

            tool_calls = assistant_message.get("tool_calls") or []
            if tool_calls:
                messages.append(self._assistant_tool_call_message(assistant_message))
                self._record_trace(
                    safe_id,
                    turn_id,
                    trace,
                    {
                        "step": step,
                        "llm_action": "tool_call",
                        "tool_call_count": len(tool_calls),
                    },
                )

                for call in tool_calls:
                    name = call.get("function", {}).get("name", "")
                    raw_args = call.get("function", {}).get("arguments", "{}")
                    arguments, parse_error = self._parse_arguments(raw_args)
                    if parse_error:
                        result = {"ok": False, "error": parse_error}
                    else:
                        result = self.tools.execute(name, arguments, session)

                    self.store.save(session)
                    self._record_trace(
                        safe_id,
                        turn_id,
                        trace,
                        {
                            "step": step,
                            "llm_action": "tool_result",
                            "tool_name": name,
                            "arguments": arguments,
                            "result": result if result.get("ok") else None,
                            "error": result.get("error"),
                        },
                    )
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call.get("id", f"call-{step}"),
                            "name": name,
                            "content": json.dumps(result, ensure_ascii=False),
                        }
                    )
                continue

            answer = str(assistant_message.get("content") or "").strip()
            if not answer:
                answer = "模型没有返回文本答案。"
            self._persist_final(session, user_input, answer)
            self._record_trace(
                safe_id,
                turn_id,
                trace,
                {
                    "step": step,
                    "llm_action": "final_answer",
                    "final_answer": answer,
                },
            )
            return AgentResponse(answer, safe_id, step, False, trace)

        answer = f"达到最大步数限制 max_steps={self.max_steps}，已停止本轮执行。"
        self._persist_final(session, user_input, answer)
        self._record_trace(
            safe_id,
            turn_id,
            trace,
            {
                "step": self.max_steps,
                "llm_action": "max_steps_exceeded",
                "final_answer": answer,
            },
        )
        return AgentResponse(answer, safe_id, self.max_steps, True, trace)

    def _persist_final(
        self, session: Dict[str, Any], user_input: str, answer: str
    ) -> None:
        self.store.append_message(session, "user", user_input)
        self.store.append_message(session, "assistant", answer)
        self.store.save(session)

    def _record_trace(
        self,
        session_id: str,
        turn_id: str,
        trace: List[Dict[str, Any]],
        event: Dict[str, Any],
    ) -> None:
        record = {
            "ts": now_iso(),
            "session_id": session_id,
            "turn_id": turn_id,
            "step": event.get("step"),
            "llm_action": event.get("llm_action"),
            "tool_name": event.get("tool_name"),
            "arguments": event.get("arguments"),
            "result": event.get("result"),
            "error": event.get("error"),
            "final_answer": event.get("final_answer"),
        }
        for key, value in event.items():
            if key not in record:
                record[key] = value

        trace.append(record)
        trace_path = self.trace_dir / f"{session_id}.jsonl"
        with trace_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

        if self.show_trace:
            safe_print("[trace]", json.dumps(record, ensure_ascii=False))

    def _parse_arguments(self, raw_args: Any) -> Tuple[Dict[str, Any], Optional[str]]:
        if isinstance(raw_args, dict):
            return raw_args, None
        try:
            parsed = json.loads(str(raw_args or "{}"))
        except json.JSONDecodeError as exc:
            return {}, f"Invalid tool arguments JSON: {exc}"
        if not isinstance(parsed, dict):
            return {}, "Tool arguments must be a JSON object."
        return parsed, None

    def _assistant_tool_call_message(self, assistant_message: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "role": "assistant",
            "content": assistant_message.get("content") or "",
            "tool_calls": assistant_message.get("tool_calls") or [],
        }
