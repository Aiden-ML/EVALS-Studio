"""Jinja2-based customizable report template renderer with safe local file persistence."""

import re
from datetime import datetime
from pathlib import Path
from typing import Any

from jinja2 import BaseLoader, select_autoescape
from jinja2.sandbox import ImmutableSandboxedEnvironment

from ..config import settings
from .guardrails import redact_secrets, validate_report_dir

_JINJA_ENV = ImmutableSandboxedEnvironment(
    loader=BaseLoader(),
    autoescape=select_autoescape(enabled_extensions=("html", "xml"), default_for_string=False),
)


def _sanitize_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w.\-\u4e00-\u9fff]+", "_", (name or "report").strip())
    return cleaned.strip("_") or "report"


def render_report_markdown(template_markdown: str, variables: dict[str, Any]) -> str:
    """
    Render a user-defined report template with evaluation results.
    Supports standard variables such as {{ repo_name }}, {{ branch }}, {{ commit_sha }},
    {{ models }}, {{ cross_review_findings }}, {{ sandbox_results }}, and {{ block_status }}.
    """
    safe_vars: dict[str, Any] = {
        "repo_name": variables.get("repo_name", "unknown-repo"),
        "branch": variables.get("branch", "main"),
        "commit_sha": variables.get("commit_sha", "HEAD"),
        "models": variables.get("models", "default"),
        "cross_review_findings": variables.get("cross_review_findings", "暂无审阅异常发现。"),
        "sandbox_results": variables.get("sandbox_results", "暂无沙箱执行输出。"),
        "ai_eval_results": variables.get("ai_eval_results", "暂无 AI 能力评测输出。"),
        "block_status": variables.get("block_status", "PASS 通过"),
        "generated_at": variables.get("generated_at", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
    }
    safe_vars.update(variables)

    try:
        tpl = _JINJA_ENV.from_string(template_markdown)
        rendered = tpl.render(**safe_vars)
    except Exception as exc:
        rendered = (
            f"# 评测报告（模板回退渲染）\n\n"
            f"> 模板渲染异常: {exc}\n\n"
            f"## 审阅发现\n\n{safe_vars['cross_review_findings']}\n\n"
            f"## 沙箱与测试结果\n\n{safe_vars['sandbox_results']}\n\n"
            f"## 综合判定\n\n**{safe_vars['block_status']}**\n"
        )

    return redact_secrets(rendered)


def persist_report_file(
    markdown_content: str,
    save_dir: str | None,
    repo_name: str,
    commit_sha: str,
    run_id: str,
) -> Path:
    """Persist the rendered Markdown report onto local disk and return its absolute path."""
    if save_dir and save_dir.strip():
        safe_dir = validate_report_dir(save_dir)
        target_dir = Path(safe_dir).expanduser()
    else:
        target_dir = settings.default_report_dir
    target_dir.mkdir(parents=True, exist_ok=True)

    date_prefix = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_repo = _sanitize_filename(repo_name)
    safe_sha = _sanitize_filename(commit_sha or "head")[:12]
    safe_run = _sanitize_filename(run_id)[-10:]
    file_path = (target_dir / f"{date_prefix}_{safe_repo}_{safe_sha}_{safe_run}.md").resolve()

    file_path.write_text(redact_secrets(markdown_content), encoding="utf-8")
    return file_path
