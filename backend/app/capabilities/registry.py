"""Central plugin registry for all 9 EVALS-Studio atomic evaluation capabilities."""

from ..core.guardrails import run_with_timeout
from .ai_eval_caps import (
    AgentToolAccuracyCapability,
    RagFaithfulnessCapability,
    RagRecallCapability,
)
from .base import BaseCapability, CapabilityMeta, CapabilityResult, EvalContext
from .integration_caps import (
    BoundaryValueCapability,
    EquivalencePartitionCapability,
    HttpSqlIntegrationCapability,
)
from .review_caps import (
    CodeHygieneCapability,
    DualModelReviewCapability,
    FactCheckCapability,
)


_REGISTERED_CAPABILITIES: list[BaseCapability] = [
    DualModelReviewCapability(),
    FactCheckCapability(),
    CodeHygieneCapability(),
    EquivalencePartitionCapability(),
    BoundaryValueCapability(),
    HttpSqlIntegrationCapability(),
    RagRecallCapability(),
    RagFaithfulnessCapability(),
    AgentToolAccuracyCapability(),
]

CAPABILITY_MAP: dict[str, BaseCapability] = {cap.meta.id: cap for cap in _REGISTERED_CAPABILITIES}


def list_capabilities_meta() -> list[CapabilityMeta]:
    """Return metadata for all registered atomic capabilities in UI display order."""
    return [cap.meta for cap in _REGISTERED_CAPABILITIES]


def get_capability(cap_id: str) -> BaseCapability | None:
    """Lookup an atomic capability plugin by ID."""
    return CAPABILITY_MAP.get(cap_id)


async def execute_capability(
    cap_id: str,
    ctx: EvalContext,
    *,
    timeout_sec: float = 120.0,
) -> CapabilityResult:
    """Execute a registered capability wrapped in kernel timeout and fault isolation guardrails."""
    cap = get_capability(cap_id)
    if cap is None:
        return CapabilityResult(
            capability_id=cap_id,
            capability_name=cap_id,
            status="ERROR",
            summary=f"未注册的原子能力 ID: {cap_id}",
            logs=[f"Capability '{cap_id}' not found in registry"],
        )

    result, err, elapsed_ms = await run_with_timeout(lambda: cap.execute(ctx), timeout_sec=timeout_sec)
    if err is not None or result is None:
        return CapabilityResult(
            capability_id=cap.meta.id,
            capability_name=cap.meta.name,
            status="ERROR",
            duration_ms=elapsed_ms,
            summary=err or "未知执行异常",
            logs=[err or "Unknown execution error"],
        )

    result.duration_ms = elapsed_ms
    return result
