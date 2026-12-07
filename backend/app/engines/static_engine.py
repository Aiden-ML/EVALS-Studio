"""Thin white-labeled static analysis and security audit adapters (AST lint + multi-engine SAST)."""

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from ..config import BACKEND_ROOT


def _venv_bin(name: str) -> str:
    scripts_dir = Path(sys.executable).resolve().parent
    for candidate in (scripts_dir / f"{name}.exe", scripts_dir / name):
        if candidate.exists():
            return str(candidate)
    return name


def _get_sast_taint_binary() -> Path | None:
    """Locate bundled native taint SAST binary (Opengrep) if installed under backend/bin."""
    for rel in (
        Path("opengrep") / "opengrep.exe",
        Path("opengrep") / "opengrep",
        Path("opengrep.exe"),
        Path("opengrep"),
    ):
        cand = BACKEND_ROOT / "bin" / rel
        if cand.exists() and cand.is_file():
            return cand
    return None


def _get_sast_security_rule_dirs() -> list[Path]:
    """Collect official Python/Web security rule packs if installed alongside the SAST binary."""
    rules_root = BACKEND_ROOT / "bin" / "opengrep-rules" / "python"
    if not rules_root.exists():
        return []
    preferred = (
        "lang/security",
        "flask/security",
        "fastapi/security",
        "django/security",
        "cryptography/security",
        "pycryptodome/security",
        "jwt/security",
        "jinja2/security",
        "sqlalchemy/security",
        "requests/security",
    )
    return [rules_root / rel for rel in preferred if (rules_root / rel).exists()]


async def run_ast_lint_scan(target_dir: Path, timeout_sec: float = 30.0) -> dict[str, Any]:
    """Execute industrial Python AST lint & dead-code scanner and return normalized JSON findings."""
    if not target_dir.exists():
        return {"ok": False, "issues": [], "total": 0, "error": "Target directory not found"}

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
        for item in parsed[:500]:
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


async def _run_bandit_pass(target_dir: Path, timeout_sec: float) -> tuple[bool, list[dict[str, Any]], str]:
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
        for item in results[:5000]:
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
                    "engine": "ast-sec",
                }
            )
        return True, issues, stderr_b.decode("utf-8", errors="ignore")[:500]
    except Exception as exc:
        return False, [], str(exc)


async def _run_taint_sast_pass(target_dir: Path, timeout_sec: float) -> tuple[bool, list[dict[str, Any]], str]:
    binary = _get_sast_taint_binary()
    rule_dirs = _get_sast_security_rule_dirs()
    if binary is None or not rule_dirs:
        return False, [], "taint SAST binary or rule packs not installed"

    cmd = [
        str(binary),
        "scan",
        "--json",
        "--quiet",
        "--exclude",
        ".venv",
        "--exclude",
        "node_modules",
        "--exclude",
        "dist",
    ]
    for rd in rule_dirs:
        cmd.extend(["-f", str(rd)])
    cmd.append(str(target_dir))

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=timeout_sec)
        raw_out = stdout_b.decode("utf-8", errors="ignore").strip()
        if not raw_out.startswith("{"):
            return False, [], stderr_b.decode("utf-8", errors="ignore")[:500]
        data = json.loads(raw_out)
        results = data.get("results") if isinstance(data.get("results"), list) else []
        issues: list[dict[str, Any]] = []
        for item in results[:5000]:
            if not isinstance(item, dict):
                continue
            extra = item.get("extra") or {}
            raw_sev = str(extra.get("severity") or "WARNING").upper()
            severity = "P0" if raw_sev == "ERROR" else ("P1" if raw_sev == "WARNING" else "P2")
            check_id = str(item.get("check_id") or "TAINT")
            short_rule = check_id.split(".")[-1]
            start_line = int((item.get("start") or {}).get("line") or 0)
            issues.append(
                {
                    "test_id": short_rule,
                    "severity": severity,
                    "confidence": "HIGH" if raw_sev == "ERROR" else "MEDIUM",
                    "file": str(item.get("path") or ""),
                    "line": start_line,
                    "message": str(extra.get("message") or short_rule)[:300],
                    "code_snippet": str(extra.get("lines") or "")[:240],
                    "engine": "taint-sast",
                }
            )
        return True, issues, stderr_b.decode("utf-8", errors="ignore")[:500]
    except Exception as exc:
        return False, [], str(exc)


async def run_security_static_audit(target_dir: Path, timeout_sec: float = 60.0) -> dict[str, Any]:
    """
    Execute dual-engine Python static security audit (AST security rules + taint SAST rules when available).
    Deduplicates findings across engines while gracefully degrading when optional binaries are absent.
    """
    if not target_dir.exists():
        return {"ok": False, "issues": [], "total": 0, "error": "Target directory not found"}

    (b_ok, b_issues, b_err), (t_ok, t_issues, t_err) = await asyncio.gather(
        _run_bandit_pass(target_dir, timeout_sec),
        _run_taint_sast_pass(target_dir, timeout_sec),
    )

    if not b_ok and not t_ok:
        return {"ok": False, "issues": [], "total": 0, "error": b_err or t_err}

    merged: list[dict[str, Any]] = []
    seen: set[tuple[str, int, str]] = set()
    for iss in t_issues + b_issues:
        key = (Path(iss["file"]).name.lower(), int(iss["line"]), iss["test_id"])
        if key not in seen:
            seen.add(key)
            merged.append(iss)

    engines_used = [name for ok, name in ((t_ok, "taint-sast"), (b_ok, "ast-sec")) if ok]
    return {
        "ok": True,
        "issues": merged,
        "total": len(merged),
        "engines_used": engines_used,
        "stderr": (b_err or t_err)[:500],
    }
