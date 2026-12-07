import re
import time
import uuid
from pathlib import Path

import yaml
from fastapi import UploadFile
from pypdf import PdfReader

from ..config import settings

DEFAULT_SKILLS = [
    {"id": "security-audit", "name": "security-audit", "desc": "安全与并发裸奔检查", "path": None},
    {"id": "release-hygiene", "name": "release-hygiene", "desc": "死代码与发布规范核验", "path": None},
    {"id": "technical-writing", "name": "technical-writing", "desc": "需求与接口文档对齐核验", "path": None},
]


def _sanitize_repo_id(repo_id: str) -> str:
    """Restrict workspace directory names to safe slug characters to prevent path traversal."""
    cleaned = re.sub(r"[^a-zA-Z0-9_-]", "_", (repo_id or "").strip())
    if not cleaned:
        raise ValueError("Invalid workspace identifier")
    return cleaned


def ensure_repo_workspace(repo_id: str) -> dict[str, Path]:
    """Create and return isolated workspace directories for a project."""
    safe_id = _sanitize_repo_id(repo_id)
    root = settings.workspaces_dir.resolve()
    base = (root / safe_id).resolve()
    if root not in base.parents:
        raise ValueError("Workspace path escapes configured root")

    docs_dir = base / "docs"
    reports_dir = base / "reports"
    skills_dir = base / ".skills"
    docs_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)
    skills_dir.mkdir(parents=True, exist_ok=True)
    return {"base": base, "docs": docs_dir, "reports": reports_dir, "skills": skills_dir}


def _detect_kind(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        return "pdf"
    if ext in (".md", ".markdown", ".txt"):
        return "md"
    if ext in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
        return "image"
    return "code"


def _format_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.1f} MB"


def _extract_text(file_path: Path, kind: str) -> str:
    try:
        if kind == "pdf":
            reader = PdfReader(str(file_path))
            parts = []
            for idx, page in enumerate(reader.pages[:40]):
                txt = (page.extract_text() or "").strip()
                if txt:
                    parts.append(f"--- Page {idx + 1} ---\n{txt}")
            return "\n\n".join(parts)[:50000]
        if kind in ("md", "code"):
            return file_path.read_text(encoding="utf-8", errors="ignore")[:50000]
    except Exception:
        return ""
    return ""


async def save_attachment(repo_id: str, upload: UploadFile) -> dict[str, str]:
    """Persist an uploaded context document into the project workspace with streaming size guard."""
    ws = ensure_repo_workspace(repo_id)
    att_id = f"att-{int(time.time() * 1000)}-{uuid.uuid4().hex[:6]}"
    safe_name = re.sub(r"[^\w.\-\u4e00-\u9fff ]", "_", Path(upload.filename or "document.txt").name)
    target = (ws["docs"] / f"{att_id}_{safe_name}").resolve()
    if ws["docs"].resolve() not in target.parents:
        raise ValueError("Attachment filename escapes workspace directory")

    # Stream in 64KB chunks to enforce max_upload_bytes without buffering arbitrary payloads in RAM
    total_bytes = 0
    chunk_size = 64 * 1024
    try:
        with target.open("wb") as out_f:
            while True:
                chunk = await upload.read(chunk_size)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > settings.max_upload_bytes:
                    raise OverflowError(
                        f"文件大小超过上限 ({settings.max_upload_bytes // (1024 * 1024)} MB)"
                    )
                out_f.write(chunk)
    except Exception:
        target.unlink(missing_ok=True)
        raise

    kind = _detect_kind(safe_name)
    extracted = _extract_text(target, kind)
    return {
        "id": att_id,
        "name": safe_name,
        "size": _format_size(total_bytes),
        "kind": kind,
        "file_path": str(target),
        "extracted_text": extracted,
    }


def _parse_skill_md(skill_file: Path) -> dict[str, str | None] | None:
    try:
        text = skill_file.read_text(encoding="utf-8", errors="ignore")
        name = skill_file.parent.name
        desc = "自定义本地 Skill"
        m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, flags=re.DOTALL)
        if m:
            meta = yaml.safe_load(m.group(1)) or {}
            if isinstance(meta, dict):
                name = str(meta.get("name") or name)
                desc = str(meta.get("description") or desc)
        return {
            "id": name,
            "name": name,
            "desc": desc[:120],
            "path": str(skill_file),
        }
    except Exception:
        return None


def scan_skills(extra_dirs: list[Path] | None = None) -> list[dict[str, str | None]]:
    """
    Automatically discover .skills/*/SKILL.md from global skills dir and optional repo dirs.
    """
    discovered: dict[str, dict[str, str | None]] = {}
    search_roots = [settings.skills_dir] + (extra_dirs or [])
    for root in search_roots:
        if not root or not root.exists():
            continue
        for skill_md in root.glob("*/SKILL.md"):
            parsed = _parse_skill_md(skill_md)
            if parsed and parsed["id"]:
                discovered[str(parsed["id"])] = parsed

    if not discovered:
        return list(DEFAULT_SKILLS)
    return list(discovered.values())
