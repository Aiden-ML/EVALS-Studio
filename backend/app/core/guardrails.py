"""Kernel-level enterprise guardrails: secret redaction, timeout circuit-breaking, and fault isolation."""

import asyncio
from collections.abc import Awaitable, Callable
import re
import time
from typing import Any, TypeVar

T = TypeVar("T")

# Common credential patterns redacted before outbound LLM calls or report persistence.
SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bsk-[A-Za-z0-9_-]{12,}\b"), "sk-***REDACTED***"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"), "ghp_***REDACTED***"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "AKIA***REDACTED***"),
    (
        re.compile(
            r"(?i)\b(api[_-]?key|secret[_-]?key|access[_-]?token|password|passwd|db_pass)\s*([:=])\s*['\"]?([A-Za-z0-9_\-./+]{8,})['\"]?"
        ),
        r"\1\2***REDACTED***",
    ),
    (
        re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
        "***PRIVATE_KEY_REDACTED***",
    ),
]


def redact_secrets(text: str) -> str:
    """Mask sensitive tokens, API keys, and private keys in free text."""
    if not text:
        return ""
    cleaned = text
    for pattern, replacement in SECRET_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


async def run_with_timeout(
    coro_factory: Callable[[], Awaitable[T]],
    timeout_sec: float = 120.0,
) -> tuple[T | None, str | None, int]:
    """
    Execute an async operation under a strict timeout and fault boundary.
    Returns: (result, error_message, elapsed_ms)
    """
    t0 = time.perf_counter()
    try:
        result = await asyncio.wait_for(coro_factory(), timeout=timeout_sec)
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        return result, None, elapsed_ms
    except asyncio.TimeoutError:
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        return None, f"执行超时熔断（超过 {int(timeout_sec)}s 硬上限）", elapsed_ms
    except Exception as exc:
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        return None, f"节点执行异常已隔离: {redact_secrets(str(exc))}", elapsed_ms


def safe_truncate(text: str, limit: int = 16000) -> str:
    """Truncate overly large payloads while preserving head and tail context."""
    if len(text) <= limit:
        return text
    head = limit * 3 // 4
    tail = limit - head
    return f"{text[:head]}\n\n... [truncated {len(text) - limit} chars] ...\n\n{text[-tail:]}"


def scan_secret_leaks(diff_or_code: str) -> list[dict[str, Any]]:
    """Detect raw secret patterns inside source diffs for static hygiene checks."""
    hits: list[dict[str, Any]] = []
    for idx, line in enumerate(diff_or_code.splitlines(), start=1):
        # Skip deleted diff lines
        if line.startswith("-") and not line.startswith("---"):
            continue
        for pattern, _ in SECRET_PATTERNS:
            if pattern.search(line):
                hits.append(
                    {
                        "line": idx,
                        "snippet": redact_secrets(line.strip())[:120],
                    }
                )
                break
    return hits
