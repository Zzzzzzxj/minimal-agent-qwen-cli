from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


SESSION_ID_PATTERN = re.compile(r"[^a-zA-Z0-9_.-]+")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def safe_session_id(session_id: str) -> str:
    cleaned = SESSION_ID_PATTERN.sub("-", session_id.strip())
    return cleaned.strip(".-") or "default"


def new_session(session_id: str) -> Dict[str, Any]:
    ts = now_iso()
    return {
        "session_id": safe_session_id(session_id),
        "created_at": ts,
        "updated_at": ts,
        "messages": [],
        "tasks": {},
        "last_active_task_id": None,
    }


class SessionStore:
    """JSON-backed session storage.

    The runtime owns the Agent loop; this class only persists and loads state.
    """

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = Path(base_dir)
        self.sessions_dir = self.base_dir / "sessions"
        self.sessions_dir.mkdir(parents=True, exist_ok=True)

    def path_for(self, session_id: str) -> Path:
        return self.sessions_dir / f"{safe_session_id(session_id)}.json"

    def load(self, session_id: str) -> Dict[str, Any]:
        path = self.path_for(session_id)
        if not path.exists():
            return new_session(session_id)

        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            session = new_session(session_id)
            session["memory_warning"] = (
                f"Session file was invalid JSON and was reset in memory: {exc}"
            )
            return session

        if not isinstance(raw, dict):
            session = new_session(session_id)
            session["memory_warning"] = "Session file did not contain a JSON object."
            return session

        return self._normalize(raw, session_id)

    def save(self, session: Dict[str, Any]) -> None:
        session["session_id"] = safe_session_id(str(session.get("session_id", "default")))
        session["updated_at"] = now_iso()
        self.sessions_dir.mkdir(parents=True, exist_ok=True)
        self.path_for(session["session_id"]).write_text(
            json.dumps(session, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def append_message(self, session: Dict[str, Any], role: str, content: str) -> None:
        session.setdefault("messages", []).append(
            {"role": role, "content": content, "ts": now_iso()}
        )

    def recent_messages(
        self, session: Dict[str, Any], limit: int = 6
    ) -> List[Dict[str, str]]:
        messages = session.get("messages", [])
        recent = messages[-limit:] if isinstance(messages, list) else []
        return [
            {"role": str(item.get("role", "user")), "content": str(item.get("content", ""))}
            for item in recent
            if isinstance(item, dict) and item.get("role") in {"user", "assistant"}
        ]

    def _normalize(self, raw: Dict[str, Any], session_id: str) -> Dict[str, Any]:
        session = new_session(session_id)
        session.update(raw)
        session["session_id"] = safe_session_id(str(session.get("session_id", session_id)))
        if not isinstance(session.get("messages"), list):
            session["messages"] = []
        if not isinstance(session.get("tasks"), dict):
            session["tasks"] = {}
        if "last_active_task_id" not in session:
            session["last_active_task_id"] = None
        return session

