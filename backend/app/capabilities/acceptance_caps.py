"""Category 4 capabilities: isolated regression test suite runner and PRD/AC requirement acceptance."""

import json
import shutil
import sys
from pathlib import Path

from ..core.guardrails import safe_truncate
from ..services.llm_service import chat_completion, extract_json_block
from ..services.sandbox_service import checkout_readonly_worktree, run_in_sandbox
from .base import BaseCapability, CapabilityMeta, CapabilityResult, EvalContext, Finding


def _detect_regression_command(workdir: Path) -> tuple[list[str], Path, str] | None:
    """Detect the repository's native test suite runner command."""
    # Python pytest under repo root or backend/ (require actual Python test files or pytest config)
    for candidate_root in (workdir, workdir / "backend"):
        tests_dir = candidate_root / "tests"
        has_py_tests = (
            (candidate_root / "pytest.ini").exists()
            or (candidate_root / "conftest.py").exists()
            or (tests_dir.is_dir() and any(tests_dir.rglob("*.py")))
        )
        if has_py_tests:
            py_exec = sys.executable
            return [py_exec, "-m", "pytest", "-q"], candidate_root, "pytest"

    # Node.js package.json test script
    pkg = workdir / "package.json"
    if pkg.exists():
        try:
            data = json.loads(pkg.read_text(encoding="utf-8", errors="ignore"))
            if isinstance(data.get("scripts"), dict) and data["scripts"].get("test"):
                npm_bin = shutil.which("npm") or "npm"
                return [npm_bin, "test"], workdir, "npm-test"
        except Exception:
            pass

    # Go tests
    if (workdir / "go.mod").exists() and shutil.which("go"):
        return ["go", "test", "./..."], workdir, "go-test"

    return None


def _default_docker_image(framework: str) -> str:
    if framework == "npm-test":
        return "node:20-slim"
    if framework == "go-test":
        return "golang:1.22"
    return "python:3.12-slim"


