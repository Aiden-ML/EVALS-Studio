"""Isolated sandbox runtime and declarative HTTP/SQL integration runner for EVALS-Studio."""

import asyncio
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
from git import Repo as GitRepo

from ..core.guardrails import validate_outbound_url


@dataclass
class CommandExecResult:
    ok: bool
    exit_code: int
    stdout: str
    stderr: str
    duration_ms: int
    mode: str  # "docker" | "local-isolated" | "degraded"


def is_docker_available() -> bool:
    """Check whether the local Docker daemon is reachable."""
    if not shutil.which("docker"):
        return False
    try:
        proc = subprocess.run(
            ["docker", "info", "--format", "{{.ServerVersion}}"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        return proc.returncode == 0
    except Exception:
        return False


@asynccontextmanager
async def checkout_readonly_worktree(repo_path: str | None, commit_sha: str | None):
    """
    Checkout a specific commit into an isolated temporary directory without modifying the user's
    active branch, and guarantee cleanup on exit.
    """
    tmp_dir = Path(tempfile.mkdtemp(prefix="evals_wt_"))
    worktree_created = False
    git_repo: GitRepo | None = None

    try:
        if repo_path and Path(repo_path).exists():
            target_ref = (commit_sha or "HEAD").strip() or "HEAD"
            if target_ref.startswith("-"):
                worktree_created = False
            else:
                try:
                    git_repo = GitRepo(repo_path, search_parent_directories=False)
                    # Verify commit exists before adding detached worktree
                    git_repo.commit(target_ref)
                    git_repo.git.worktree("add", "--detach", str(tmp_dir), target_ref)
                    worktree_created = True
                except Exception:
                    # Do NOT fall back to the live working tree; caller must decide whether to fail closed.
                    worktree_created = False
        yield tmp_dir, worktree_created
    finally:
        if worktree_created and git_repo is not None:
            with suppress(Exception):
                git_repo.git.worktree("remove", "--force", str(tmp_dir))
        shutil.rmtree(tmp_dir, ignore_errors=True)


@asynccontextmanager
async def commit_scoped_scan_root(repo_path: str | None, commit_sha: str | None):
    """
    Resolve the filesystem root to scan for a Local Git repository:
    - If `commit_sha` is explicitly specified, check out an isolated readonly worktree at that exact commit
      and fail closed (yields `(None, False, error)`) if checkout fails.
    - If `commit_sha` is empty, scan the working directory directly.
    """
    if not repo_path or not Path(repo_path).exists():
        yield None, False, "本地仓库目录不存在"
        return

    ref = (commit_sha or "").strip()
    if not ref or not (Path(repo_path) / ".git").exists():
        yield Path(repo_path), True, None
        return

    async with checkout_readonly_worktree(repo_path, ref) as (wt_dir, ok):
        if not ok:
            yield None, False, f"无法检出指定提交 `{ref}` 的只读工作树，已拒绝回退扫描当前工作目录。"
            return
        yield wt_dir, True, None


async def _terminate_process_tree(proc: asyncio.subprocess.Process) -> None:
    """Forcefully terminate a subprocess AND all of its descendant child processes."""
    if proc.returncode is not None:
        return
    pid = proc.pid
    if pid:
        if sys.platform == "win32":
            with suppress(Exception):
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(pid)],
                    capture_output=True,
                    timeout=5,
                    check=False,
                )
        else:
            with suppress(Exception):
                os.killpg(pid, signal.SIGKILL)
    with suppress(Exception):
        if proc.returncode is None:
            proc.kill()
    with suppress(Exception):
        await asyncio.wait_for(proc.wait(), timeout=2.0)


def _normalize_docker_command(command: list[str]) -> list[str]:
    """Translate host-specific executable paths into container-native binaries for Linux Docker sandboxes."""
    if not command:
        return []
    cmd = list(command)
    exe_name = cmd[0].replace("\\", "/").rsplit("/", 1)[-1].lower()
    if exe_name in ("python", "python3", "python.exe", "python3.exe", "pythonw.exe") or exe_name.startswith("python3."):
        cmd[0] = "python"
    elif exe_name in ("npm", "npm.cmd", "npm.exe"):
        cmd[0] = "npm"
    elif exe_name in ("go", "go.exe"):
        cmd[0] = "go"
    elif exe_name in ("pytest", "pytest.exe"):
        cmd[0] = "pytest"

    # Disable pytest cacheprovider under read-only `/workspace:ro` mount
    is_pytest = cmd[0] == "pytest" or (len(cmd) >= 3 and cmd[0] == "python" and cmd[1] == "-m" and cmd[2] == "pytest")
    if is_pytest and "no:cacheprovider" not in cmd:
        cmd.extend(["-p", "no:cacheprovider"])
    return cmd


