"""AI-native evaluation capabilities: RAG retrieval recall, RAG faithfulness, and Agent tool accuracy."""

import asyncio
import json
from typing import Any

from ..core.guardrails import safe_truncate
from ..services.llm_service import chat_completion, extract_json_block
from .base import BaseCapability, CapabilityMeta, CapabilityResult, EvalContext, Finding, ModelEndpoint


async def _judge_score(
    model: ModelEndpoint,
    metric_name: str,
    rubric: str,
    payload: str,
) -> tuple[float | None, str, list[dict[str, Any]], str | None]:
    prompt = (
        f"You are an objective AI Evaluation Judge scoring `{metric_name}` on a 0.0 to 1.0 scale.\n"
        f"Rubric: {rubric}\n"
        'Return JSON only: {"score": 0.0_to_1.0, "summary": "Chinese evaluation summary", '
        '"findings": [{"severity": "P0|P1|P2|INFO", "title": "...", "description": "...", "evidence": "...", "suggestion": "..."}]}\n\n'
        f"{payload}"
    )
    res = await chat_completion(
        model_name=model.name,
        provider=model.provider,
        api_key=model.api_key,
        base_url=model.base_url,
        messages=[
            {"role": "system", "content": "Output strict JSON only. Write explanations in concise Chinese."},
            {"role": "user", "content": prompt},
        ],
        temperature=0.1,
        max_tokens=4096,
    )
    if not res["ok"]:
        return None, "", [], res["error"]
    parsed = extract_json_block(res["content"])
    if not isinstance(parsed, dict) or not isinstance(parsed.get("score"), (int, float)):
        return None, "", [], "评委模型未返回有效结构化 score（拒绝 fail-open 放行）"
    score = max(0.0, min(1.0, float(parsed["score"])))
    items = parsed.get("findings") if isinstance(parsed.get("findings"), list) else []
    return score, str(parsed.get("summary") or ""), items, None


async def _run_cross_judge(
    ctx: EvalContext,
    cap_id: str,
    cap_name: str,
    metric_key: str,
    rubric: str,
    payload: str,
    threshold: float = 0.80,
) -> CapabilityResult:
    judges = [ctx.primary_model]
    if ctx.eval_mode == "交叉评测" and ctx.candidate_models:
        judges.append(ctx.candidate_models[0])

    logs = [f"Running {metric_key} evaluation with judge(s): {', '.join(j.name for j in judges)}"]
    results = await asyncio.gather(*[_judge_score(j, metric_key, rubric, payload) for j in judges])

    scores: list[float] = []
    summaries: list[str] = []
    findings: list[Finding] = []
    for j_idx, (score, summ, items, err) in enumerate(results):
        j_name = judges[j_idx].name
        if err:
            logs.append(f"Judge {j_name} error: {err}")
            continue
        if score is not None:
            scores.append(score)
            logs.append(f"Judge {j_name} score = {score:.3f}")
        if summ:
            summaries.append(f"[{j_name}] {summ}")
        for idx, it in enumerate(items):
            if not isinstance(it, dict):
                continue
            sev = str(it.get("severity") or "P2").upper()
            if sev not in ("P0", "P1", "P2", "INFO"):
                sev = "P2"
            findings.append(
                Finding(
                    id=f"{cap_id}-{j_idx}-{idx + 1}",
                    capability_id=cap_id,
                    severity=sev,  # type: ignore[arg-type]
                    file_path=str(it.get("file_path") or "(ai-eval)"),
                    title=str(it.get("title") or f"{metric_key} 退化告警 #{idx + 1}"),
                    description=str(it.get("description") or ""),
                    evidence=f"[{j_name}] {it.get('evidence', '')}",
                    suggestion=str(it.get("suggestion") or ""),
                    consensus="CONSENSUS" if len(judges) > 1 and len(scores) > 1 and abs(scores[0] - scores[-1]) <= 0.15 else "SINGLE",
                )
            )

    if not scores:
        return CapabilityResult(
            capability_id=cap_id,
            capability_name=cap_name,
            status="ERROR",
            summary=f"{cap_name} 评测模型均调用失败。",
            logs=logs,
        )

    avg_score = round(sum(scores) / len(scores), 3)
    disagreement = round(max(scores) - min(scores), 3) if len(scores) > 1 else 0.0
    status = "PASS" if avg_score >= threshold and not any(f.severity == "P0" for f in findings) else ("BLOCK" if avg_score < threshold - 0.15 else "WARN")

    return CapabilityResult(
        capability_id=cap_id,
        capability_name=cap_name,
        status=status,  # type: ignore[arg-type]
        summary=f"{metric_key} 综合得分 **{avg_score:.3f}**（阈值 >= {threshold:.2f}，模型分歧度 {disagreement:.3f}）。"
        + (" " + " | ".join(summaries) if summaries else ""),
        metrics={
            metric_key: avg_score,
            "threshold": threshold,
            "judge_disagreement": disagreement,
            "judges_count": len(scores),
        },
        findings=findings,
        logs=logs,
        raw_output=json.dumps({"scores": scores, "summaries": summaries}, ensure_ascii=False),
    )


