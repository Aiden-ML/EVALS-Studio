import hashlib
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from git import InvalidGitRepositoryError, NoSuchPathError
from git import Repo as GitRepo

from ..config import settings

AVATAR_PALETTE = ["#FFCE5C", "#CCFBF1", "#E0E7FF", "#FCE7F3", "#DCFCE7", "#FDE68A"]


def _avatar_bg_for(author: str) -> str:
    idx = int(hashlib.sha256(author.encode("utf-8")).hexdigest(), 16) % len(AVATAR_PALETTE)
    return AVATAR_PALETTE[idx]


def _human_time_ago(dt: datetime) -> str:
    now = datetime.now(UTC)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    diff = max(0, int((now - dt).total_seconds()))
    if diff < 60:
        return "刚刚"
    if diff < 3600:
        return f"{diff // 60}m ago"
    if diff < 86400:
        return f"{diff // 3600}h ago"
    days = diff // 86400
    if days < 30:
        return f"{days}d ago"
    return dt.strftime("%Y-%m-%d")


def _date_group(dt: datetime) -> str:
    return f"Commits on {dt.strftime('%b %d, %Y')}"


def parse_github_owner_repo(address: str) -> tuple[str, str] | None:
    cleaned = address.strip()
    cleaned = re.sub(r"^https?://", "", cleaned)
    cleaned = re.sub(r"^git@github\.com:", "github.com/", cleaned)
    cleaned = re.sub(r"\.git$", "", cleaned)
    cleaned = cleaned.strip("/")
    if cleaned.startswith("github.com/"):
        cleaned = cleaned[len("github.com/") :]
    parts = cleaned.split("/")
    if len(parts) >= 2 and parts[0] and parts[1]:
        owner, repo_name = parts[0], parts[1]
        if re.fullmatch(r"[A-Za-z0-9_.\-]+", owner) and re.fullmatch(r"[A-Za-z0-9_.\-]+", repo_name):
            return owner, repo_name
    return None


def inspect_local_git(path_str: str, max_commits: int = 30) -> tuple[list[str], list[dict[str, Any]], str | None]:
    """
    Read real branches and commits from a local Git repository.
    Returns: (branches, commits, warning_or_error)
    """
    p = Path(path_str).expanduser()
    if not p.exists():
        return ["main"], [], f"本地路径不存在: {path_str}"

    try:
        repo = GitRepo(str(p), search_parent_directories=False)
    except (InvalidGitRepositoryError, NoSuchPathError):
        return ["main"], [], f"路径不是有效的 Git 仓库: {path_str}"
    except Exception as exc:
        return ["main"], [], f"读取本地仓库失败: {exc}"

    try:
        active_branch = None
        if not repo.head.is_detached:
            try:
                active_branch = repo.active_branch.name
            except Exception:
                active_branch = None

        branches = [h.name for h in repo.heads]
        if active_branch and active_branch in branches:
            branches.remove(active_branch)
            branches.insert(0, active_branch)
        if not branches:
            branches = [active_branch or "main"]

        commits: list[dict[str, Any]] = []
        seen_shas: set[str] = set()

        for br in branches[:8]:
            try:
                for c in repo.iter_commits(br, max_count=max_commits):
                    short_sha = c.hexsha[:7]
                    if short_sha in seen_shas:
                        continue
                    seen_shas.add(short_sha)
                    dt = datetime.fromtimestamp(c.committed_date, tz=UTC)
                    author_name = c.author.name or "unknown"
                    first_line = (c.message or "").strip().splitlines()[0] if c.message else "(no message)"
                    commits.append(
                        {
                            "sha": short_sha,
                            "message": first_line[:140],
                            "author": author_name,
                            "timeAgo": _human_time_ago(dt),
                            "dateGroup": _date_group(dt),
                            "branch": br,
                            "badge": "Verified" if getattr(c, "gpgsig", None) else None,
                            "avatarBg": _avatar_bg_for(author_name),
                            "_ts": c.committed_date,
                        }
                    )
            except Exception:
                continue

        commits.sort(key=lambda x: x.get("_ts", 0), reverse=True)
        for item in commits:
            item.pop("_ts", None)

        return branches, commits[:max_commits], None
    except Exception as exc:
        return ["main"], [], f"解析本地提交记录异常: {exc}"


