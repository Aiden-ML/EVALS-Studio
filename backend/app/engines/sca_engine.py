"""White-labeled Software Composition Analysis (SCA) & CVE supply-chain vulnerability engine."""

import json
import re
import tomllib
from pathlib import Path
from typing import Any

import httpx

OSV_BATCH_URL = "https://api.osv.dev/v1/querybatch"
_IGNORE_DIRS = {
    ".git",
    ".vite",
    ".next",
    ".nuxt",
    ".ruff_cache",
    ".mypy_cache",
    "node_modules",
    ".venv",
    "venv",
    "dist",
    "build",
    "__pycache__",
    ".pytest_cache",
    "workspaces",
}


def _clean_version(raw: str) -> str | None:
    """Extract a concrete semver/PEP440 version string if pinned (returns None for wildcards)."""
    text = (raw or "").strip()
    if not text or text in {"*", "latest", "next"}:
        return None
    # Strip common range prefixes like ==, >=, ^, ~, ~=
    cleaned = re.sub(r"^[~^=<>!\s]+", "", text)
    # Stop at range combinators (e.g., ">=1.0,<2.0" -> "1.0")
    cleaned = re.split(r"[\s,;]", cleaned)[0].strip()
    if not cleaned or not re.match(r"^\d+(\.\d+)*([\-+a-zA-Z0-9.]*)?$", cleaned):
        return None
    return cleaned


