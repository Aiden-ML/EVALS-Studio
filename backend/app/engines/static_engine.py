"""Thin white-labeled static analysis and security audit adapters (AST lint + security scanner)."""

import asyncio
import json
import sys
from pathlib import Path
from typing import Any


def _venv_bin(name: str) -> str:
    scripts_dir = Path(sys.executable).resolve().parent
    for candidate in (scripts_dir / f"{name}.exe", scripts_dir / name):
        if candidate.exists():
            return str(candidate)
    return name


async def run_ast_lint_scan(target_dir: Path, timeout_sec: float = 30.0) -> dict[str, Any]:
    """Execute industrial Python AST lint & dead-code scanner and return normalized JSON findings."""
    if not target_dir.exists():
        return {"ok": False, "issues": [], "error": "Target directory not found"}

    cmd = [
        _venv_bin("ruff"),
        "check",
        str(target_dir),
        "--output-format",
        "json",
        "--exit-zero",
    ]
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=timeout_sec)
        raw_out = stdout_b.decode("utf-8", errors="ignore").strip()
        parsed = json.loads(raw_out) if raw_out.startswith("[") else []
        issues: list[dict[str, Any]] = []
        for item in parsed[:50]:
            if not isinstance(item, dict):
                continue
            loc = item.get("location") or {}
            issues.append(
                {
                    "code": str(item.get("code") or "LINT"),
                    "message": str(item.get("message") or ""),
                    "file": str(item.get("filename") or ""),
                    "line": int(loc.get("row") or 0),
                }
            )
        return {
            "ok": True,
            "issues": issues,
            "total": len(parsed),
            "stderr": stderr_b.decode("utf-8", errors="ignore")[:500],
        }
    except Exception as exc:
        return {"ok": False, "issues": [], "total": 0, "error": str(exc)}


async def run_security_static_audit(target_dir: Path, timeout_sec: float = 40.0) -> dict[str, Any]:
    """Execute industrial Python security static audit (injection, hardcoded secrets, unsafe calls)."""
    if not target_dir.exists():
        return {"ok": False, "issues": [], "total": 0, "error": "Target directory not found"}

    cmd = [
        _venv_bin("bandit"),
        "-r",
        str(target_dir),
        "-f",
        "json",
        "-q",
        "--exclude",
        ".venv,node_modules,dist,.git,__pycache__",
    ]
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=timeout_sec)
        raw_out = stdout_b.decode("utf-8", errors="ignore").strip()
        data = json.loads(raw_out) if raw_out.startswith("{") else {}
        results = data.get("results") if isinstance(data.get("results"), list) else []
        issues: list[dict[str, Any]] = []
        for item in results[:50]:
            if not isinstance(item, dict):
                continue
            raw_sev = str(item.get("issue_severity") or "MEDIUM").upper()
            severity = "P0" if raw_sev == "HIGH" else ("P1" if raw_sev == "MEDIUM" else "P2")
            issues.append(
                {
                    "test_id": str(item.get("test_id") or "SEC"),
                    "severity": severity,
                    "confidence": str(item.get("issue_confidence") or "MEDIUM"),
                    "file": str(item.get("filename") or ""),
                    "line": int(item.get("line_number") or 0),
                    "message": str(item.get("issue_text") or ""),
                    "code_snippet": str(item.get("code") or "")[:240],
                }
            )
        return {
            "ok": True,
            "issues": issues,
            "total": len(results),
            "stderr": stderr_b.decode("utf-8", errors="ignore")[:500],
        }
    except Exception as exc:
        return {"ok": False, "issues": [], "total": 0, "error": str(exc)}
