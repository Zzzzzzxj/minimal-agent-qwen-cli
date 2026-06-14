from __future__ import annotations

import sys
from typing import Any, TextIO


def sanitize_unicode(text: str) -> str:
    """Replace lone surrogate code points so JSON/UTF-8 writes cannot fail."""

    return text.encode("utf-8", errors="replace").decode("utf-8")


def safe_print(
    *values: Any,
    sep: str = " ",
    end: str = "\n",
    file: TextIO = None,
) -> None:
    """Print without crashing when a Windows console cannot encode a character."""

    target = file or sys.stdout
    text = sep.join(str(value) for value in values) + end
    try:
        target.write(text)
    except UnicodeEncodeError:
        encoding = getattr(target, "encoding", None) or "utf-8"
        sanitized = text.encode(encoding, errors="replace").decode(
            encoding, errors="replace"
        )
        target.write(sanitized)