class RegressionSuiteCapability(BaseCapability):
    meta = CapabilityMeta(
        id="cap-regression",
        name="存量测试沙箱回归",
        category="回归执行与需求验收",
        iconKind="regression",
        tag="回归执行",
        dotColor="#10B981",
        description="检出只读工作树并在隔离沙箱中真实运行仓库已有测试套件，防止改动破坏历史功能。",
        supportsCrossEval=False,
        usesSandbox=True,
    )

    async def execute(self, ctx: EvalContext) -> CapabilityResult:
        logs = ["Starting isolated regression suite execution"]
        if ctx.repo_type != "Local Git" or not ctx.repo_address or not Path(ctx.repo_address).exists():
            return CapabilityResult(
                capability_id=self.meta.id,
                capability_name=self.meta.name,
                status="SKIPPED",
                summary="仅本地 Git 仓库支持直接检出工作树执行存量回归测试。",
                metrics={"executed": False},
                logs=logs + ["Skipped: local repository path unavailable"],
            )

        target_ref = (ctx.commit_sha or "HEAD").strip() or "HEAD"
        async with checkout_readonly_worktree(ctx.repo_address, target_ref) as (wt_dir, ok):
            if not ok:
                return CapabilityResult(
                    capability_id=self.meta.id,
                    capability_name=self.meta.name,
                    status="ERROR",
                    summary=f"无法检出指定提交 `{target_ref}` 的只读工作树，已按 fail-closed 策略拒绝回退到用户工作目录执行回归测试。",
                    metrics={"executed": False, "worktree_isolated": False, "commit_sha": target_ref},
                    findings=[
                        Finding(
                            id="reg-checkout-err",
                            capability_id=self.meta.id,
                            severity="P0",
                            file_path=ctx.repo_address,
                            title=f"指定提交 `{target_ref}` 只读工作树检出失败",
                            description="目标提交 SHA 不存在或无法创建隔离 git worktree，系统拒绝在用户当前工作目录直接运行测试并签发通过。",
                            suggestion="请确认分支与 Commit SHA 有效后重新执行存量回归测试。",
                            consensus="VERIFIED",
                        )
                    ],
                    logs=logs + [f"Checkout failed for ref `{target_ref}`: refused fallback to live working tree"],
                )

            target_root = wt_dir
            detected = _detect_regression_command(target_root)
            if not detected:
                return CapabilityResult(
                    capability_id=self.meta.id,
                    capability_name=self.meta.name,
                    status="SKIPPED",
                    summary="未在仓库中探测到标准存量测试套件（pytest / npm test / go test）。",
                    metrics={"executed": False, "worktree_isolated": ok},
                    logs=logs + ["No native test suite detected"],
                )

            cmd, run_cwd, framework = detected
            prefer_docker = bool(ctx.extra_params.get("prefer_docker", False))
            docker_image = str(ctx.extra_params.get("docker_image") or _default_docker_image(framework))
            network_disabled = bool(ctx.extra_params.get("network_disabled", True))
            logs.append(
                f"Detected native framework `{framework}`; executing in isolated workdir"
                + (f" (prefer_docker=True, image={docker_image})" if prefer_docker else "")
            )
            exec_res = await run_in_sandbox(
                cmd,
                run_cwd,
                image=docker_image,
                timeout_sec=float(ctx.extra_params.get("timeout_sec", 90.0)),
                network_disabled=network_disabled,
                prefer_docker=prefer_docker,
            )
            logs.append(f"Runner mode={exec_res.mode}, exit_code={exec_res.exit_code}, duration={exec_res.duration_ms}ms")

            combined_output = (exec_res.stdout + "\n" + exec_res.stderr).strip()
            env_error_markers = (
                "No module named pytest",
                "executable file not found",
                "Unable to find image",
                "pull access denied",
            )
            is_docker_env_error = (
                exec_res.mode == "docker"
                and not exec_res.ok
                and any(marker in combined_output for marker in env_error_markers)
            )
            if is_docker_env_error:
                return CapabilityResult(
                    capability_id=self.meta.id,
                    capability_name=self.meta.name,
                    status="ERROR",
                    summary=f"Docker 沙箱镜像 `{docker_image}` 缺少 `{framework}` 运行环境，无法完成存量回归测试。",
                    metrics={
                        "executed": False,
                        "framework": framework,
                        "exit_code": exec_res.exit_code,
                        "runner_mode": exec_res.mode,
                        "docker_image": docker_image,
                        "worktree_isolated": ok,
                    },
                    findings=[
                        Finding(
                            id="reg-docker-env-err",
                            capability_id=self.meta.id,
                            severity="P0",
                            file_path=f"(docker:{docker_image})",
                            title=f"Docker 沙箱镜像缺少 `{framework}` 运行器",
                            description=f"容器 `{docker_image}` 无法启动 `{framework}` 测试套件（已按 fail-closed 拦截，未伪报通过）。",
                            evidence=combined_output[:1200],
                            suggestion="请在 extraParams.docker_image 指定预装项目测试依赖的镜像，或关闭 prefer_docker 改用本地隔离环境。",
                            consensus="VERIFIED",
                        )
                    ],
                    logs=logs,
                    raw_output=combined_output[:6000],
                )

            findings: list[Finding] = []
            if not exec_res.ok:
                findings.append(
                    Finding(
                        id="reg-fail-1",
                        capability_id=self.meta.id,
                        severity="P0",
                        file_path=f"({framework})",
                        title=f"存量回归测试套件失败（exit={exec_res.exit_code}）",
                        description="本次变更导致仓库原有自动化测试未通过。",
                        evidence=combined_output[:1200],
                        suggestion="根据失败断言定位回归破坏点并修复。",
                        consensus="VERIFIED",
                    )
                )

            metrics_out = {
                "executed": True,
                "framework": framework,
                "exit_code": exec_res.exit_code,
                "runner_mode": exec_res.mode,
                "worktree_isolated": ok,
            }
            if exec_res.mode == "docker":
                metrics_out["docker_image"] = docker_image

            return CapabilityResult(
                capability_id=self.meta.id,
                capability_name=self.meta.name,
                status="PASS" if exec_res.ok else "BLOCK",
                summary=(
                    f"存量测试套件（{framework}）在{'Docker 沙箱' if exec_res.mode == 'docker' else '隔离环境'}运行"
                    f"{'全部通过' if exec_res.ok else f'失败（退出码 {exec_res.exit_code}）'}（耗时 {exec_res.duration_ms}ms）。"
                ),
                metrics=metrics_out,
                findings=findings,
                logs=logs,
                raw_output=combined_output[:6000],
            )


