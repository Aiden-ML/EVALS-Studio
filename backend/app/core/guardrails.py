"""Kernel-level enterprise guardrails: secret redaction, timeout circuit-breaking, and fault isolation."""

import asyncio
import ipaddress
import re
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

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


async def run_with_timeout[T](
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
    except TimeoutError:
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


_FORBIDDEN_REPORT_PREFIXES = (
    "/etc",
    "/usr",
    "/bin",
    "/sbin",
    "/boot",
    "/proc",
    "/sys",
    "c:/windows",
    "c:/program files",
    "c:/program files (x86)",
)

_BLOCKED_SSRF_HOSTS = {
    "169.254.169.254",
    "169.254.170.2",
    "metadata.google.internal",
    "metadata.azure.com",
    "metadata",
}


def validate_report_dir(path_str: str) -> str:
    """Validate report persistence directory against path traversal and OS system directories."""
    cleaned = (path_str or "").strip()
    if not cleaned:
        raise ValueError("报告目录路径不能为空")
    if "\x00" in cleaned:
        raise ValueError("报告目录包含非法空字节")
    parts = re.split(r"[\\/]+", cleaned)
    if ".." in parts:
        raise ValueError("安全拦截：报告目录不允许包含 '..' 路径穿越段")

    normalized = Path(cleaned).expanduser().as_posix().replace("\\", "/").lower().rstrip("/")
    for prefix in _FORBIDDEN_REPORT_PREFIXES:
        if normalized == prefix or normalized.startswith(prefix + "/"):
            raise ValueError(f"安全拦截：禁止将报告写入受保护系统目录 ({cleaned})")
    target_path = Path(cleaned).expanduser()
    if target_path.exists() and target_path.is_file():
        raise ValueError(f"非法报告目录：目标路径已存在且是普通文件 ({cleaned})")
    return cleaned


def validate_outbound_url(url: str) -> str:
    """Validate outbound HTTP(S) targets and block cloud metadata, link-local, and unspecified SSRF endpoints."""
    cleaned = (url or "").strip()
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(f"非法目标 URL：仅允许 http:// 或 https:// 协议 ({cleaned})")
    host = (parsed.hostname or "").lower().strip(".")
    if not host or host in _BLOCKED_SSRF_HOSTS:
        raise ValueError(f"安全拦截：禁止访问云元数据或受限目标地址 ({host})")
    # Parse IP literals (including IPv4-mapped IPv6 such as ::ffff:169.254.169.254)
    try:
        ip_obj = ipaddress.ip_address(host)
        if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
            ip_obj = ip_obj.ipv4_mapped
        if ip_obj.is_link_local or ip_obj.is_unspecified or ip_obj.is_multicast:
            raise ValueError(f"安全拦截：禁止访问链路本地/未指定网络地址 ({host})")
    except ValueError as exc:
        if "安全拦截" in str(exc):
            raise
        # Non-IP hostname; already checked against blocked metadata hostnames above
    return cleaned
