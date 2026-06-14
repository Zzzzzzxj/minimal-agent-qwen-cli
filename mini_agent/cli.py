from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import List, Optional

from .console import safe_print
from .llm import LLMConfigurationError, QwenChatClient
from .memory import SessionStore
from .runtime import AgentRuntime
from .tools import build_default_registry


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def load_local_env(path: Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Minimal self-built Qwen CLI Agent")
    parser.add_argument("--session", default="default", help="Session id for memory.")
    parser.add_argument("--max-steps", type=int, default=6, help="Max Agent loop steps.")
    parser.add_argument(
        "--show-trace", action="store_true", help="Print every trace event to terminal."
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    if args.max_steps < 1:
        safe_print("--max-steps 必须大于等于 1")
        return 2

    load_local_env(PROJECT_ROOT / ".env")

    try:
        llm = QwenChatClient()
    except LLMConfigurationError as exc:
        safe_print(f"配置错误：{exc}")
        safe_print("示例：$env:DASHSCOPE_API_KEY=\"your_api_key\"")
        return 2

    store = SessionStore(PROJECT_ROOT / "data")
    registry = build_default_registry(PROJECT_ROOT / "docs")
    runtime = AgentRuntime(
        llm=llm,
        store=store,
        tools=registry,
        trace_dir=PROJECT_ROOT / "data" / "traces",
        max_steps=args.max_steps,
        show_trace=args.show_trace,
    )

    safe_print("Minimal Qwen Agent CLI")
    safe_print(
        f"session={args.session} max_steps={args.max_steps} show_trace={args.show_trace}"
    )
    safe_print("输入 exit 或 quit 退出。")

    while True:
        try:
            user_input = input("\nyou> ").strip()
        except (EOFError, KeyboardInterrupt):
            safe_print("\nbye")
            return 0

        if user_input.lower() in {"exit", "quit"}:
            safe_print("bye")
            return 0
        if not user_input:
            continue

        response = runtime.run_turn(args.session, user_input)
        safe_print(f"agent> {response.answer}")


if __name__ == "__main__":
    raise SystemExit(main())