class RequirementAcceptanceCapability(BaseCapability):
    meta = CapabilityMeta(
        id="cap-acceptance",
        name="需求验收核验 (AC)",
        category="回归执行与需求验收",
        iconKind="checklist",
        tag="验收核验",
        dotColor="#10B981",
        description="逐条对照上传的 PRD/需求文档与代码变更，输出验收点完成度矩阵（已实现/遗漏/偏离）。",
        supportsCrossEval=True,
        usesSandbox=False,
    )

    async def execute(self, ctx: EvalContext) -> CapabilityResult:
        logs = ["Running PRD / Acceptance Criteria (AC) alignment audit"]
        if not ctx.requirements_text.strip() and not ctx.commit_message.strip():
            return CapabilityResult(
                capability_id=self.meta.id,
                capability_name=self.meta.name,
                status="WARN",
                summary="未上传需求文档或 PR 描述，建议挂载 PRD 附件后执行逐条验收核验。",
                metrics={"criteria_total": 0, "criteria_met": 0, "coverage_pct": 0.0},
                logs=logs,
            )

        prompt = (
            "You are a Product Acceptance QA Lead. Extract concrete Acceptance Criteria (AC) from the uploaded requirements / commit description "
            "and verify each criterion against the actual Git Diff.\n"
            'Return JSON only: {"summary": "Chinese summary", "criteria": [{"id": "AC-1", "requirement": "...", "status": "MET|MISSING|PARTIAL", "note": "..."}], '
            '"findings": [{"severity": "P0|P1|P2", "file_path": "...", "title": "...", "description": "...", "suggestion": "..."}]}\n\n'
            f"[Requirements / PRD]\n{safe_truncate(ctx.requirements_text or ctx.commit_message, 5000)}\n\n"
            f"[Git Diff]\n```diff\n{safe_truncate(ctx.diff_text or '(no diff)', 8000)}\n```"
        )
        res = await chat_completion(
            model_name=ctx.primary_model.name,
            provider=ctx.primary_model.provider,
            api_key=ctx.primary_model.api_key,
            base_url=ctx.primary_model.base_url,
            messages=[
                {"role": "system", "content": "Output valid JSON only. Use concise Chinese."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.15,
            max_tokens=4096,
        )
        if not res["ok"]:
            return CapabilityResult(
                capability_id=self.meta.id,
                capability_name=self.meta.name,
                status="ERROR",
                summary=f"需求验收核验失败：{res['error']}",
                logs=logs + [f"Error: {res['error']}"],
            )

        parsed = extract_json_block(res["content"]) or {}
        criteria = parsed.get("criteria") if isinstance(parsed.get("criteria"), list) else []
        total = len(criteria)
        if total == 0:
            return CapabilityResult(
                capability_id=self.meta.id,
                capability_name=self.meta.name,
                status="ERROR",
                summary="需求验收裁判未产出有效验收项（criteria 为空），已拒绝 fail-open 记为 100% 通过。",
                metrics={"criteria_total": 0, "criteria_met": 0, "criteria_missing": 0, "coverage_pct": 0.0},
                logs=logs + ["Judge returned empty or missing criteria array (refused fail-open PASS)"],
            )
        met = sum(1 for c in criteria if isinstance(c, dict) and str(c.get("status", "")).upper() == "MET")
        missing = sum(1 for c in criteria if isinstance(c, dict) and str(c.get("status", "")).upper() == "MISSING")
        coverage = round((met / total) * 100, 1)

        findings: list[Finding] = []
        for idx, c in enumerate(criteria):
            if not isinstance(c, dict):
                continue
            st = str(c.get("status") or "").upper()
            if st in ("MISSING", "PARTIAL"):
                findings.append(
                    Finding(
                        id=f"ac-{idx + 1}",
                        capability_id=self.meta.id,
                        severity="P0" if st == "MISSING" else "P1",
                        file_path="(PRD/AC)",
                        title=f"验收点未完整实现 [{c.get('id', idx + 1)}]：{c.get('requirement', '')}",
                        description=str(c.get("note") or ""),
                        suggestion="补齐对应需求逻辑与边界处理后重新提交验收。",
                        consensus="SINGLE",
                    )
                )

        status = "BLOCK" if missing > 0 else ("WARN" if findings else "PASS")
        return CapabilityResult(
            capability_id=self.meta.id,
            capability_name=self.meta.name,
            status=status,  # type: ignore[arg-type]
            summary=str(parsed.get("summary") or f"核验 {total} 项需求验收点：已满足 {met}，遗漏 {missing}（达标率 {coverage}%）。"),
            metrics={"criteria_total": total, "criteria_met": met, "criteria_missing": missing, "coverage_pct": coverage},
            findings=findings,
            logs=logs,
            raw_output=json.dumps(criteria, ensure_ascii=False),
        )
