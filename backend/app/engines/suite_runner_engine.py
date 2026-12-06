"""Thin white-labeled adapter for the multi-protocol declarative integration suite binary."""

import asyncio
import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

import yaml

from ..config import BACKEND_ROOT
from ..services.sandbox_service import execute_declarative_suite


def get_runner_binary() -> Path | None:
    """Locate the bundled white-labeled integration runner binary if present."""
    for name in ("evals-runner.exe", "evals-runner"):
        candidate = BACKEND_ROOT / "bin" / name
        if candidate.exists() and candidate.stat().st_size > 100_000:
            return candidate
    return None


async def run_yaml_integration_suite(
    suite_dict: dict[str, Any],
    *,
    base_url: str | None = None,
    timeout_sec: float = 60.0,
) -> dict[str, Any]:
    """
    Execute a declarative YAML integration test suite via the native multi-protocol binary runner.
    Falls back seamlessly to the in-process HTTP+SQLite runner for lightweight SQL-only probes
    or when the binary is not installed on the current OS.
    """
    binary = get_runner_binary()
    raw_cases = suite_dict.get("testcases") or []
    if not raw_cases:
        return {"engine": "evals-runner", "total": 0, "passed": 0, "failed": 0, "cases": []}

    # Check if steps use native YAML runner schema (exec/http/sql with assertions) vs simplified SQLite steps
    uses_native_schema = any(
        isinstance(step, dict) and ("assertions" in step or step.get("type") in ("exec", "web", "redis", "mongo"))
        for tc in raw_cases
        if isinstance(tc, dict)
        for step in (tc.get("steps") or [])
    )

    if binary is None or not uses_native_schema:
        res = await execute_declarative_suite(suite_dict, base_url=base_url, timeout_sec=min(timeout_sec, 20.0))
        res["engine"] = "evals-runner-sql" if binary else "evals-runner-local"
        res["binary_ready"] = binary is not None
        return res

    tmp_dir = Path(tempfile.mkdtemp(prefix="evals_suite_"))
    try:
        suite_file = tmp_dir / "suite.evals.yml"
        out_dir = tmp_dir / "out"
        out_dir.mkdir(parents=True, exist_ok=True)
        suite_file.write_text(yaml.safe_dump(suite_dict, allow_unicode=True, sort_keys=False), encoding="utf-8")

        cmd = [
            str(binary),
            "run",
            str(suite_file),
            "--format",
            "json",
            "--output-dir",
            str(out_dir),
        ]
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            cwd=str(tmp_dir),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=timeout_sec)

        result_json_path = out_dir / "test_results.json"
        cases_out: list[dict[str, Any]] = []
        passed = 0
        failed = 0
        if result_json_path.exists():
            data = json.loads(result_json_path.read_text(encoding="utf-8", errors="ignore"))
            for ts in data.get("test_suites") or []:
                for tc in ts.get("test_cases") or []:
                    tc_status = str(tc.get("status") or "").upper()
                    tc_ok = tc_status == "PASS"
                    if tc_ok:
                        passed += 1
                    else:
                        failed += 1
                    errs = [str(e.get("value") or e) for e in (tc.get("errors") or [])]
                    cases_out.append(
                        {
                            "name": str(tc.get("name") or "case"),
                            "passed": tc_ok,
                            "logs": errs or [f"Status: {tc_status}"],
                        }
                    )
        else:
            ok = proc.returncode == 0
            passed = len(raw_cases) if ok else 0
            failed = 0 if ok else len(raw_cases)
            cases_out.append(
                {
                    "name": str(suite_dict.get("name") or "suite"),
                    "passed": ok,
                    "logs": [
                        stdout_b.decode("utf-8", errors="ignore")[:800],
                        stderr_b.decode("utf-8", errors="ignore")[:500],
                    ],
                }
            )

        return {
            "engine": "evals-runner-binary",
            "binary_ready": True,
            "total": passed + failed,
            "passed": passed,
            "failed": failed,
            "cases": cases_out,
        }
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