def _ai_payload(ctx: EvalContext, sample_key: str) -> str:
    samples = ctx.extra_params.get(sample_key)
    parts = [
        f"Repo: {ctx.repo_name} | Branch: {ctx.branch} | Commit: {ctx.commit_sha or 'HEAD'}",
        f"Changed files: {', '.join(ctx.changed_files[:20]) or '(none)'}",
    ]
    if samples:
        parts.append(f"\n[Evaluation Samples]\n{safe_truncate(json.dumps(samples, ensure_ascii=False), 6000)}")
    if ctx.requirements_text:
        parts.append(f"\n[Requirements / Golden Reference]\n{safe_truncate(ctx.requirements_text, 3000)}")
    parts.append(f"\n[Diff / Source Context]\n```diff\n{safe_truncate(ctx.diff_text or '(no diff)', 8000)}\n```")
    return "\n".join(parts)


class RagRecallCapability(BaseCapability):
    meta = CapabilityMeta(
        id="cap-rag-ret",
        name="RAG 检索召回",
        category="AI 能力评测",
        iconKind="rag",
        tag="AI · 交叉",
        dotColor="#FF71CE",
        description="评估 RAG 切片与检索策略的上下文召回率 (Contextual Recall) 与相关性，识别漏召回风险。",
        supportsCrossEval=True,
        usesSandbox=False,
    )

    async def execute(self, ctx: EvalContext) -> CapabilityResult:
        return await _run_cross_judge(
            ctx,
            self.meta.id,
            self.meta.name,
            "contextual_recall",
            "Evaluate retrieval chunking, Top-K, embedding/rerank recall & precision against expected knowledge coverage.",
            _ai_payload(ctx, "rag_samples"),
            threshold=0.80,
        )


class RagFaithfulnessCapability(BaseCapability):
    meta = CapabilityMeta(
        id="cap-rag-faith",
        name="RAG 防幻觉 Faithfulness",
        category="AI 能力评测",
        iconKind="rag",
        tag="AI · 交叉",
        dotColor="#FF71CE",
        description="逐句核验生成回答是否忠实于检索上下文，量化防幻觉得分并定位无依据编造句。",
        supportsCrossEval=True,
        usesSandbox=False,
    )

    async def execute(self, ctx: EvalContext) -> CapabilityResult:
        return await _run_cross_judge(
            ctx,
            self.meta.id,
            self.meta.name,
            "faithfulness",
            "Check whether generated answers and prompt templates strictly ground every claim in retrieved context and refuse unanswerable queries.",
            _ai_payload(ctx, "rag_samples"),
            threshold=0.85,
        )


class AgentToolAccuracyCapability(BaseCapability):
    meta = CapabilityMeta(
        id="cap-agent-tool",
        name="Agent 工具准确率",
        category="AI 能力评测",
        iconKind="bars",
        tag="AI · 交叉",
        dotColor="#FF71CE",
        description="评估 Agent 工具选择准确率、参数 Schema 合规性、任务完成度及死循环/越权防护。",
        supportsCrossEval=True,
        usesSandbox=False,
    )

    async def execute(self, ctx: EvalContext) -> CapabilityResult:
        return await _run_cross_judge(
            ctx,
            self.meta.id,
            self.meta.name,
            "tool_accuracy",
            "Evaluate tool selection accuracy, argument schema correctness, max-step loop guards, and dangerous tool authorization boundaries.",
            _ai_payload(ctx, "agent_trajectories"),
            threshold=0.85,
        )