async def inspect_github_remote(address: str, max_commits: int = 25) -> tuple[list[str], list[dict[str, Any]], str | None]:
    """
    Fetch real branches and commits from GitHub REST API.
    """
    parsed = parse_github_owner_repo(address)
    if not parsed:
        return ["main"], [], f"无法解析 GitHub 仓库地址: {address}"

    owner, repo_name = parsed
    headers: dict[str, str] = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "EVALS-Studio",
    }
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            br_resp = await client.get(
                f"https://api.github.com/repos/{owner}/{repo_name}/branches",
                params={"per_page": 20},
                headers=headers,
            )
            branches: list[str] = []
            if br_resp.status_code == 200:
                branches = [b["name"] for b in br_resp.json() if isinstance(b, dict) and b.get("name")]
            elif br_resp.status_code == 404:
                return ["main"], [], f"GitHub 仓库不存在或为私有仓库无访问权限: {owner}/{repo_name}"
            else:
                return ["main"], [], f"GitHub API 返回 HTTP {br_resp.status_code}"

            if not branches:
                return ["main"], [], "远端仓库当前为空（尚无分支或提交）"

            target_branch = "main" if "main" in branches else branches[0]
            if target_branch in branches:
                branches.remove(target_branch)
                branches.insert(0, target_branch)

            cm_resp = await client.get(
                f"https://api.github.com/repos/{owner}/{repo_name}/commits",
                params={"sha": target_branch, "per_page": max_commits},
                headers=headers,
            )
            commits: list[dict[str, Any]] = []
            if cm_resp.status_code == 200:
                for item in cm_resp.json():
                    sha = str(item.get("sha", ""))[:7]
                    commit_obj = item.get("commit", {}) or {}
                    msg = (commit_obj.get("message") or "").strip().splitlines()[0][:140]
                    author_info = commit_obj.get("author") or {}
                    author_name = (
                        (item.get("author") or {}).get("login")
                        or author_info.get("name")
                        or "unknown"
                    )
                    date_str = author_info.get("date") or ""
                    try:
                        dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
                    except Exception:
                        dt = datetime.now(UTC)
                    verified = bool((commit_obj.get("verification") or {}).get("verified"))
                    commits.append(
                        {
                            "sha": sha,
                            "message": msg or "(no message)",
                            "author": author_name,
                            "timeAgo": _human_time_ago(dt),
                            "dateGroup": _date_group(dt),
                            "branch": target_branch,
                            "badge": "Verified" if verified else None,
                            "avatarBg": _avatar_bg_for(author_name),
                        }
                    )
            return branches, commits, None
    except Exception as exc:
        return ["main"], [], f"拉取 GitHub 远端信息失败: {exc}"


async def inspect_repo(repo_type: str, address: str) -> tuple[list[str], list[dict[str, Any]], str | None]:
    if repo_type == "Local Git":
        return inspect_local_git(address)
    return await inspect_github_remote(address)


async def get_commit_diff(repo_id: str, repo_type: str, address: str, sha: str) -> dict[str, Any]:
    clean_sha = (sha or "").strip()
    if not clean_sha or clean_sha.startswith("-") or not re.fullmatch(r"[A-Za-z0-9_./~^@\-]+", clean_sha):
        raise ValueError(f"非法的 Git 提交引用: {sha}")
    if repo_type == "Local Git":
        p = Path(address).expanduser()
        repo = GitRepo(str(p), search_parent_directories=False)
        commit = repo.commit(clean_sha)
        if commit.parents:
            diff_text = repo.git.diff(commit.parents[0].hexsha, commit.hexsha)
        else:
            diff_text = repo.git.show(commit.hexsha, format="")
        changed_files = list(commit.stats.files.keys())
        return {
            "repoId": repo_id,
            "sha": commit.hexsha[:7],
            "message": (commit.message or "").strip(),
            "author": commit.author.name or "unknown",
            "changedFiles": changed_files,
            "diffText": diff_text[:60000],
            "stats": {
                "files": len(changed_files),
                "insertions": int(commit.stats.total.get("insertions", 0)),
                "deletions": int(commit.stats.total.get("deletions", 0)),
            },
        }

    parsed = parse_github_owner_repo(address)
    if not parsed:
        raise ValueError(f"无法解析 GitHub 地址: {address}")
    owner, repo_name = parsed
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "EVALS-Studio"}
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"

    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.get(
            f"https://api.github.com/repos/{owner}/{repo_name}/commits/{sha}",
            headers=headers,
        )
        resp.raise_for_status()
        data = resp.json()
        files = data.get("files") or []
        changed_files = [f.get("filename", "") for f in files if f.get("filename")]
        patches = []
        for f in files:
            fn = f.get("filename", "")
            patch = f.get("patch", "")
            if patch:
                patches.append(f"--- a/{fn}\n+++ b/{fn}\n{patch}")
        stats = data.get("stats") or {}
        commit_obj = data.get("commit") or {}
        return {
            "repoId": repo_id,
            "sha": str(data.get("sha", sha))[:7],
            "message": (commit_obj.get("message") or "").strip(),
            "author": (data.get("author") or {}).get("login")
            or (commit_obj.get("author") or {}).get("name")
            or "unknown",
            "changedFiles": changed_files,
            "diffText": "\n\n".join(patches)[:60000],
            "stats": {
                "files": len(changed_files),
                "insertions": int(stats.get("additions", 0)),
                "deletions": int(stats.get("deletions", 0)),
            },
        }
