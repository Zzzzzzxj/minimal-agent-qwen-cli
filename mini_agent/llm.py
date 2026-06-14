from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

import httpx


DEFAULT_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
DEFAULT_MODEL = "qwen-plus"


class LLMConfigurationError(RuntimeError):
    pass


class QwenChatClient:
    """Thin wrapper around DashScope/Qwen OpenAI-compatible Chat Completions."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        temperature: float = 0.2,
    ) -> None:
        self.api_key = api_key or os.getenv("DASHSCOPE_API_KEY")
        self.base_url = base_url or os.getenv("DASHSCOPE_BASE_URL", DEFAULT_BASE_URL)
        self.model = model or os.getenv("DASHSCOPE_MODEL", DEFAULT_MODEL)
        self.temperature = temperature
        self.trust_env = os.getenv("DASHSCOPE_TRUST_ENV", "false").lower() in {
            "1",
            "true",
            "yes",
        }

        if not self.api_key:
            raise LLMConfigurationError(
                "DASHSCOPE_API_KEY is missing. Set it before running the CLI."
            )

        try:
            from openai import OpenAI
        except ImportError as exc:
            raise LLMConfigurationError(
                "openai package is not installed. Run: pip install -r requirements.txt"
            ) from exc

        self.client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            http_client=httpx.Client(trust_env=self.trust_env),
        )

    def complete(
        self, messages: List[Dict[str, Any]], tools: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        response = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            tools=tools,
            tool_choice="auto",
            temperature=self.temperature,
        )
        message = response.choices[0].message
        result: Dict[str, Any] = {
            "role": "assistant",
            "content": message.content or "",
        }

        tool_calls = getattr(message, "tool_calls", None) or []
        if tool_calls:
            result["tool_calls"] = [
                {
                    "id": call.id,
                    "type": call.type,
                    "function": {
                        "name": call.function.name,
                        "arguments": call.function.arguments or "{}",
                    },
                }
                for call in tool_calls
            ]

        return result