async def run_in_sandbox(
    command: list[str],
    workdir: Path,
    *,
    image: str = "python:3.12-slim",
    timeout_sec: float = 60.0,
    memory_limit: str = "1024m",
    cpu_limit: str = "1.0",
    network_disabled: bool = True,
    prefer_docker: bool = True,
) -> CommandExecResult:
    """
    Execute a command inside an ephemeral Docker sandbox with strict memory/CPU/timeout guards
    and guaranteed container cleanup. Gracefully degrades to local isolated subprocess if Docker
    daemon is unavailable.
    """
    t0 = time.perf_counter()
    use_docker = prefer_docker and is_docker_available()

    if use_docker:
        container_name = f"evals-sbx-{int(time.time() * 1000)}-{uuid.uuid4().hex[:6]}"
        container_command = _normalize_docker_command(command)
        docker_cmd = [
            "docker",
            "run",
            "--rm",
            "--name",
            container_name,
            "--memory",
            memory_limit,
            "--cpus",
            cpu_limit,
            "-e",
            "PYTHONDONTWRITEBYTECODE=1",
            "-e",
            "HOME=/tmp",
            "-v",
            f"{workdir.resolve()}:/workspace:ro",
            "-w",
            "/workspace",
        ]
        if network_disabled:
            docker_cmd.extend(["--network", "none"])
        docker_cmd.append(image)
        docker_cmd.extend(container_command)

        proc = await asyncio.create_subprocess_exec(
            *docker_cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=timeout_sec)
            elapsed = int((time.perf_counter() - t0) * 1000)
            return CommandExecResult(
                ok=proc.returncode == 0,
                exit_code=int(proc.returncode or 0),
                stdout=stdout_b.decode("utf-8", errors="ignore")[:20000],
                stderr=stderr_b.decode("utf-8", errors="ignore")[:10000],
                duration_ms=elapsed,
                mode="docker",
            )
        except asyncio.CancelledError:
            with suppress(Exception):
                subprocess.run(["docker", "rm", "-f", container_name], capture_output=True, timeout=5, check=False)
            await _terminate_process_tree(proc)
            raise
        except TimeoutError:
            with suppress(Exception):
                subprocess.run(["docker", "rm", "-f", container_name], capture_output=True, timeout=5, check=False)
            await _terminate_process_tree(proc)
            elapsed = int((time.perf_counter() - t0) * 1000)
            return CommandExecResult(
                ok=False,
                exit_code=-1,
                stdout="",
                stderr=f"Docker sandbox timed out after {timeout_sec}s and was forcefully terminated.",
                duration_ms=elapsed,
                mode="docker",
            )

    # Graceful local isolated fallback when Docker daemon is not running
    proc: asyncio.subprocess.Process | None = None
    spawn_kwargs: dict[str, Any] = {
        "cwd": str(workdir),
        "stdout": asyncio.subprocess.PIPE,
        "stderr": asyncio.subprocess.PIPE,
    }
    if sys.platform == "win32":
        spawn_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        spawn_kwargs["start_new_session"] = True
    try:
        proc = await asyncio.create_subprocess_exec(*command, **spawn_kwargs)
        stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=timeout_sec)
        elapsed = int((time.perf_counter() - t0) * 1000)
        return CommandExecResult(
            ok=proc.returncode == 0,
            exit_code=int(proc.returncode or 0),
            stdout=stdout_b.decode("utf-8", errors="ignore")[:20000],
            stderr=stderr_b.decode("utf-8", errors="ignore")[:10000],
            duration_ms=elapsed,
            mode="local-isolated",
        )
    except asyncio.CancelledError:
        if proc is not None:
            await _terminate_process_tree(proc)
        raise
    except TimeoutError:
        if proc is not None:
            await _terminate_process_tree(proc)
        elapsed = int((time.perf_counter() - t0) * 1000)
        return CommandExecResult(
            ok=False,
            exit_code=-1,
            stdout="",
            stderr=f"Local sandbox command timed out after {timeout_sec}s and was terminated.",
            duration_ms=elapsed,
            mode="local-isolated",
        )
    except Exception as exc:
        elapsed = int((time.perf_counter() - t0) * 1000)
        return CommandExecResult(
            ok=False,
            exit_code=-1,
            stdout="",
            stderr=str(exc),
            duration_ms=elapsed,
            mode="degraded",
        )


