"""Central plugin registry for all 18 EVALS-Studio full-lifecycle atomic evaluation capabilities."""

from ..core.guardrails import run_with_timeout
from .acceptance_caps import RegressionSuiteCapability, RequirementAcceptanceCapability
from .ai_eval_caps import (
    AgentTaskAndRedTeamCapability,
    AgentToolAccuracyCapability,
    RagFaithfulnessCapability,
    RagRecallCapability,
)
from .base import BaseCapability, CapabilityMeta, CapabilityResult, EvalContext
from .blackbox_caps import (
    BoundaryValueCapability,
    ContractImpactCapability,
    EquivalencePartitionCapability,
)
from .integration_caps import (
    BusinessScenarioCapability,
    ConcurrencyIdempotencyCapability,
    HttpSqlIntegrationCapability,
    PerformanceBaselineCapability,
)
from .review_caps import (
    CodeHygieneCapability,
    DependencyScaCapability,
    DualModelReviewCapability,
    FactCheckCapability,
    SecurityAuditCapability,
)

_REGISTERED_CAPABILITIES: list[BaseCapability] = [
    # 1. 代码审阅与静态安全 (5)
    DualModelReviewCapability(),
    FactCheckCapability(),
    CodeHygieneCapability(),
    SecurityAuditCapability(),
    DependencyScaCapability(),
    # 2. 黑盒与接口契约测试 (3)
    EquivalencePartitionCapability(),
    BoundaryValueCapability(),
    ContractImpactCapability(),
    # 3. 集成与系统并发测试 (4)
    HttpSqlIntegrationCapability(),
    BusinessScenarioCapability(),
    ConcurrencyIdempotencyCapability(),
    PerformanceBaselineCapability(),
    # 4. 回归执行与需求验收 (2)
    RegressionSuiteCapability(),
    RequirementAcceptanceCapability(),
    # 5. AI 能力与安全评测 (4)
    RagRecallCapability(),
    RagFaithfulnessCapability(),
    AgentToolAccuracyCapability(),
    AgentTaskAndRedTeamCapability(),
]

CAPABILITY_MAP: dict[str, BaseCapability] = {cap.meta.id: cap for cap in _REGISTERED_CAPABILITIES}


def list_capabilities_meta() -> list[CapabilityMeta]:
    """Return metadata for all 16 registered atomic capabilities in lifecycle order."""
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