def _parse_requirements_txt(file_path: Path, rel_path: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    deps: list[dict[str, Any]] = []
    hygiene: list[dict[str, Any]] = []
    for lineno, line in enumerate(file_path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
        stripped = line.split("#", 1)[0].strip()
        if not stripped or stripped.startswith("-"):
            if stripped.startswith("--index-url") and "http://" in stripped:
                hygiene.append(
                    {
                        "severity": "P1",
                        "title": "不安全的明文 HTTP 依赖源",
                        "location": f"{rel_path}:{lineno}",
                        "detail": f"检测到明文 HTTP 镜像源配置：{stripped}",
                    }
                )
            continue
        m = re.match(r"^([A-Za-z0-9_.\-]+)(?:\[[^\]]+\])?\s*(.*)$", stripped)
        if not m:
            continue
        pkg, spec = m.group(1), m.group(2).strip()
        ver = _clean_version(spec)
        deps.append({"ecosystem": "PyPI", "name": pkg, "version": ver, "spec": spec, "source": rel_path})
        if not spec:
            hygiene.append(
                {
                    "severity": "P2",
                    "title": f"Python 依赖未约束版本: {pkg}",
                    "location": f"{rel_path}:{lineno}",
                    "detail": "未指定版本号可能导致构建漂移与供应链投毒风险，建议固定版本范围并配合锁文件。",
                }
            )
    return deps, hygiene


def _parse_pyproject_toml(file_path: Path, rel_path: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    deps: list[dict[str, Any]] = []
    hygiene: list[dict[str, Any]] = []
    try:
        data = tomllib.loads(file_path.read_text(encoding="utf-8", errors="ignore"))
    except Exception:
        return deps, hygiene

    raw_list: list[str] = list(data.get("project", {}).get("dependencies", []) or [])
    for group_deps in (data.get("project", {}).get("optional-dependencies", {}) or {}).values():
        if isinstance(group_deps, list):
            raw_list.extend(group_deps)

    for entry in raw_list:
        if not isinstance(entry, str):
            continue
        m = re.match(r"^([A-Za-z0-9_.\-]+)(?:\[[^\]]+\])?\s*(.*)$", entry.strip())
        if not m:
            continue
        pkg, spec = m.group(1), m.group(2).strip()
        ver = _clean_version(spec)
        deps.append({"ecosystem": "PyPI", "name": pkg, "version": ver, "spec": spec, "source": rel_path})
    return deps, hygiene


def _parse_uv_lock(file_path: Path, rel_path: str) -> list[dict[str, Any]]:
    deps: list[dict[str, Any]] = []
    try:
        data = tomllib.loads(file_path.read_text(encoding="utf-8", errors="ignore"))
    except Exception:
        return deps
    for pkg in data.get("package", []) or []:
        name = pkg.get("name")
        version = pkg.get("version")
        if name and version:
            deps.append({"ecosystem": "PyPI", "name": str(name), "version": str(version), "spec": f"=={version}", "source": rel_path})
    return deps


def _parse_package_json(file_path: Path, rel_path: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    deps: list[dict[str, Any]] = []
    hygiene: list[dict[str, Any]] = []
    try:
        data = json.loads(file_path.read_text(encoding="utf-8", errors="ignore"))
    except Exception:
        return deps, hygiene

    for section in ("dependencies", "devDependencies"):
        mapping = data.get(section) or {}
        if not isinstance(mapping, dict):
            continue
        for pkg, spec in mapping.items():
            spec_str = str(spec).strip()
            ver = _clean_version(spec_str)
            deps.append({"ecosystem": "npm", "name": pkg, "version": ver, "spec": spec_str, "source": rel_path})
            if spec_str in {"*", "latest"}:
                hygiene.append(
                    {
                        "severity": "P1",
                        "title": f"npm 依赖使用通配符版本: {pkg}@{spec_str}",
                        "location": rel_path,
                        "detail": "使用 '*' 或 'latest' 会在安装时自动拉取未经审核的新版本，存在高危供应链风险。",
                    }
                )
    return deps, hygiene


def _parse_package_lock(file_path: Path, rel_path: str) -> list[dict[str, Any]]:
    deps: list[dict[str, Any]] = []
    try:
        data = json.loads(file_path.read_text(encoding="utf-8", errors="ignore"))
    except Exception:
        return deps
    packages = data.get("packages") or {}
    if isinstance(packages, dict):
        for pkg_path, meta in packages.items():
            if not pkg_path or not isinstance(meta, dict):
                continue
            version = meta.get("version")
            if not version:
                continue
            name = pkg_path.split("node_modules/")[-1]
            if name:
                deps.append({"ecosystem": "npm", "name": name, "version": str(version), "spec": str(version), "source": rel_path})
    return deps


def _parse_go_mod(file_path: Path, rel_path: str) -> list[dict[str, Any]]:
    deps: list[dict[str, Any]] = []
    text = file_path.read_text(encoding="utf-8", errors="ignore")
    for match in re.finditer(r"^\s*(?:require\s+)?([a-zA-Z0-9.\-_/]+)\s+(v\d+\.\d+\.\d+[^\s]*)", text, re.MULTILINE):
        mod, ver = match.group(1), match.group(2)
        if mod in {"module", "go", "toolchain", "require"}:
            continue
        deps.append({"ecosystem": "Go", "name": mod, "version": ver, "spec": ver, "source": rel_path})
    return deps


def discover_project_dependencies(repo_root: Path) -> dict[str, Any]:
    """Scan a repository (up to depth 3) for Python, npm, and Go dependency manifests & lockfiles."""
    manifests_found: list[str] = []
    hygiene_issues: list[dict[str, Any]] = []
    dedup: dict[tuple[str, str, str | None], dict[str, Any]] = {}

    if not repo_root.exists():
        return {"manifests": [], "dependencies": [], "hygiene": []}

    has_lock: set[str] = set()
    manifest_dirs: dict[str, set[str]] = {}

    for path in repo_root.rglob("*"):
        if any(part in _IGNORE_DIRS for part in path.parts):
            continue
        try:
            rel = path.relative_to(repo_root)
        except ValueError:
            continue
        if len(rel.parts) > 3 or not path.is_file():
            continue

        rel_str = rel.as_posix()
        fname = path.name
        parent_key = str(rel.parent)

        if fname in {"uv.lock", "package-lock.json", "pnpm-lock.yaml", "yarn.lock", "poetry.lock", "go.sum"}:
            has_lock.add(parent_key)

        parsed_deps: list[dict[str, Any]] = []
        parsed_hygiene: list[dict[str, Any]] = []

        if fname == "requirements.txt":
            manifests_found.append(rel_str)
            parsed_deps, parsed_hygiene = _parse_requirements_txt(path, rel_str)
        elif fname == "pyproject.toml":
            manifests_found.append(rel_str)
            manifest_dirs.setdefault(parent_key, set()).add("python")
            parsed_deps, parsed_hygiene = _parse_pyproject_toml(path, rel_str)
        elif fname == "uv.lock":
            manifests_found.append(rel_str)
            parsed_deps = _parse_uv_lock(path, rel_str)
        elif fname == "package.json":
            manifests_found.append(rel_str)
            manifest_dirs.setdefault(parent_key, set()).add("npm")
            parsed_deps, parsed_hygiene = _parse_package_json(path, rel_str)
        elif fname == "package-lock.json":
            manifests_found.append(rel_str)
            parsed_deps = _parse_package_lock(path, rel_str)
        elif fname == "go.mod":
            manifests_found.append(rel_str)
            parsed_deps = _parse_go_mod(path, rel_str)

        hygiene_issues.extend(parsed_hygiene)
        for dep in parsed_deps:
            key = (dep["ecosystem"], dep["name"].lower(), dep["version"])
            if key not in dedup:
                dedup[key] = dep

    # Check missing lockfiles for manifest directories
    for pdir, langs in manifest_dirs.items():
        if pdir not in has_lock:
            hygiene_issues.append(
                {
                    "severity": "P2",
                    "title": f"目录 {pdir} 缺少依赖锁文件",
                    "location": pdir,
                    "detail": f"检测到 {', '.join(sorted(langs))} 依赖清单但未发现锁文件，建议提交锁文件确保依赖可复现。",
                }
            )

    # Prefer exact pinned lockfile versions over range lower-bounds in package.json / pyproject.toml
    # when a lockfile exists in the same directory (still keeping manifest hygiene findings).
    lock_ecosystems_by_dir: dict[str, set[str]] = {}
    for m_rel in manifests_found:
        m_p = Path(m_rel)
        pdir = str(m_p.parent)
        if m_p.name == "package-lock.json":
            lock_ecosystems_by_dir.setdefault(pdir, set()).add("npm")
        elif m_p.name == "uv.lock":
            lock_ecosystems_by_dir.setdefault(pdir, set()).add("PyPI")

    filtered_deps: list[dict[str, Any]] = []
    for dep in dedup.values():
        src_p = Path(str(dep.get("source") or ""))
        pdir = str(src_p.parent)
        if src_p.name == "package.json" and "npm" in lock_ecosystems_by_dir.get(pdir, set()):
            continue
        if src_p.name == "pyproject.toml" and "PyPI" in lock_ecosystems_by_dir.get(pdir, set()):
            continue
        filtered_deps.append(dep)

    return {
        "manifests": sorted(set(manifests_found)),
        "dependencies": filtered_deps,
        "hygiene": hygiene_issues,
    }


async def query_osv_vulnerabilities(
    dependencies: list[dict[str, Any]],
    *,
    timeout_sec: float = 15.0,
    max_queries: int = 600,
    batch_size: int = 150,
) -> dict[str, Any]:
    """
    Query the official OSV.dev batch API in chunks for known CVEs/GHSAs across PyPI/npm/Go dependencies.
    Degrades cleanly to offline mode when network is unavailable.
    """
    queryable = [d for d in dependencies if d.get("version")][:max_queries]
    if not queryable:
        return {"online": True, "queried": 0, "vulnerabilities": [], "error": None}

    results: list[dict[str, Any]] = []
    try:
        async with httpx.AsyncClient(timeout=timeout_sec) as client:
            for start in range(0, len(queryable), batch_size):
                chunk = queryable[start : start + batch_size]
                payload = {
                    "queries": [
                        {
                            "version": d["version"],
                            "package": {"name": d["name"], "ecosystem": d["ecosystem"]},
                        }
                        for d in chunk
                    ]
                }
                resp = await client.post(OSV_BATCH_URL, json=payload)
                if resp.status_code != 200:
                    return {
                        "online": False,
                        "queried": len(queryable),
                        "vulnerabilities": [],
                        "error": f"OSV API 返回 HTTP {resp.status_code}",
                    }
                body = resp.json()
                chunk_res = body.get("results") or []
                results.extend(chunk_res)
                if len(chunk_res) < len(chunk):
                    results.extend([{} for _ in range(len(chunk) - len(chunk_res))])
    except Exception as exc:
        return {
            "online": False,
            "queried": len(queryable),
            "vulnerabilities": [],
            "error": f"漏洞库离线降级: {exc}",
        }

    vulns_out: list[dict[str, Any]] = []
    for dep, res in zip(queryable, results, strict=False):
        for v in res.get("vulns") or []:
            vid = str(v.get("id", "UNKNOWN"))
            summary = str(v.get("summary") or v.get("details") or "已知开源组件安全漏洞")[:240]
            aliases = v.get("aliases") or []
            cve_label = next((a for a in aliases if str(a).startswith("CVE-")), vid)
            severity = "P1"
            db_sev = str((v.get("database_specific") or {}).get("severity", "")).upper()
            if db_sev in {"CRITICAL", "HIGH"}:
                severity = "P0" if db_sev == "CRITICAL" else "P1"
            elif db_sev in {"LOW", "MODERATE", "MEDIUM"}:
                severity = "P2"
            vulns_out.append(
                {
                    "id": vid,
                    "cve": cve_label,
                    "severity": severity,
                    "ecosystem": dep["ecosystem"],
                    "package": dep["name"],
                    "version": dep["version"],
                    "source": dep["source"],
                    "summary": summary,
                }
            )

    return {
        "online": True,
        "queried": len(queryable),
        "vulnerabilities": vulns_out,
        "error": None,
    }