def _split_sql_statements(sql_text: str) -> list[str]:
    """Split single-line or multi-line SQL blocks into individual statements, respecting quoted strings."""
    stmts: list[str] = []
    buf: list[str] = []
    in_single = False
    in_double = False
    i = 0
    n = len(sql_text)
    while i < n:
        ch = sql_text[i]
        if ch == "'" and not in_double:
            in_single = not in_single
            buf.append(ch)
        elif ch == '"' and not in_single:
            in_double = not in_double
            buf.append(ch)
        elif ch == ";" and not in_single and not in_double:
            stmt = "".join(buf).strip()
            if stmt:
                stmts.append(stmt + ";")
            buf = []
        else:
            buf.append(ch)
        i += 1
    remainder = "".join(buf).strip()
    if remainder:
        stmts.append(remainder)
    return stmts


def _parse_literal(raw: str) -> Any:
    text = raw.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        return text[1:-1]
    low = text.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if low in ("none", "null"):
        return None
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        return text


def _eval_assertion_expr(expr: str, scope: dict[str, Any]) -> tuple[bool, str]:
    """Deterministically evaluate declarative YAML assertion expressions (fail-closed on unknown syntax)."""
    import re

    cleaned = str(expr or "").strip()
    m = re.match(
        r"^([A-Za-z_][A-Za-z0-9_]*)\s*(==|!=|>=|<=|>|<|not\s+contains|contains)\s*(.+)$",
        cleaned,
    )
    if not m:
        return False, f"Unsupported assertion syntax: {cleaned}"

    var_name, op, rhs_raw = m.group(1), re.sub(r"\s+", " ", m.group(2).strip()), m.group(3)
    if var_name not in scope:
        return False, f"Unknown assertion field `{var_name}` in `{cleaned}`"

    lhs = scope[var_name]
    rhs = _parse_literal(rhs_raw)
    try:
        if op == "==":
            ok = lhs == rhs
        elif op == "!=":
            ok = lhs != rhs
        elif op == ">=":
            ok = lhs is not None and lhs >= rhs
        elif op == "<=":
            ok = lhs is not None and lhs <= rhs
        elif op == ">":
            ok = lhs is not None and lhs > rhs
        elif op == "<":
            ok = lhs is not None and lhs < rhs
        elif op == "contains":
            ok = str(rhs) in str(lhs)
        elif op == "not contains":
            ok = str(rhs) not in str(lhs)
        else:
            return False, f"Unsupported operator `{op}` in `{cleaned}`"
    except Exception as exc:
        return False, f"Assertion `{cleaned}` evaluation error: {exc}"

    if ok:
        return True, f"Assertion OK: {cleaned} (actual={lhs!r})"
    return False, f"Assertion failed: {cleaned} (actual={lhs!r})"


