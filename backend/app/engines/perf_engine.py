"""White-labeled async HTTP latency & throughput performance baseline engine."""

import asyncio
import math
import time
from typing import Any

import httpx

from ..core.guardrails import validate_outbound_url


def _percentile(sorted_vals: list[float], pct: float) -> float:
    """Compute nearest-rank percentile on a sorted list of latency samples (ms)."""
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 2)
    idx = max(0, min(len(sorted_vals) - 1, math.ceil((pct / 100.0) * len(sorted_vals)) - 1))
    return round(sorted_vals[idx], 2)


async def run_http_perf_baseline(
    *,
    url: str,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    json_body: Any = None,
    concurrency: int = 5,
    total_requests: int = 25,
    timeout_sec: float = 10.0,
) -> dict[str, Any]:
    """
    Execute a bounded concurrent HTTP load baseline against a target endpoint and compute
    exact RPS, status distribution, error rate, and min/avg/P50/P90/P95/P99/max latency metrics.
    """
    url = validate_outbound_url(url)
    safe_concurrency = max(1, min(concurrency, 50))
    safe_total = max(1, min(total_requests, 500))
    sem = asyncio.Semaphore(safe_concurrency)

    latencies_ms: list[float] = []
    status_counts: dict[str, int] = {}
    errors: list[str] = []

    async def _one_request(client: httpx.AsyncClient) -> None:
        async with sem:
            t0 = time.perf_counter()
            try:
                resp = await client.request(method.upper(), url, headers=headers, json=json_body)
                elapsed = (time.perf_counter() - t0) * 1000.0
                latencies_ms.append(elapsed)
                code_key = str(resp.status_code)
                status_counts[code_key] = status_counts.get(code_key, 0) + 1
                if resp.status_code >= 400:
                    errors.append(f"HTTP {resp.status_code}")
            except Exception as exc:
                elapsed = (time.perf_counter() - t0) * 1000.0
                latencies_ms.append(elapsed)
                status_counts["ERR"] = status_counts.get("ERR", 0) + 1
                errors.append(str(exc)[:120])

    wall_start = time.perf_counter()
    limits = httpx.Limits(max_connections=safe_concurrency * 2, max_keepalive_connections=safe_concurrency)
    async with httpx.AsyncClient(timeout=timeout_sec, limits=limits) as client:
        await asyncio.gather(*[_one_request(client) for _ in range(safe_total)])
    wall_sec = max(time.perf_counter() - wall_start, 0.001)

    latencies_ms.sort()
    failed = len(errors)
    succeeded = safe_total - failed
    error_rate_pct = round((failed / safe_total) * 100.0, 2)
    rps = round(safe_total / wall_sec, 2)

    return {
        "engine": "evals-perf-async",
        "url": url,
        "method": method.upper(),
        "concurrency": safe_concurrency,
        "total_requests": safe_total,
        "succeeded": succeeded,
        "failed": failed,
        "error_rate_pct": error_rate_pct,
        "wall_sec": round(wall_sec, 3),
        "rps": rps,
        "min_ms": round(latencies_ms[0], 2) if latencies_ms else 0.0,
        "avg_ms": round(sum(latencies_ms) / len(latencies_ms), 2) if latencies_ms else 0.0,
        "p50_ms": _percentile(latencies_ms, 50),
        "p90_ms": _percentile(latencies_ms, 90),
        "p95_ms": _percentile(latencies_ms, 95),
        "p99_ms": _percentile(latencies_ms, 99),
        "max_ms": round(latencies_ms[-1], 2) if latencies_ms else 0.0,
        "status_counts": status_counts,
        "sample_errors": errors[:5],
    }
