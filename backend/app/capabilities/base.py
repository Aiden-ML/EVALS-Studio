"""Unified plugin contract for EVALS-Studio atomic evaluation capabilities."""

from abc import ABC, abstractmethod
from typing import Any, Literal
from pydantic import BaseModel, Field


class ModelEndpoint(BaseModel):
    name: str
    provider: str = "deepseek"
    base_url: str | None = None
    api_key: str | None = None


class Finding(BaseModel):
    id: str
    capability_id: str
    severity: Literal["P0", "P1", "P2", "INFO"] = "P2"
    file_path: str = ""
    title: str
    description: str
    evidence: str = ""
    suggestion: str = ""
    consensus: Literal["CONSENSUS", "DISPUTED", "VERIFIED", "SINGLE"] = "SINGLE"


class CapabilityMeta(BaseModel):
    id: str
    name: str
    category: Literal["基础检查与审阅", "黑白盒与传统集成", "AI 能力评测"]
    iconKind: Literal["dual", "check", "code", "partition", "boundary", "db", "rag", "bars"]
    tag: str
    dotColor: str
    description: str = ""
    supportsCrossEval: bool = True
    usesSandbox: bool = False


class EvalContext(BaseModel):
    run_id: str
    repo_id: str
    repo_name: str
    repo_type: str = "Local Git"
    repo_address: str = ""
    branch: str = "main"
    commit_sha: str = ""
    commit_message: str = ""
    changed_files: list[str] = Field(default_factory=list)
    diff_text: str = ""
    requirements_text: str = ""
    skills_instructions: list[str] = Field(default_factory=list)
    eval_mode: Literal["同步评测", "交叉评测"] = "交叉评测"
    primary_model: ModelEndpoint
    candidate_models: list[ModelEndpoint] = Field(default_factory=list)
    prior_findings: list[Finding] = Field(default_factory=list)
    extra_params: dict[str, Any] = Field(default_factory=dict)


class CapabilityResult(BaseModel):
    capability_id: str
    capability_name: str
    status: Literal["PASS", "WARN", "BLOCK", "ERROR", "SKIPPED"] = "PASS"
    duration_ms: int = 0
    summary: str = ""
    metrics: dict[str, Any] = Field(default_factory=dict)
    findings: list[Finding] = Field(default_factory=list)
    logs: list[str] = Field(default_factory=list)
    raw_output: str = ""


class BaseCapability(ABC):
    """Abstract base class implemented by all atomic capability plugins."""

    meta: CapabilityMeta

    @abstractmethod
    async def execute(self, ctx: EvalContext) -> CapabilityResult:
        """Run the atomic evaluation capability against the provided EvalContext."""