async def execute_declarative_suite(
    suite: dict[str, Any],
    *,
    base_url: str | None = None,
    timeout_sec: float = 15.0,
) -> dict[str, Any]:
    """
    Lightweight declarative HTTP + SQL assertion suite runner (native EVALS-Studio Runner).
    Supports both live HTTP endpoint assertions and ephemeral SQLite transactional assertions,
    so integration & SQL boundary suites execute deterministically without external service lock-in.
    """
    testcases = suite.get("testcases") or []
    passed = 0
    failed = 0
    case_reports: list[dict[str, Any]] = []

    # Ephemeral in-memory SQLite DB for self-contained SQL assertion verification
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    try:
        for tc in testcases:
            tc_name = str(tc.get("name") or "unnamed-case")
            steps = tc.get("steps") or []
            tc_ok = True
            step_logs: list[str] = []

            if not steps:
                tc_ok = False
                step_logs.append("Testcase failed: contains zero executable steps")

            for step in steps:
                step_type = str(step.get("type") or "sql").lower()
                if step_type == "sql":
                    sql_stmt = str(step.get("query") or "").strip()
                    if not sql_stmt:
                        tc_ok = False
                        step_logs.append("SQL step failed: empty query")
                        continue
                    expect_error = bool(step.get("expect_error", False))
                    try:
                        cur = conn.cursor()
                        rows: list[dict[str, Any]] = []
                        first_value: Any = None
                        for stmt in _split_sql_statements(sql_stmt):
                            cur.execute(stmt)
                            if cur.description:
                                fetched = cur.fetchall()
                                rows = [dict(r) for r in fetched]
                                first_value = fetched[0][0] if fetched else None
                        conn.commit()
                        if expect_error:
                            tc_ok = False
                            step_logs.append("SQL assertion failed: expected error, but statement succeeded")
                            continue

                        expect_row_count = step.get("expect_row_count")
                        if expect_row_count is not None and len(rows) != int(expect_row_count):
                            tc_ok = False
                            step_logs.append(
                                f"SQL assertion failed: expected {expect_row_count} rows, got {len(rows)}"
                            )
                        else:
                            step_logs.append(f"SQL OK ({len(rows)} rows)")

                        assertions = step.get("assertions")
                        if isinstance(assertions, list):
                            scope = {
                                "row_count": len(rows),
                                "first_value": first_value,
                                "rows": rows,
                            }
                            for expr in assertions:
                                a_ok, a_msg = _eval_assertion_expr(str(expr), scope)
                                step_logs.append(a_msg)
                                if not a_ok:
                                    tc_ok = False
                    except Exception as exc:
                        if expect_error:
                            step_logs.append(f"SQL expected error caught: {exc}")
                        else:
                            tc_ok = False
                            step_logs.append(f"SQL error: {exc}")

                elif step_type == "http":
                    url = str(step.get("url") or "").strip()
                    if base_url and url.startswith("/"):
                        url = base_url.rstrip("/") + url
                    if not url.startswith(("http://", "https://")):
                        tc_ok = False
                        step_logs.append(
                            f"HTTP step failed: target URL `{url or '(empty)'}` is not an executable http(s) endpoint and no base_url was configured"
                        )
                        continue
                    try:
                        url = validate_outbound_url(url)
                    except ValueError as exc:
                        tc_ok = False
                        step_logs.append(f"HTTP blocked by SSRF guardrail: {exc}")
                        continue
                    method = str(step.get("method") or "GET").upper()
                    expect_status = int(step.get("expect_status", 200))
                    try:
                        async with httpx.AsyncClient(timeout=timeout_sec) as client:
                            resp = await client.request(
                                method,
                                url,
                                json=step.get("body"),
                                headers=step.get("headers"),
                            )
                        if resp.status_code != expect_status:
                            tc_ok = False
                            step_logs.append(
                                f"HTTP {method} {url} expected {expect_status}, got {resp.status_code}"
                            )
                        else:
                            step_logs.append(f"HTTP {method} {url} -> {resp.status_code} OK")

                        assertions = step.get("assertions")
                        if isinstance(assertions, list):
                            scope = {
                                "status_code": resp.status_code,
                                "body": resp.text,
                            }
                            for expr in assertions:
                                a_ok, a_msg = _eval_assertion_expr(str(expr), scope)
                                step_logs.append(a_msg)
                                if not a_ok:
                                    tc_ok = False
                    except Exception as exc:
                        tc_ok = False
                        step_logs.append(f"HTTP error: {exc}")
                else:
                    tc_ok = False
                    step_logs.append(f"Unsupported declarative step type: `{step_type}`")

            if tc_ok:
                passed += 1
            else:
                failed += 1
            case_reports.append({"name": tc_name, "passed": tc_ok, "logs": step_logs})
    finally:
        conn.close()

    return {
        "total": len(testcases),
        "passed": passed,
        "failed": failed,
        "cases": case_reports,
    }
