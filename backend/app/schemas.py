from typing import Any, Literal

from pydantic import BaseModel, Field


class AttachmentItem(BaseModel):
    id: str
    name: str
    size: str
    kind: Literal["pdf", "md", "image", "code"]


class StageStepItem(BaseModel):
    id: str
    name: str
    mode: str
    status: Literal["done", "running", "pending"]
    duration: str | None = None


class EvalStageGroup(BaseModel):
    id: str
    stageLabel: str
    title: str
    modeTag: str
    status: Literal["done", "running", "pending"]
    summaryText: str
    expanded: bool = False
    items: list[StageStepItem] = Field(default_factory=list)


class ReportCard(BaseModel):
    title: str
    summary: str
    verdict: Literal[
        "BLOCK 拦截",
        "PASS 通过",
        "WARN 关注",
        "WARN 告警",
        "SKIPPED 未执行",
        "CANCELLED 已中止",
    ]
    taskId: str | None = None


class ChatMessage(BaseModel):
    id: str
    role: Literal["user", "agent"]
    content: str
    attachments: list[AttachmentItem] | None = None
    thinking: str | None = None
    thinkingDuration: str | None = None
    thinkingExpanded: bool | None = None
    isStreaming: bool | None = None
    stages: list[EvalStageGroup] | None = None
    pixelStates: list[Literal["done", "running", "pending", "pink"]] | None = None
    reportCard: ReportCard | None = None


class ConversationOut(BaseModel):
    id: str
    repoId: str
    title: str
    pinned: bool = False
    updatedAt: str
    messages: list[ChatMessage] = Field(default_factory=list)


class CommitRecord(BaseModel):
    sha: str
    message: str
    author: str
    timeAgo: str
    dateGroup: str
    branch: str
    badge: Literal["Verified", "PASS"] | None = None
    avatarBg: str = "#FFCE5C"


class RepoOut(BaseModel):
    id: str
    name: str
    type: Literal["Local Git", "GitHub Remote"]
    address: str
    customReportDir: str | None = None
    pinned: bool = False
    branches: list[str] = Field(default_factory=lambda: ["main"])
    commits: list[CommitRecord] = Field(default_factory=list)


class RepoCreateIn(BaseModel):
    name: str
    type: Literal["Local Git", "GitHub Remote"]
    address: str
    customReportDir: str | None = None


class RepoPatchIn(BaseModel):
    name: str | None = None
    address: str | None = None
    customReportDir: str | None = None
    pinned: bool | None = None


class RepoReorderIn(BaseModel):
    orderedIds: list[str]


class EvalTemplateSchema(BaseModel):
    id: str
    name: str
    tags: list[str] = Field(default_factory=list)
    desc: str = ""
    enabled: bool = True
    hierarchyMode: Literal["2级", "3级", "4级", "自定义"] = "3级"
    inheritChatModel: bool = True
    primaryModel: str = ""
    candidateModels: list[str] = Field(default_factory=list)
    evalMode: Literal["同步评测", "交叉评测"] = "交叉评测"
    layers: list[list[str]] = Field(default_factory=list)
    boundReportTemplateId: str = "rtpl-1"


class ReportTemplateSchema(BaseModel):
    id: str
    name: str
    tags: list[str] = Field(default_factory=list)
    enabled: bool = True
    markdown: str = ""


class ModelConfigOut(BaseModel):
    id: str
    name: str
    provider: str
    providerLabel: str
    enabled: bool = True
    baseUrl: str | None = None
    hasApiKey: bool = False
    apiKeyMasked: str | None = None


class ModelCreateItem(BaseModel):
    name: str
    provider: str
    providerLabel: str
    enabled: bool = True
    baseUrl: str | None = None
    apiKey: str | None = None
    extraConfig: dict[str, Any] = Field(default_factory=dict)


class ModelBatchCreateIn(BaseModel):
    items: list[ModelCreateItem]


class ModelFetchIn(BaseModel):
    provider: str
    apiKey: str = ""
    baseUrl: str | None = None


class ModelFetchOut(BaseModel):
    models: list[str]
    resolvedBaseUrl: str
    source: Literal["remote", "fallback"]
    message: str = ""


class ModelTestOut(BaseModel):
    ok: bool
    latencyMs: int
    model: str
    replyPreview: str = ""
    error: str | None = None


class TaskLogItem(BaseModel):
    ts: str
    level: Literal["INFO", "PASS", "WARN", "ERR"]
    stage: str
    text: str


class TaskRecordOut(BaseModel):
    id: str
    name: str
    repoId: str
    repoName: str
    branch: str
    commitSha: str
    driver: Literal["Agent", "人工"]
    status: Literal["运行中", "已通过", "异常"]
    progressPct: int
    createdAt: int
    timeLabel: str
    modelsLabel: str
    savePath: str
    cardStates: list[Literal["done", "running", "pending"]] = Field(default_factory=list)
    stages: list[EvalStageGroup] = Field(default_factory=list)
    reportMarkdown: str = ""
    logs: list[TaskLogItem] = Field(default_factory=list)
    layers: list[list[str]] = Field(default_factory=list)
    reportPath: str | None = None
    canResume: bool = False
    failFast: bool = True
    gate: str | None = None
    skippedCapabilities: list[str] = Field(default_factory=list)


class ArchivedChatSummary(BaseModel):
    id: str
    title: str
    archivedDate: str


class ArchivedProjectGroupOut(BaseModel):
    repoId: str
    repoName: str
    wholeRepoArchived: bool
    expanded: bool = True
    conversations: list[ArchivedChatSummary] = Field(default_factory=list)


class SkillItemOut(BaseModel):
    id: str
    name: str
    desc: str
    path: str | None = None


class AtomicCapabilityOut(BaseModel):
    id: str
    name: str
    category: str
    iconKind: str
    tag: str
    dotColor: str
    description: str = ""
    supportsCrossEval: bool = True
    usesSandbox: bool = False


class BootstrapOut(BaseModel):
    defaultReportDir: str
    repos: list[RepoOut]
    conversations: list[ConversationOut]
    evalTemplates: list[EvalTemplateSchema]
    reportTemplates: list[ReportTemplateSchema]
    models: list[ModelConfigOut]
    tasks: list[TaskRecordOut]
    archivedGroups: list[ArchivedProjectGroupOut]
    skills: list[SkillItemOut]
    capabilities: list[AtomicCapabilityOut] = Field(default_factory=list)


class CommitDiffOut(BaseModel):
    repoId: str
    sha: str
    message: str
    author: str
    changedFiles: list[str]
    diffText: str
    stats: dict[str, int]
