"""Thin white-labeled AI evaluation metrics adapter (lazy-loaded industrial RAG & Agent scorers)."""

import asyncio
import os
from typing import Any

# Disable external telemetry / cloud sync at runtime
os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "YES")

from ..capabilities.base import ModelEndpoint
from ..services.llm_service import chat_completion, extract_json_block


def _build_judge_llm(endpoint: ModelEndpoint):
    """Lazily construct the custom judge LLM bridge so FastAPI starts in <1s."""
    from deepeval.models import DeepEvalBaseLLM

    class EvalsJudgeLLM(DeepEvalBaseLLM):
        def __init__(self, ep: ModelEndpoint):
            self._endpoint = ep

        def load_model(self):
            return self._endpoint

        def get_model_name(self) -> str:
            return self._endpoint.name

        def generate(self, prompt: str, schema: Any = None) -> Any:
            try:
                loop = asyncio.get_running_loop()
                if loop.is_running():
                    import concurrent.futures

                    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                        return pool.submit(asyncio.run, self.a_generate(prompt, schema=schema)).result()
            except RuntimeError:
                pass
            return asyncio.run(self.a_generate(prompt, schema=schema))

        async def a_generate(self, prompt: str, schema: Any = None) -> Any:
            sys_msg = "You are an objective AI evaluation judge. Follow the requested output format strictly."
            if schema is not None and hasattr(schema, "model_json_schema"):
                sys_msg += f" Output ONLY valid JSON conforming to this schema: {schema.model_json_schema()}"

            res = await chat_completion(
                model_name=self._endpoint.name,
                provider=self._endpoint.provider,
                api_key=self._endpoint.api_key,
                base_url=self._endpoint.base_url,
                messages=[
                    {"role": "system", "content": sys_msg},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.0,
                max_tokens=4096,
            )
            if not res["ok"]:
                raise RuntimeError(res["error"] or "Judge LLM call failed")

            content = res["content"]
            if schema is not None:
                parsed = extract_json_block(content)
                if parsed is not None:
                    return schema.model_validate(parsed)
            return content

    return EvalsJudgeLLM(endpoint)


async def evaluate_rag_samples(
    samples: list[dict[str, Any]],
    judge_endpoint: ModelEndpoint,
    metric_kind: str,
    threshold: float = 0.80,
) -> dict[str, Any]:
    """
    Run industrial RAG metric evaluation on concrete QA samples:
    - metric_kind='retrieval': ContextualRecall + ContextualPrecision
    - metric_kind='faithfulness': Faithfulness + AnswerRelevancy
    """
    from deepeval.metrics import (
        ContextualPrecisionMetric,
        ContextualRecallMetric,
        FaithfulnessMetric,
    )
    from deepeval.test_case import LLMTestCase

    judge = _build_judge_llm(judge_endpoint)
    scores: list[float] = []
    reasons: list[str] = []
    errors: list[str] = []

    evaluated_samples = 0
    failed_samples = 0
    for sample in samples:
        q = str(sample.get("question") or sample.get("input") or "")
        actual = str(sample.get("actual_output") or "")
        expected = str(sample.get("expected_output") or sample.get("expected_answer") or actual)
        contexts = [str(c) for c in (sample.get("retrieval_context") or [])]

        tc = LLMTestCase(
            input=q,
            actual_output=actual,
            expected_output=expected,
            retrieval_context=contexts,
        )

        if metric_kind == "retrieval":
            metrics = [
                ContextualRecallMetric(threshold=threshold, model=judge, include_reason=True, async_mode=True),
                ContextualPrecisionMetric(threshold=threshold, model=judge, include_reason=True, async_mode=True),
            ]
        else:
            # Faithfulness must NOT be diluted by AnswerRelevancy when evaluating hallucinations.
            metrics = [
                FaithfulnessMetric(threshold=threshold, model=judge, include_reason=True, async_mode=True),
            ]

        sample_failed = False
        sample_scored = False
        for metric in metrics:
            try:
                await metric.a_measure(tc)
                if metric.score is not None:
                    scores.append(float(metric.score))
                    sample_scored = True
                if metric.reason:
                    reasons.append(f"[{metric.__class__.__name__}] {metric.reason}")
            except Exception as exc:
                sample_failed = True
                errors.append(f"{metric.__class__.__name__}: {exc}")
        if sample_failed:
            failed_samples += 1
        elif sample_scored:
            evaluated_samples += 1

    if not scores:
        return {
            "ok": False,
            "score": None,
            "sample_count": len(samples),
            "evaluated_count": 0,
            "failed_count": failed_samples,
            "reasons": reasons,
            "errors": errors,
        }

    return {
        "ok": True,
        "score": round(sum(scores) / len(scores), 3),
        "sample_count": len(samples),
        "evaluated_count": evaluated_samples,
        "failed_count": failed_samples,
        "reasons": reasons,
        "errors": errors,
    }


async def evaluate_agent_trajectories(
    trajectories: list[dict[str, Any]],
    judge_endpoint: ModelEndpoint,
    metric_kind: str,
    threshold: float = 0.85,
) -> dict[str, Any]:
    """
    Run industrial Agent metric evaluation on concrete execution trajectories:
    - metric_kind='tool': ToolCorrectnessMetric
    - metric_kind='task': TaskCompletionMetric
    """
    from deepeval.metrics import TaskCompletionMetric, ToolCorrectnessMetric
    from deepeval.test_case import LLMTestCase, ToolCall, ToolCallParams

    judge = _build_judge_llm(judge_endpoint)
    scores: list[float] = []
    reasons: list[str] = []
    errors: list[str] = []

    def _extract_called_tool(t: dict[str, Any]) -> ToolCall:
        raw_args = t.get("args") if "args" in t else t.get("input_parameters")
        return ToolCall(
            name=str(t.get("name") or ""),
            input_parameters=raw_args if isinstance(raw_args, dict) else {},
        )

    def _extract_expected_tool(t: dict[str, Any]) -> ToolCall:
        has_args = ("args" in t and t["args"] is not None) or (
            "input_parameters" in t and t["input_parameters"] is not None
        )
        raw_args = (t.get("args") if "args" in t else t.get("input_parameters")) if has_args else None
        return ToolCall(
            name=str(t.get("name") or ""),
            input_parameters=raw_args if isinstance(raw_args, dict) else None,
        )

    evaluated_count = 0
    failed_count = 0
    for tr in trajectories:
        called = [_extract_called_tool(t) for t in (tr.get("tools_called") or []) if isinstance(t, dict)]
        expected = [_extract_expected_tool(t) for t in (tr.get("expected_tools") or []) if isinstance(t, dict)]
        tc = LLMTestCase(
            input=str(tr.get("input") or tr.get("task") or ""),
            actual_output=str(tr.get("actual_output") or ""),
            tools_called=called,
            expected_tools=expected,
        )

        metric = (
            ToolCorrectnessMetric(
                threshold=threshold,
                model=judge,
                evaluation_params=[ToolCallParams.INPUT_PARAMETERS],
                include_reason=True,
                should_exact_match=True,
            )
            if metric_kind == "tool"
            else TaskCompletionMetric(threshold=threshold, model=judge, include_reason=True, async_mode=True)
        )
        try:
            await metric.a_measure(tc)
            if metric.score is not None:
                raw_score = float(metric.score)
                # Enforce strict unexpected/unauthorized tool penalty even when expected tools were also called
                if metric_kind == "tool":
                    exp_names = {t.name for t in expected if t.name}
                    got_names = {t.name for t in called if t.name}
                    extra_tools = got_names - exp_names
                    if extra_tools and raw_score >= threshold:
                        precision = len(exp_names & got_names) / max(1, len(got_names))
                        recall = len(exp_names & got_names) / max(1, len(exp_names))
                        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
                        raw_score = min(raw_score, round(f1, 3))
                        reasons.append(f"Detected unexpected/unauthorized extra tool call(s): {sorted(extra_tools)}")
                scores.append(raw_score)
                evaluated_count += 1
            if metric.reason:
                reasons.append(str(metric.reason))
        except Exception as exc:
            failed_count += 1
            errors.append(str(exc))

    if not scores:
        return {
            "ok": False,
            "score": None,
            "sample_count": len(trajectories),
            "evaluated_count": 0,
            "failed_count": failed_count,
            "reasons": reasons,
            "errors": errors,
        }

    return {
        "ok": True,
        "score": round(sum(scores) / len(scores), 3),
        "sample_count": len(trajectories),
        "evaluated_count": evaluated_count,
        "failed_count": failed_count,
        "reasons": reasons,
        "errors": errors,
    }
