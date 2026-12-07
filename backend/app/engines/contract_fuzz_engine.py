"""Thin white-labeled OpenAPI schema contract & property-based boundary fuzzing adapter."""

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from ..core.guardrails import validate_outbound_url


def _venv_bin(name: str) -> str:
    scripts_dir = Path(sys.executable).resolve().parent
    for candidate in (scripts_dir / f"{name}.exe", scripts_dir / name):
        if candidate.exists():
            return str(candidate)
    return name


def discover_openapi_spec(repo_dir: Path | None) -> Path | None:
    """Search a repository directory for standard OpenAPI / Swagger specification files."""
    if not repo_dir or not repo_dir.exists():
        return None
    candidates = [
        "openapi.json",
        "openapi.yaml",
        "openapi.yml",
        "swagger.json",
        "swagger.yaml",
        "swagger.yml",
        "docs/openapi.json",
        "docs/openapi.yaml",
        "docs/openapi.yml",
        "api/openapi.yaml",
        "api/openapi.yml",
        "openapi_specs/openapi3.yml",
        "openapi_specs/openapi3.yaml",
    ]
    for rel in candidates:
        p = repo_dir / rel
        if p.exists() and p.is_file():
            return p

    # Shallow discovery (depth <= 3) for non-standard spec filenames such as openapi_specs/openapi3.yml
    ignore_dirs = {".git", "node_modules", ".venv", "venv", "dist", "build", "__pycache__"}
    for path in sorted(repo_dir.rglob("*")):
        if any(part in ignore_dirs for part in path.parts):
            continue
        try:
            rel_parts = path.relative_to(repo_dir).parts
        except ValueError:
            continue
        if len(rel_parts) > 3 or not path.is_file():
            continue
        lower = path.name.lower()
        if path.suffix.lower() in {".yml", ".yaml", ".json"} and ("openapi" in lower or "swagger" in lower):
            return path
    return None


async def run_openapi_contract_fuzz(
    schema_source: str,
    *,
    base_url: str | None = None,
    max_examples: int = 10,
    timeout_sec: float = 45.0,
) -> dict[str, Any]:
    """
    Execute property-based OpenAPI contract & boundary fuzzing against a live target URL
    or validate an OpenAPI schema file.
    """
    cmd = [
        _venv_bin("schemathesis"),
        "run",
        schema_source,
        "--max-examples",
        str(max_examples),
        "--checks",
        "not_a_server_error,status_code_conformance,content_type_conformance",
    ]
    if base_url:
        cmd.extend(["--url", validate_outbound_url(base_url)])

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=timeout_sec)
        stdout_txt = stdout_b.decode("utf-8", errors="ignore")
        stderr_txt = stderr_b.decode("utf-8", errors="ignore")
        return {
            "ok": proc.returncode == 0,
            "exit_code": int(proc.returncode or 0),
            "stdout": stdout_txt[:6000],
            "stderr": stderr_txt[:2000],
        }
    except TimeoutError:
        return {
            "ok": False,
            "exit_code": -1,
            "stdout": "",
            "stderr": f"Contract fuzzer timed out after {timeout_sec}s",
        }
    except Exception as exc:
        return {
            "ok": False,
            "exit_code": -1,
            "stdout": "",
            "stderr": str(exc),
        }


def validate_openapi_document(spec_path: Path) -> dict[str, Any]:
    """Perform fast structural inspection of a local OpenAPI JSON/YAML spec."""
    try:
        raw = spec_path.read_text(encoding="utf-8", errors="ignore")
        if spec_path.suffix.lower() == ".json":
            doc = json.loads(raw)
        else:
            import yaml

            doc = yaml.safe_load(raw) or {}
        paths = doc.get("paths") if isinstance(doc, dict) else {}
        endpoint_count = len(paths) if isinstance(paths, dict) else 0
        return {
            "valid": isinstance(doc, dict) and ("openapi" in doc or "swagger" in doc),
            "version": str(doc.get("openapi") or doc.get("swagger") or ""),
            "endpoints": endpoint_count,
            "path": str(spec_path),
        }
    except Exception as exc:
        return {"valid": False, "error": str(exc), "endpoints": 0, "path": str(spec_path)}
