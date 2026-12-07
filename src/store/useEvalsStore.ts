import { create } from 'zustand';
import { api, SkillItem } from '../api/client';
import { ProviderId } from '../components/icons/BrandAndPixelIcons';

export type WorkspaceMode = 'agent' | 'autonomous';
export type ModalType =
  | null
  | 'templates'
  | 'tasks'
  | 'repos'
  | 'models'
  | 'archive'
  | 'search'
  | 'commits'
  | 'deleteRepoConfirm';

export interface AttachmentItem {
  id: string;
  name: string;
  size: string;
  kind: 'pdf' | 'md' | 'image' | 'code';
}

export interface StageStepItem {
  id: string;
  name: string;
  mode: string;
  status: 'done' | 'running' | 'pending';
  duration?: string;
}

export interface EvalStageGroup {
  id: string;
  stageLabel: string;
  title: string;
  modeTag: string;
  status: 'done' | 'running' | 'pending';
  summaryText: string;
  expanded: boolean;
  items: StageStepItem[];
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'agent';
  content: string;
  attachments?: AttachmentItem[];
  thinking?: string;
  thinkingDuration?: string;
  thinkingExpanded?: boolean;
  isStreaming?: boolean;
  stages?: EvalStageGroup[];
  pixelStates?: ('done' | 'running' | 'pending' | 'pink')[];
  reportCard?: {
    title: string;
    summary: string;
    verdict:
      | 'BLOCK 拦截'
      | 'PASS 通过'
      | 'WARN 关注'
      | 'WARN 告警'
      | 'SKIPPED 未执行'
      | 'CANCELLED 已中止';
    taskId?: string;
  };
}

export interface SteeringQueueItem {
  id: string;
  content: string;
  createdAt: number;
  status: 'queued' | 'consumed' | 'cancelled';
  consumedAt?: number | null;
}

export interface PendingApprovalGate {
  id: string;
  runId: string;
  actionType: string;
  title: string;
  summary: string;
  payload: {
    layers?: string[][];
    taskName?: string;
    evalMode?: string;
    failFast?: boolean;
    reportTemplateId?: string;
  };
  createdAt: number;
  status: 'pending' | 'approved' | 'rejected' | 'timeout' | 'cancelled';
  decisionNote?: string;
  editedLayers?: string[][] | null;
}

export interface ConvAgentRuntime {
  runId: string | null;
  steeringQueue: SteeringQueueItem[];
  pendingApproval: PendingApprovalGate | null;
}

export interface Conversation {
  id: string;
  repoId: string;
  title: string;
  pinned?: boolean;
  updatedAt: string;
  messages: ChatMessage[];
}

export interface CommitRecord {
  sha: string;
  message: string;
  author: string;
  timeAgo: string;
  dateGroup: string;
  branch: string;
  badge?: 'Verified' | 'PASS';
  avatarBg: string;
}

export interface RepoItem {
  id: string;
  name: string;
  type: 'Local Git' | 'GitHub Remote';
  address: string;
  customReportDir?: string;
  pinned?: boolean;
  branches: string[];
  commits: CommitRecord[];
}

export interface AtomicCapability {
  id: string;
  name: string;
  category: string;
  iconKind: string;
  tag: string;
  dotColor: string;
  description?: string;
  supportsCrossEval?: boolean;
  usesSandbox?: boolean;
}

export interface EvalTemplate {
  id: string;
  name: string;
  tags: string[];
  desc: string;
  enabled: boolean;
  hierarchyMode: '2级' | '3级' | '4级' | '自定义';
  inheritChatModel: boolean;
  primaryModel: string;
  candidateModels: string[];
  evalMode: '同步评测' | '交叉评测';
  layers: string[][]; // capability IDs per layer
  boundReportTemplateId: string;
}

export interface ReportTemplate {
  id: string;
  name: string;
  tags: string[];
  enabled: boolean;
  markdown: string;
}

export interface TaskRecord {
  id: string;
  name: string;
  repoId: string;
  repoName: string;
  branch: string;
  commitSha: string;
  driver: 'Agent' | '人工';
  status: '运行中' | '已通过' | '异常';
  progressPct: number;
  createdAt: number;
  timeLabel: string;
  modelsLabel: string;
  savePath: string;
  cardStates: ('done' | 'running' | 'pending')[];
  stages: EvalStageGroup[];
  reportMarkdown: string;
  logs: { ts: string; level: 'INFO' | 'PASS' | 'WARN' | 'ERR'; stage: string; text: string }[];
  layers?: string[][];
  reportPath?: string | null;
  canResume?: boolean;
  failFast?: boolean;
  gate?: string | null;
  skippedCapabilities?: string[];
}

export interface ModelConfig {
  id: string;
  name: string;
  provider: ProviderId;
  providerLabel: string;
  enabled: boolean;
  baseUrl?: string;
  apiKey?: string;
  hasApiKey?: boolean;
  apiKeyMasked?: string | null;
}

export interface ArchivedProjectGroup {
  repoId: string;
  repoName: string;
  wholeRepoArchived: boolean;
  expanded: boolean;
  conversations: { id: string; title: string; archivedDate: string }[];
}

export const ATOMIC_CAPABILITIES: AtomicCapability[] = [
  { id: 'cap-dual', name: '双模型交叉审阅', category: '代码审阅与静态安全', iconKind: 'dual', tag: '交叉审阅', dotColor: '#0F172A' },
  { id: 'cap-fact', name: 'Fact-Check 核验', category: '代码审阅与静态安全', iconKind: 'check', tag: '事实核验', dotColor: '#86CCCA' },
  { id: 'cap-lint', name: '代码规范与死代码', category: '代码审阅与静态安全', iconKind: 'code', tag: '静态分析', dotColor: '#0F172A' },
  { id: 'cap-sec', name: '安全漏洞与鉴权审计', category: '代码审阅与静态安全', iconKind: 'shield', tag: '安全审计', dotColor: '#DC2626' },
  { id: 'cap-sca', name: '依赖包 CVE 供应链扫描', category: '代码审阅与静态安全', iconKind: 'shield', tag: '供应链安全', dotColor: '#DC2626' },
  { id: 'cap-eq', name: '等价类划分', category: '黑盒与接口契约测试', iconKind: 'partition', tag: '黑盒设计', dotColor: '#86CCCA' },
  { id: 'cap-bound', name: '边界值与极值爆破', category: '黑盒与接口契约测试', iconKind: 'boundary', tag: '边界爆破', dotColor: '#86CCCA' },
  { id: 'cap-contract', name: '接口契约与影响面', category: '黑盒与接口契约测试', iconKind: 'contract', tag: '契约回归', dotColor: '#6A7BB4' },
  { id: 'cap-sql', name: 'HTTP + SQL 落库校验', category: '集成与系统并发测试', iconKind: 'db', tag: '集成执行', dotColor: '#86CCCA' },
  { id: 'cap-scenario', name: '多步业务场景链路', category: '集成与系统并发测试', iconKind: 'flow', tag: '场景法', dotColor: '#86CCCA' },
  { id: 'cap-concurrency', name: '并发竞态与幂等探针', category: '集成与系统并发测试', iconKind: 'bolt', tag: '并发幂等', dotColor: '#F59E0B' },
  { id: 'cap-perf', name: '接口延迟与负载基线', category: '集成与系统并发测试', iconKind: 'bolt', tag: '性能压测', dotColor: '#F59E0B' },
  { id: 'cap-regression', name: '存量测试沙箱回归', category: '回归执行与需求验收', iconKind: 'regression', tag: '回归执行', dotColor: '#10B981' },
  { id: 'cap-acceptance', name: '需求验收核验 (AC)', category: '回归执行与需求验收', iconKind: 'checklist', tag: '验收核验', dotColor: '#10B981' },
  { id: 'cap-rag-ret', name: 'RAG 检索召回与精度', category: 'AI 能力与安全评测', iconKind: 'rag', tag: '检索指标', dotColor: '#FF71CE' },
  { id: 'cap-rag-faith', name: 'RAG 防幻觉与拒答', category: 'AI 能力与安全评测', iconKind: 'rag', tag: '防幻觉', dotColor: '#FF71CE' },
  { id: 'cap-agent-tool', name: 'Agent 工具准确率', category: 'AI 能力与安全评测', iconKind: 'bars', tag: '工具调用', dotColor: '#FF71CE' },
  { id: 'cap-agent-task', name: 'Agent 任务完成与攻防', category: 'AI 能力与安全评测', iconKind: 'bot', tag: '轨迹攻防', dotColor: '#FF71CE' },
];

export const SKILLS_LIST = [
  { id: 'security-audit', name: 'security-audit', desc: '安全与并发裸奔检查' },
  { id: 'release-hygiene', name: 'release-hygiene', desc: '死代码与发布规范核验' },
  { id: 'technical-writing', name: 'technical-writing', desc: '需求与接口文档对齐核验' },
];

interface EvalsState {
  backendOnline: boolean;
  hydrated: boolean;
  skills: SkillItem[];
  capabilities: AtomicCapability[];
  hydrateFromBackend: () => Promise<void>;

  mode: WorkspaceMode;
  setMode: (m: WorkspaceMode) => void;
  activeModal: ModalType;
  modalSubTab: 'eval' | 'report';
  openModal: (m: ModalType, subTab?: 'eval' | 'report') => void;
  closeModal: () => void;

  sidebarCollapsed: boolean;
  toggleSidebar: () => void;

  defaultReportDir: string;
  setDefaultReportDir: (dir: string) => void;

  repos: RepoItem[];
  pendingDeleteRepoId: string | null;
  requestDeleteRepo: (repoId: string) => void;
  confirmDeleteRepo: () => void;
  addRepo: (
    name: string,
    type: 'Local Git' | 'GitHub Remote',
    address: string
  ) => Promise<{ warning?: string | null; repo?: RepoItem }>;
  syncRepo: (repoId: string) => Promise<{ warning?: string | null; repo?: RepoItem }>;
  updateRepoAddress: (repoId: string, address: string) => Promise<{ warning?: string | null }>;
  updateRepoReportDir: (repoId: string, dir: string) => void;
  togglePinRepo: (repoId: string) => void;
  reorderRepos: (fromIdx: number, toIdx: number) => void;
  archiveWholeRepo: (repoId: string) => void;

  conversations: Conversation[];
  activeConversationId: string;
  selectedChatModel: string;
  setSelectedChatModel: (m: string) => void;
  selectConversation: (id: string) => void;
  createConversation: (repoId: string) => void;
  togglePinConversation: (id: string) => void;
  renameConversation: (id: string, title: string) => void;
  archiveConversation: (id: string) => void;
  deleteConversation: (id: string) => void;
  toggleMessageThinking: (convId: string, msgId: string) => void;
  toggleMessageStage: (convId: string, msgId: string, stageId: string) => void;
  sendAgentMessage: (text: string, attachments: AttachmentItem[]) => void;

  // Agent HITL Steering Queue & Approval Gate State (per-conversation + active-session projection)
  agentRequireApproval: boolean;
  toggleAgentRequireApproval: () => void;
  agentRunsByConv: Record<string, ConvAgentRuntime>;
  activeAgentRunId: string | null;
  activeAgentConvId: string | null;
  agentSteeringQueue: SteeringQueueItem[];
  pendingAgentApproval: PendingApprovalGate | null;
  enqueueAgentSteering: (message: string) => Promise<boolean>;
  withdrawAgentSteering: (itemId: string) => Promise<void>;
  resolveAgentApproval: (
    decision: 'approve' | 'reject',
    note?: string,
    editedLayers?: string[][]
  ) => Promise<void>;
  cancelActiveAgentRun: () => Promise<void>;

  // Autonomous Orchestration State (persisted seamlessly across dual-track switches!)
  autoHierarchyMode: '2级' | '3级' | '4级' | '自定义';
  setAutoHierarchyMode: (m: '2级' | '3级' | '4级' | '自定义') => void;
  autoLayers: string[][];
  autoActiveTemplateId: string | null;
  autoDirty: boolean;
  autoFailFast: boolean;
  setAutoFailFast: (v: boolean) => void;
  markAutoClean: () => void;
  setAutoLayers: (layers: string[][], markDirty?: boolean) => void;
  addCapToAutoLayer: (layerIdx: number, capId: string) => void;
  addCapsToAutoLayer: (layerIdx: number, capIds: string[]) => void;
  addNewAutoLayerWithCaps: (capIds?: string[], insertAtIdx?: number) => void;
  removeAutoLayer: (layerIdx: number) => void;
  removeCapFromAutoLayer: (layerIdx: number, capIdx: number) => void;
  mergeCapIntoAutoLayer: (fromLayerIdx: number, capId: string, toLayerIdx: number) => void;
  extractCapToNewAutoLayer: (fromLayerIdx: number, capId: string, insertAtIdx: number) => void;
  loadTemplateIntoAuto: (tplId: string) => void;
  resetAutoCanvas: () => void;
  autoRunConfig: {
    evalName: string;
    primaryModel: string;
    candidateModels: string[];
    evalMode: '同步评测' | '交叉评测';
    repoId: string;
    branch: string;
    commitSha: string;
    boundReportId: string;
  };
  updateAutoRunConfig: (patch: Partial<EvalsState['autoRunConfig']>) => void;
  startAutonomousEval: () => Promise<TaskRecord | null>;

  // Templates
  evalTemplates: EvalTemplate[];
  reportTemplates: ReportTemplate[];
  toggleEvalTemplate: (id: string) => void;
  deleteEvalTemplate: (id: string) => void;
  saveEvalTemplate: (tpl: EvalTemplate) => void;
  toggleReportTemplate: (id: string) => void;
  deleteReportTemplate: (id: string) => void;
  saveReportTemplate: (tpl: ReportTemplate) => void;

  // Tasks (real SSE orchestrated runs)
  tasks: TaskRecord[];
  selectedTaskId: string;
  selectTask: (id: string) => void;
  toggleTaskStageExpand: (taskId: string, stageId: string) => void;
  subscribeTaskStream: (taskId: string) => void;
  cancelTask: (taskId: string) => Promise<void>;
  resumeTask: (taskId: string) => Promise<void>;
  deleteTask: (taskId: string) => Promise<void>;

  // Models
  models: ModelConfig[];
  toggleModel: (id: string) => void;
  deleteModel: (id: string) => void;
  addModelsBatch: (
    items: Array<
      Omit<ModelConfig, 'id'> & {
        apiKey?: string;
        extraConfig?: Record<string, unknown>;
      }
    >
  ) => Promise<void>;

  // Archive (strictly independent from active search!)
  archivedGroups: ArchivedProjectGroup[];
  toggleArchiveGroupExpand: (repoId: string) => void;
  restoreArchivedRepo: (repoId: string) => void;
  deleteArchivedRepo: (repoId: string) => void;
  restoreArchivedChat: (repoId: string, chatId: string) => void;
  deleteArchivedChat: (repoId: string, chatId: string) => void;
}

const _activeTaskStreams = new Map<string, EventSource>();
const _activeAgentAborts = new Map<string, AbortController>();

function syncActiveAgentFields(
  activeConvId: string,
  runsByConv: Record<string, ConvAgentRuntime>
) {
  const rt = activeConvId ? runsByConv[activeConvId] : undefined;
  return {
    activeAgentRunId: rt?.runId ?? null,
    activeAgentConvId: rt ? activeConvId : null,
    agentSteeringQueue: rt?.steeringQueue ?? [],
    pendingAgentApproval: rt?.pendingApproval ?? null,
  };
}

function closeTaskStream(taskId: string) {
  const es = _activeTaskStreams.get(taskId);
  if (es) {
    es.close();
    _activeTaskStreams.delete(taskId);
  }
}

export const useEvalsStore = create<EvalsState>((set, get) => ({
  backendOnline: false,
  hydrated: false,
  skills: SKILLS_LIST,
  capabilities: ATOMIC_CAPABILITIES,
  hydrateFromBackend: async () => {
    try {
      const data = await api.getBootstrap();
      set((s) => {
        const enabledModels = data.models.filter((m) => m.enabled);
        const firstModel = enabledModels[0]?.name || data.models[0]?.name || s.selectedChatModel;
        const secondModel = enabledModels[1]?.name || firstModel;
        const firstRepo = data.repos[0];
        const firstConv = data.conversations[0];
        return {
          backendOnline: true,
          hydrated: true,
          defaultReportDir: data.defaultReportDir || s.defaultReportDir,
          repos: data.repos,
          conversations: data.conversations,
          activeConversationId: firstConv?.id || '',
          evalTemplates: data.evalTemplates,
          reportTemplates: data.reportTemplates,
          models: data.models,
          tasks: data.tasks,
          selectedTaskId: data.tasks[0]?.id || '',
          archivedGroups: data.archivedGroups,
          skills: data.skills.length > 0 ? data.skills : s.skills,
          capabilities:
            data.capabilities && data.capabilities.length > 0
              ? data.capabilities
              : s.capabilities,
          selectedChatModel: firstModel,
          autoRunConfig: {
            ...s.autoRunConfig,
            primaryModel: firstModel,
            candidateModels: secondModel !== firstModel ? [secondModel] : [firstModel],
            repoId: firstRepo?.id || s.autoRunConfig.repoId,
            branch: firstRepo?.branches?.[0] || 'main',
            commitSha:
              firstRepo?.commits?.find((c) => c.branch === (firstRepo?.branches?.[0] || 'main'))
                ?.sha || '',
            boundReportId: data.reportTemplates[0]?.id || s.autoRunConfig.boundReportId,
          },
        };
      });
      // Re-subscribe live SSE streams for any persisted running tasks
      data.tasks
        .filter((tk) => tk.status === '运行中')
        .forEach((tk) => get().subscribeTaskStream(tk.id));
    } catch {
      set({ backendOnline: false, hydrated: true });
    }
  },

  mode: 'agent',
  setMode: (mode) => set({ mode }),
  activeModal: null,
  modalSubTab: 'eval',
  openModal: (m, subTab) =>
    set((s) => ({ activeModal: m, modalSubTab: subTab ?? s.modalSubTab })),
  closeModal: () => set({ activeModal: null, pendingDeleteRepoId: null }),

  sidebarCollapsed: false,
  toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),

  defaultReportDir: 'D:\\EvalsWorkspaces\\reports',
  setDefaultReportDir: (dir) => {
    set({ defaultReportDir: dir });
    void api.updateDefaultReportDir(dir).catch(() => {});
  },

  repos: [],
  pendingDeleteRepoId: null,
  requestDeleteRepo: (repoId) =>
    set({ pendingDeleteRepoId: repoId, activeModal: 'deleteRepoConfirm' }),
  confirmDeleteRepo: () => {
    const id = get().pendingDeleteRepoId;
    if (!id) {
      set({ activeModal: null });
      return;
    }
    set((s) => {
      const nextRepos = s.repos.filter((r) => r.id !== id);
      const nextConvs = s.conversations.filter((c) => c.repoId !== id);
      return {
        repos: nextRepos,
        conversations: nextConvs,
        activeConversationId: nextConvs[0]?.id || '',
        pendingDeleteRepoId: null,
        activeModal: null,
      };
    });
    void api.deleteRepo(id).catch(() => {});
  },
  addRepo: async (name, type, address) => {
    try {
      const res = await api.createRepo({ name, type, address });
      set((s) => ({
        repos: [...s.repos, res.repo],
        conversations: res.conversation
          ? [...s.conversations, res.conversation]
          : s.conversations,
      }));
      return { warning: res.warning, repo: res.repo };
    } catch {
      const newId = 'repo-' + Date.now();
      const newConvId = 'conv-' + Date.now();
      const fallbackRepo: RepoItem = {
        id: newId,
        name,
        type,
        address,
        branches: ['main'],
        commits: [],
      };
      set((s) => ({
        repos: [...s.repos, fallbackRepo],
        conversations: [
          ...s.conversations,
          {
            id: newConvId,
            repoId: newId,
            title: `${name} 初始评测对话`,
            updatedAt: '刚刚',
            messages: [],
          },
        ],
      }));
      return { warning: '后端离线，已暂存至本地内存', repo: fallbackRepo };
    }
  },
  syncRepo: async (repoId) => {
    const res = await api.syncRepo(repoId);
    set((s) => ({
      repos: s.repos.map((r) => (r.id === repoId ? res.repo : r)),
    }));
    return { warning: res.warning, repo: res.repo };
  },
  updateRepoAddress: async (repoId, address) => {
    set((s) => ({
      repos: s.repos.map((r) => (r.id === repoId ? { ...r, address } : r)),
    }));
    try {
      const res = await api.updateRepo(repoId, { address });
      set((s) => ({
        repos: s.repos.map((r) => (r.id === repoId ? res.repo : r)),
      }));
      return { warning: res.warning };
    } catch {
      return { warning: null };
    }
  },
  updateRepoReportDir: (repoId, customReportDir) => {
    set((s) => ({
      repos: s.repos.map((r) => (r.id === repoId ? { ...r, customReportDir } : r)),
    }));
    void api.updateRepo(repoId, { customReportDir }).catch(() => {});
  },
  togglePinRepo: (repoId) => {
    const target = get().repos.find((r) => r.id === repoId);
    const nextPinned = !target?.pinned;
    set((s) => {
      const updated = s.repos.map((r) => (r.id === repoId ? { ...r, pinned: nextPinned } : r));
      updated.sort((a, b) => Number(Boolean(b.pinned)) - Number(Boolean(a.pinned)));
      return { repos: updated };
    });
    void api.updateRepo(repoId, { pinned: nextPinned }).catch(() => {});
  },
  reorderRepos: (fromIdx, toIdx) => {
    set((s) => {
      if (fromIdx === toIdx) return s;
      const fromRepo = s.repos[fromIdx];
      const toRepo = s.repos[toIdx];
      if (!fromRepo || !toRepo || fromRepo.pinned || toRepo.pinned) return s;
      const next = [...s.repos];
      const [moved] = next.splice(fromIdx, 1);
      next.splice(toIdx, 0, moved);
      void api.reorderRepos(next.map((r) => r.id)).catch(() => {});
      return { repos: next };
    });
  },
  archiveWholeRepo: (repoId) => {
    set((s) => {
      const repo = s.repos.find((r) => r.id === repoId);
      if (!repo) return s;
      const repoConvs = s.conversations.filter((c) => c.repoId === repoId);
      const nextRepos = s.repos.filter((r) => r.id !== repoId);
      const nextConvs = s.conversations.filter((c) => c.repoId !== repoId);
      return {
        repos: nextRepos,
        conversations: nextConvs,
        activeConversationId: nextConvs[0]?.id || '',
        archivedGroups: [
          {
            repoId: repo.id,
            repoName: repo.name,
            wholeRepoArchived: true,
            expanded: true,
            conversations: repoConvs.map((c) => ({
              id: c.id,
              title: c.title,
              archivedDate: new Date().toISOString().slice(5, 10),
            })),
          },
          ...s.archivedGroups,
        ],
      };
    });
    void api.archiveRepo(repoId).catch(() => {});
  },

  conversations: [],
  activeConversationId: '',
  selectedChatModel: '',
  setSelectedChatModel: (m) => set({ selectedChatModel: m }),
  selectConversation: (id) =>
    set((s) => ({
      activeConversationId: id,
      ...syncActiveAgentFields(id, s.agentRunsByConv),
    })),
  createConversation: (repoId) => {
    const tempId = 'conv-' + Date.now();
    set((s) => ({
      conversations: [
        {
          id: tempId,
          repoId,
          title: '新建评测对话',
          updatedAt: '刚刚',
          messages: [],
        },
        ...s.conversations,
      ],
      activeConversationId: tempId,
      ...syncActiveAgentFields(tempId, s.agentRunsByConv),
      mode: 'agent',
    }));
    void api
      .createConversation(repoId)
      .then((created) => {
        set((s) => {
          const nextActiveId = s.activeConversationId === tempId ? created.id : s.activeConversationId;
          const nextRuns = { ...s.agentRunsByConv };
          if (nextRuns[tempId]) {
            nextRuns[created.id] = nextRuns[tempId];
            delete nextRuns[tempId];
          }
          return {
            conversations: s.conversations.map((c) => (c.id === tempId ? created : c)),
            activeConversationId: nextActiveId,
            agentRunsByConv: nextRuns,
            ...syncActiveAgentFields(nextActiveId, nextRuns),
          };
        });
      })
      .catch(() => {});
  },
  togglePinConversation: (id) => {
    const target = get().conversations.find((c) => c.id === id);
    const nextPinned = !target?.pinned;
    set((s) => ({
      conversations: s.conversations.map((c) =>
        c.id === id ? { ...c, pinned: nextPinned } : c
      ),
    }));
    void api.updateConversation(id, { pinned: nextPinned }).catch(() => {});
  },
  renameConversation: (id, title) => {
    set((s) => ({
      conversations: s.conversations.map((c) => (c.id === id ? { ...c, title } : c)),
    }));
    void api.updateConversation(id, { title }).catch(() => {});
  },
  archiveConversation: (id) => {
    set((s) => {
      const target = s.conversations.find((c) => c.id === id);
      if (!target) return s;
      const repo = s.repos.find((r) => r.id === target.repoId);
      const nextConvs = s.conversations.filter((c) => c.id !== id);
      const existingGroup = s.archivedGroups.find((g) => g.repoId === target.repoId);
      const today = new Date().toISOString().slice(5, 10);
      const nextArchived = existingGroup
        ? s.archivedGroups.map((g) =>
            g.repoId === target.repoId
              ? {
                  ...g,
                  conversations: [
                    { id: target.id, title: target.title, archivedDate: today },
                    ...g.conversations,
                  ],
                }
              : g
          )
        : [
            {
              repoId: target.repoId,
              repoName: repo?.name || 'project',
              wholeRepoArchived: false,
              expanded: true,
              conversations: [{ id: target.id, title: target.title, archivedDate: today }],
            },
            ...s.archivedGroups,
          ];
      return {
        conversations: nextConvs,
        activeConversationId:
          s.activeConversationId === id ? nextConvs[0]?.id || '' : s.activeConversationId,
        archivedGroups: nextArchived,
      };
    });
    void api.archiveConversation(id).catch(() => {});
  },
  deleteConversation: (id) => {
    set((s) => {
      const next = s.conversations.filter((c) => c.id !== id);
      return {
        conversations: next,
        activeConversationId:
          s.activeConversationId === id ? next[0]?.id || '' : s.activeConversationId,
      };
    });
    void api.deleteConversation(id).catch(() => {});
  },

  toggleMessageThinking: (convId, msgId) =>
    set((s) => ({
      conversations: s.conversations.map((c) =>
        c.id !== convId
          ? c
          : {
              ...c,
              messages: c.messages.map((m) =>
                m.id === msgId ? { ...m, thinkingExpanded: !m.thinkingExpanded } : m
              ),
            }
      ),
    })),

  toggleMessageStage: (convId, msgId, stageId) =>
    set((s) => ({
      conversations: s.conversations.map((c) =>
        c.id !== convId
          ? c
          : {
              ...c,
              messages: c.messages.map((m) =>
                m.id !== msgId
                  ? m
                  : {
                      ...m,
                      stages: m.stages?.map((st) =>
                        st.id === stageId ? { ...st, expanded: !st.expanded } : st
                      ),
                    }
              ),
            }
      ),
    })),

  agentRequireApproval: false,
  toggleAgentRequireApproval: () =>
    set((s) => ({ agentRequireApproval: !s.agentRequireApproval })),
  agentRunsByConv: {},
  activeAgentRunId: null,
  activeAgentConvId: null,
  agentSteeringQueue: [],
  pendingAgentApproval: null,

  enqueueAgentSteering: async (message) => {
    const st = get();
    const convId = st.activeConversationId;
    const rt = convId ? st.agentRunsByConv[convId] : undefined;
    const runId = rt?.runId ?? st.activeAgentRunId;
    const trimmed = message.trim();
    if (!runId || !trimmed) return false;
    try {
      const res = await api.enqueueAgentSteering(runId, trimmed);
      const nextQueue = (res.queue as unknown as SteeringQueueItem[]) || rt?.steeringQueue || st.agentSteeringQueue;
      set((s) => {
        if (convId && s.agentRunsByConv[convId]) {
          const nextRuns = {
            ...s.agentRunsByConv,
            [convId]: { ...s.agentRunsByConv[convId], steeringQueue: nextQueue },
          };
          return { agentRunsByConv: nextRuns, ...syncActiveAgentFields(s.activeConversationId, nextRuns) };
        }
        return { agentSteeringQueue: nextQueue };
      });
      return true;
    } catch {
      return false;
    }
  },

  withdrawAgentSteering: async (itemId) => {
    const st = get();
    const convId = st.activeConversationId;
    const rt = convId ? st.agentRunsByConv[convId] : undefined;
    const runId = rt?.runId ?? st.activeAgentRunId;
    if (!runId) return;
    try {
      const res = await api.withdrawAgentSteering(runId, itemId);
      const nextQueue = (res.queue as unknown as SteeringQueueItem[]) || rt?.steeringQueue || st.agentSteeringQueue;
      set((s) => {
        if (convId && s.agentRunsByConv[convId]) {
          const nextRuns = {
            ...s.agentRunsByConv,
            [convId]: { ...s.agentRunsByConv[convId], steeringQueue: nextQueue },
          };
          return { agentRunsByConv: nextRuns, ...syncActiveAgentFields(s.activeConversationId, nextRuns) };
        }
        return { agentSteeringQueue: nextQueue };
      });
    } catch {
      // ignore if already consumed
    }
  },

  resolveAgentApproval: async (decision, note = '', editedLayers) => {
    const st = get();
    const convId = st.activeConversationId;
    const rt = convId ? st.agentRunsByConv[convId] : undefined;
    const runId = rt?.runId ?? st.activeAgentRunId;
    const pending = rt?.pendingApproval ?? st.pendingAgentApproval;
    if (!runId || !pending) return;
    try {
      await api.resolveAgentApproval(runId, {
        approvalId: pending.id,
        decision,
        note,
        editedLayers,
      });
      set((s) => {
        if (convId && s.agentRunsByConv[convId]) {
          const nextRuns = {
            ...s.agentRunsByConv,
            [convId]: { ...s.agentRunsByConv[convId], pendingApproval: null },
          };
          return { agentRunsByConv: nextRuns, ...syncActiveAgentFields(s.activeConversationId, nextRuns) };
        }
        return { pendingAgentApproval: null };
      });
    } catch {
      // backend SSE will reconcile
    }
  },

  cancelActiveAgentRun: async () => {
    const st = get();
    const convId = st.activeConversationId;
    const rt = convId ? st.agentRunsByConv[convId] : undefined;
    const runId = rt?.runId ?? st.activeAgentRunId;
    if (runId) {
      await api.cancelAgentRun(runId).catch(() => {});
    }
    const controller = convId ? _activeAgentAborts.get(convId) : undefined;
    if (controller) {
      controller.abort();
      _activeAgentAborts.delete(convId);
    }
    set((s) => {
      if (convId && s.agentRunsByConv[convId]) {
        const nextRuns = { ...s.agentRunsByConv };
        delete nextRuns[convId];
        return { agentRunsByConv: nextRuns, ...syncActiveAgentFields(s.activeConversationId, nextRuns) };
      }
      return {
        activeAgentRunId: null,
        activeAgentConvId: null,
        pendingAgentApproval: null,
      };
    });
  },

  /** Real hybrid-routed Agent execution over SSE (L1 deterministic templates + typed Agent loop + HITL Queue) */
  sendAgentMessage: (text, attachments) => {
    const run = async () => {
      let state = get();
      let convId = state.activeConversationId;
      let activeConv = state.conversations.find((c) => c.id === convId);
      const targetRepoId = activeConv?.repoId || state.repos[0]?.id || '';

      if (!convId || !activeConv) {
        if (!targetRepoId) return;
        try {
          const created = await api.createConversation(targetRepoId, text.slice(0, 18) || '新建评测对话');
          set((s) => ({
            conversations: [created, ...s.conversations],
            activeConversationId: created.id,
          }));
          convId = created.id;
          activeConv = created;
        } catch {
          return;
        }
      }

      state = get();
      const repo = state.repos.find((r) => r.id === (activeConv?.repoId || targetRepoId));
      const userMsgId = 'u-' + Date.now();
      let agentMsgId = 'a-' + (Date.now() + 1);

      const userMsg: ChatMessage = {
        id: userMsgId,
        role: 'user',
        content: text.trim() || '（请基于上传文档执行评测）',
        attachments: attachments.length ? attachments : undefined,
      };
      const initialAgentMsg: ChatMessage = {
        id: agentMsgId,
        role: 'agent',
        content: '',
        isStreaming: true,
        thinking: '',
        thinkingExpanded: true,
      };

      const updateConvRuntime = (
        updater: (prev: ConvAgentRuntime) => ConvAgentRuntime | null
      ) => {
        set((s) => {
          const prev = s.agentRunsByConv[convId] || {
            runId: null,
            steeringQueue: [],
            pendingApproval: null,
          };
          const updated = updater(prev);
          const nextRuns = { ...s.agentRunsByConv };
          if (updated === null) {
            delete nextRuns[convId];
          } else {
            nextRuns[convId] = updated;
          }
          return {
            agentRunsByConv: nextRuns,
            ...syncActiveAgentFields(s.activeConversationId, nextRuns),
          };
        });
      };

      set((s) => {
        const nextRuns: Record<string, ConvAgentRuntime> = {
          ...s.agentRunsByConv,
          [convId]: {
            runId: null,
            steeringQueue: [],
            pendingApproval: null,
          },
        };
        return {
          agentRunsByConv: nextRuns,
          ...syncActiveAgentFields(s.activeConversationId, nextRuns),
          conversations: s.conversations.map((c) =>
            c.id === convId
              ? {
                  ...c,
                  updatedAt: '刚刚',
                  title: c.messages.length === 0 ? (text.trim() || '附件评测对话').slice(0, 18) : c.title,
                  messages: [...c.messages, userMsg, initialAgentMsg],
                }
              : c
          ),
        };
      });

      const patchAgent = (updater: (m: ChatMessage) => ChatMessage) => {
        set((s) => ({
          conversations: s.conversations.map((c) =>
            c.id !== convId
              ? c
              : {
                  ...c,
                  messages: c.messages.map((m) => (m.id === agentMsgId ? updater(m) : m)),
                }
          ),
        }));
      };

      const upsertTask = (incoming: TaskRecord) => {
        set((s) => {
          const exists = s.tasks.some((t) => t.id === incoming.id);
          return {
            tasks: exists
              ? s.tasks.map((t) => (t.id === incoming.id ? incoming : t))
              : [incoming, ...s.tasks],
          };
        });
      };

      const controller = new AbortController();
      _activeAgentAborts.set(convId, controller);

      try {
        await api.streamAgentChat(
          {
            conversationId: convId,
            repoId: repo?.id || targetRepoId,
            message: text,
            modelName: state.selectedChatModel,
            attachmentIds: attachments.map((a) => a.id),
            attachmentsMeta: attachments,
            branch: repo?.branches?.[0] || 'main',
            requireApproval: state.agentRequireApproval,
          },
          (ev, data) => {
            if (ev === 'init') {
              const serverAgentId = String(data.agentMessageId || '');
              const newTitle = data.conversationTitle ? String(data.conversationTitle) : null;
              const serverRunId = data.runId ? String(data.runId) : null;
              if (serverRunId) {
                updateConvRuntime((prev) => ({ ...prev, runId: serverRunId }));
              }
              if (serverAgentId && serverAgentId !== agentMsgId) {
                const oldId = agentMsgId;
                agentMsgId = serverAgentId;
                set((s) => ({
                  conversations: s.conversations.map((c) =>
                    c.id !== convId
                      ? c
                      : {
                          ...c,
                          title: newTitle || c.title,
                          messages: c.messages.map((m) =>
                            m.id === oldId ? { ...m, id: serverAgentId } : m
                          ),
                        }
                  ),
                }));
              }
            } else if (ev === 'queue_updated' || ev === 'queue_consumed') {
              const queue = (data.queue as unknown as SteeringQueueItem[]) || [];
              updateConvRuntime((prev) => ({ ...prev, steeringQueue: queue }));
            } else if (ev === 'approval_required') {
              updateConvRuntime((prev) => ({
                ...prev,
                pendingApproval: data as unknown as PendingApprovalGate,
              }));
            } else if (ev === 'approval_resolved') {
              updateConvRuntime((prev) => ({ ...prev, pendingApproval: null }));
            } else if (ev === 'thinking') {
              const delta = String(data.delta || '');
              if (delta) {
                patchAgent((m) => ({
                  ...m,
                  thinking: (m.thinking || '') + delta,
                }));
              }
            } else if (ev === 'stages') {
              const stages = (data.stages as EvalStageGroup[]) || [];
              const pixels = (data.pixelStates as ChatMessage['pixelStates']) || [];
              const taskObj = data.task as TaskRecord | undefined;
              patchAgent((m) => {
                const mergedStages = m.stages
                  ? stages.map((st) => {
                      const prev = m.stages?.find((p) => p.id === st.id);
                      return prev ? { ...st, expanded: prev.expanded } : st;
                    })
                  : stages;
                return {
                  ...m,
                  stages: mergedStages,
                  pixelStates: pixels,
                };
              });
              if (taskObj && taskObj.id) {
                upsertTask(taskObj);
              }
            } else if (ev === 'content_delta') {
              const delta = String(data.delta || '');
              if (delta) {
                patchAgent((m) => ({
                  ...m,
                  thinkingExpanded: false,
                  content: (m.content || '') + delta,
                }));
              }
            } else if (ev === 'cancelled') {
              const cancelMsg = data.assistantMessage as ChatMessage | undefined;
              if (cancelMsg) {
                patchAgent(() => ({ ...cancelMsg, isStreaming: false }));
              } else {
                patchAgent((m) => ({
                  ...m,
                  isStreaming: false,
                  content: m.content || '> ⏹️ 本次 Agent 执行已由人工中止。',
                }));
              }
              updateConvRuntime(() => null);
            } else if (ev === 'done') {
              const finalMsg = data.assistantMessage as ChatMessage | undefined;
              const finalTask = data.task as TaskRecord | undefined;
              if (finalMsg) {
                patchAgent(() => ({ ...finalMsg, isStreaming: false }));
              } else {
                patchAgent((m) => ({ ...m, isStreaming: false }));
              }
              if (finalTask && finalTask.id) {
                upsertTask(finalTask);
              }
              updateConvRuntime(() => null);
            } else if (ev === 'error') {
              const errMsg = data.assistantMessage as ChatMessage | undefined;
              const errText = String(data.error || 'Agent 执行失败');
              if (errMsg) {
                patchAgent(() => ({ ...errMsg, isStreaming: false }));
              } else {
                patchAgent((m) => ({
                  ...m,
                  isStreaming: false,
                  thinkingExpanded: false,
                  content: `> ⚠️ ${errText}`,
                }));
              }
              updateConvRuntime(() => null);
            }
          },
          controller.signal
        );
      } catch (err) {
        const isAbort = err instanceof DOMException && err.name === 'AbortError';
        const msg = err instanceof Error ? err.message : '后端连接异常';
        patchAgent((m) => ({
          ...m,
          isStreaming: false,
          thinkingExpanded: false,
          content: m.content || (isAbort ? '> ⏹️ 本次 Agent 执行已由人工中止。' : `> ⚠️ Agent 请求失败：${msg}`),
        }));
      } finally {
        if (_activeAgentAborts.get(convId) === controller) {
          _activeAgentAborts.delete(convId);
          updateConvRuntime(() => null);
        }
      }
    };
    void run();
  },

  // Autonomous Mode State
  autoHierarchyMode: '3级',
  setAutoHierarchyMode: (mode) =>
    set((s) => {
      const targetCount = mode === '2级' ? 2 : mode === '3级' ? 3 : 4;
      const next = [...s.autoLayers];
      while (next.length < targetCount) next.push([]);
      return { autoHierarchyMode: mode, autoLayers: next.slice(0, targetCount) };
    }),
  autoLayers: [['cap-dual']],
  autoActiveTemplateId: null,
  autoDirty: false,
  autoFailFast: true,
  setAutoFailFast: (v) => set({ autoFailFast: v, autoDirty: true }),
  markAutoClean: () => set({ autoDirty: false }),
  setAutoLayers: (layers, markDirty = true) =>
    set((s) => ({
      autoLayers: layers.length > 0 ? layers : [[]],
      autoDirty: markDirty ? true : s.autoDirty,
    })),
  addCapToAutoLayer: (layerIdx, capId) =>
    set((s) => {
      // Globally unique across all stages: remove from any other stage first
      const cleaned = s.autoLayers.map((layer) => layer.filter((id) => id !== capId));
      const next = cleaned.map((layer, idx) =>
        idx === layerIdx ? [...layer, capId] : layer
      );
      return { autoLayers: next, autoDirty: true };
    }),
  addCapsToAutoLayer: (layerIdx, capIds) =>
    set((s) => {
      if (capIds.length === 0) return s;
      const incoming = new Set(capIds);
      const cleaned = s.autoLayers.map((layer, idx) =>
        idx === layerIdx ? layer : layer.filter((id) => !incoming.has(id))
      );
      const next = cleaned.map((layer, idx) => {
        if (idx !== layerIdx) return layer;
        const merged = [...layer];
        capIds.forEach((cid) => {
          if (!merged.includes(cid)) merged.push(cid);
        });
        return merged;
      });
      return { autoLayers: next, autoDirty: true };
    }),
  addNewAutoLayerWithCaps: (capIds = [], insertAtIdx) =>
    set((s) => {
      const incoming = new Set(capIds);
      const cleaned = s.autoLayers.map((layer) => layer.filter((id) => !incoming.has(id)));
      const next = [...cleaned];
      if (typeof insertAtIdx === 'number' && insertAtIdx >= 0 && insertAtIdx <= next.length) {
        next.splice(insertAtIdx, 0, [...capIds]);
      } else {
        next.push([...capIds]);
      }
      return {
        autoLayers: next,
        autoDirty: true,
      };
    }),
  removeAutoLayer: (layerIdx) =>
    set((s) => {
      if (s.autoLayers.length <= 1) {
        return { autoLayers: [[]], autoDirty: true };
      }
      return {
        autoLayers: s.autoLayers.filter((_, i) => i !== layerIdx),
        autoDirty: true,
      };
    }),
  removeCapFromAutoLayer: (layerIdx, capIdx) =>
    set((s) => {
      const updated = s.autoLayers.map((layer, idx) =>
        idx === layerIdx ? layer.filter((_, i) => i !== capIdx) : layer
      );
      const compacted =
        updated.length > 1 ? updated.filter((l) => l.length > 0) : updated;
      return {
        autoLayers: compacted.length > 0 ? compacted : [[]],
        autoDirty: true,
      };
    }),
  mergeCapIntoAutoLayer: (fromLayerIdx, capId, toLayerIdx) =>
    set((s) => {
      if (fromLayerIdx === toLayerIdx) return s;
      const next = s.autoLayers.map((layer, idx) => {
        if (idx === fromLayerIdx) return layer.filter((id) => id !== capId);
        if (idx === toLayerIdx) return layer.includes(capId) ? layer : [...layer, capId];
        return layer;
      });
      const compacted = next.filter((l) => l.length > 0);
      return {
        autoLayers: compacted.length > 0 ? compacted : [[]],
        autoDirty: true,
      };
    }),
  extractCapToNewAutoLayer: (fromLayerIdx, capId, insertAtIdx) =>
    set((s) => {
      const sourceLayer = s.autoLayers[fromLayerIdx];
      if (!sourceLayer || !sourceLayer.includes(capId)) return s;
      // Avoid no-op dropping a single-item stage right next to itself
      if (
        sourceLayer.length === 1 &&
        (insertAtIdx === fromLayerIdx || insertAtIdx === fromLayerIdx + 1)
      ) {
        return s;
      }
      const next = s.autoLayers.map((l) => [...l]);
      next[fromLayerIdx] = next[fromLayerIdx].filter((id) => id !== capId);
      const sourceEmptied = next[fromLayerIdx].length === 0;
      let targetIdx = insertAtIdx;
      if (sourceEmptied) {
        next.splice(fromLayerIdx, 1);
        if (targetIdx > fromLayerIdx) targetIdx -= 1;
      }
      targetIdx = Math.max(0, Math.min(next.length, targetIdx));
      next.splice(targetIdx, 0, [capId]);
      return {
        autoLayers: next.length > 0 ? next : [[]],
        autoDirty: true,
      };
    }),
  loadTemplateIntoAuto: (tplId) =>
    set((s) => {
      const tpl = s.evalTemplates.find((t) => t.id === tplId);
      if (!tpl) return s;
      // Globally deduplicate when loading template
      const seen = new Set<string>();
      const cleanLayers = tpl.layers
        .map((l) =>
          l.filter((cid) => {
            if (seen.has(cid)) return false;
            seen.add(cid);
            return true;
          })
        )
        .filter((l) => l.length > 0);
      return {
        autoHierarchyMode: tpl.hierarchyMode,
        autoLayers: cleanLayers.length > 0 ? cleanLayers : [[]],
        autoActiveTemplateId: tpl.id,
        autoDirty: false,
        autoRunConfig: {
          ...s.autoRunConfig,
          evalName: `${tpl.name} · 自主评测`,
          primaryModel: tpl.primaryModel || s.autoRunConfig.primaryModel,
          candidateModels:
            tpl.candidateModels.length > 0
              ? [...tpl.candidateModels]
              : s.autoRunConfig.candidateModels,
          evalMode: tpl.evalMode || s.autoRunConfig.evalMode,
          boundReportId: tpl.boundReportTemplateId || s.autoRunConfig.boundReportId,
        },
      };
    }),
  resetAutoCanvas: () =>
    set({
      autoLayers: [[]],
      autoActiveTemplateId: null,
      autoDirty: false,
    }),
  autoRunConfig: {
    evalName: '',
    primaryModel: '',
    candidateModels: [],
    evalMode: '交叉评测',
    repoId: '',
    branch: 'main',
    commitSha: '',
    boundReportId: 'rtpl-1',
  },
  updateAutoRunConfig: (patch) =>
    set((s) => ({ autoRunConfig: { ...s.autoRunConfig, ...patch } })),
  startAutonomousEval: async () => {
    const s = get();
    const cleanLayers = s.autoLayers.filter((l) => l.length > 0);
    if (cleanLayers.length === 0) return null;
    const repo = s.repos.find((r) => r.id === s.autoRunConfig.repoId) || s.repos[0];
    const created = await api.startTask({
      name: s.autoRunConfig.evalName.trim() || `${repo?.name || 'EVALS'} · 自主编排评测`,
      layers: cleanLayers,
      repoId: repo?.id,
      branch: s.autoRunConfig.branch || repo?.branches?.[0] || 'main',
      commitSha: s.autoRunConfig.commitSha || repo?.commits?.[0]?.sha || '',
      driver: '人工',
      primaryModel: s.autoRunConfig.primaryModel,
      candidateModels: s.autoRunConfig.candidateModels,
      evalMode: s.autoRunConfig.evalMode,
      reportTemplateId: s.autoRunConfig.boundReportId || 'rtpl-1',
      failFast: s.autoFailFast,
    });
    set((st) => ({
      tasks: [created, ...st.tasks.filter((t) => t.id !== created.id)],
      selectedTaskId: created.id,
      activeModal: 'tasks',
    }));
    get().subscribeTaskStream(created.id);
    return created;
  },

  evalTemplates: [],
  reportTemplates: [],
  toggleEvalTemplate: (id) => {
    set((s) => ({
      evalTemplates: s.evalTemplates.map((t) => (t.id === id ? { ...t, enabled: !t.enabled } : t)),
    }));
    void api.toggleEvalTemplate(id).catch(() => {});
  },
  deleteEvalTemplate: (id) => {
    set((s) => ({ evalTemplates: s.evalTemplates.filter((t) => t.id !== id) }));
    void api.deleteEvalTemplate(id).catch(() => {});
  },
  saveEvalTemplate: (tpl) => {
    set((s) => {
      const exists = s.evalTemplates.some((t) => t.id === tpl.id);
      return {
        evalTemplates: exists
          ? s.evalTemplates.map((t) => (t.id === tpl.id ? tpl : t))
          : [tpl, ...s.evalTemplates],
      };
    });
    void api.saveEvalTemplate(tpl).catch(() => {});
  },
  toggleReportTemplate: (id) => {
    set((s) => ({
      reportTemplates: s.reportTemplates.map((t) =>
        t.id === id ? { ...t, enabled: !t.enabled } : t
      ),
    }));
    void api.toggleReportTemplate(id).catch(() => {});
  },
  deleteReportTemplate: (id) => {
    set((s) => ({ reportTemplates: s.reportTemplates.filter((t) => t.id !== id) }));
    void api.deleteReportTemplate(id).catch(() => {});
  },
  saveReportTemplate: (tpl) => {
    set((s) => {
      const exists = s.reportTemplates.some((t) => t.id === tpl.id);
      return {
        reportTemplates: exists
          ? s.reportTemplates.map((t) => (t.id === tpl.id ? tpl : t))
          : [tpl, ...s.reportTemplates],
      };
    });
    void api.saveReportTemplate(tpl).catch(() => {});
  },

  tasks: [],
  selectedTaskId: '',
  selectTask: (id) => set({ selectedTaskId: id }),
  toggleTaskStageExpand: (taskId, stageId) =>
    set((s) => ({
      tasks: s.tasks.map((tk) =>
        tk.id !== taskId
          ? tk
          : {
              ...tk,
              stages: tk.stages.map((st) =>
                st.id === stageId ? { ...st, expanded: !st.expanded } : st
              ),
            }
      ),
    })),
  subscribeTaskStream: (taskId) => {
    if (!taskId || _activeTaskStreams.has(taskId)) return;
    if (typeof EventSource === 'undefined') return;

    const es = new EventSource(api.getTaskStreamUrl(taskId));
    _activeTaskStreams.set(taskId, es);

    const mergeSnapshot = (incoming: TaskRecord) => {
      set((s) => {
        const existing = s.tasks.find((t) => t.id === incoming.id);
        const mergedStages = existing
          ? incoming.stages.map((st) => {
              const prev = existing.stages.find((p) => p.id === st.id);
              return prev ? { ...st, expanded: prev.expanded } : st;
            })
          : incoming.stages;
        const mergedTask: TaskRecord = { ...incoming, stages: mergedStages };
        const exists = Boolean(existing);
        return {
          tasks: exists
            ? s.tasks.map((t) => (t.id === incoming.id ? mergedTask : t))
            : [mergedTask, ...s.tasks],
        };
      });
      if (incoming.status === '已通过' || incoming.status === '异常') {
        closeTaskStream(taskId);
      }
    };

    es.addEventListener('snapshot', (ev) => {
      try {
        const parsed = JSON.parse((ev as MessageEvent).data) as TaskRecord;
        mergeSnapshot(parsed);
      } catch {
        // ignore malformed frame
      }
    });

    es.addEventListener('task_completed', () => {
      closeTaskStream(taskId);
      // Safety sync from SQLite to guarantee 100% final report state even across proxy buffering
      void api
        .getTask(taskId)
        .then((latest) => mergeSnapshot(latest))
        .catch(() => {});
    });

    es.onerror = () => {
      // Close on unrecoverable error so we don't spin infinite retries on deleted tasks
      if (es.readyState === EventSource.CLOSED) {
        _activeTaskStreams.delete(taskId);
      }
    };
  },
  cancelTask: async (taskId) => {
    const updated = await api.cancelTask(taskId);
    set((s) => ({
      tasks: s.tasks.map((t) => (t.id === taskId ? updated : t)),
    }));
  },
  resumeTask: async (taskId) => {
    const updated = await api.resumeTask(taskId);
    set((s) => ({
      tasks: s.tasks.map((t) => (t.id === taskId ? updated : t)),
    }));
    get().subscribeTaskStream(taskId);
  },
  deleteTask: async (taskId) => {
    closeTaskStream(taskId);
    await api.deleteTask(taskId);
    set((s) => {
      const remaining = s.tasks.filter((t) => t.id !== taskId);
      return {
        tasks: remaining,
        selectedTaskId:
          s.selectedTaskId === taskId ? remaining[0]?.id || '' : s.selectedTaskId,
      };
    });
  },

  models: [],
  toggleModel: (id) => {
    set((s) => ({
      models: s.models.map((m) => (m.id === id ? { ...m, enabled: !m.enabled } : m)),
    }));
    void api.toggleModel(id).catch(() => {});
  },
  deleteModel: (id) => {
    set((s) => ({ models: s.models.filter((m) => m.id !== id) }));
    void api.deleteModel(id).catch(() => {});
  },
  addModelsBatch: async (items) => {
    try {
      const saved = await api.addModelsBatch(items);
      set((s) => {
        const savedMap = new Map(saved.map((m) => [m.id, m]));
        const kept = s.models.filter((m) => !savedMap.has(m.id));
        return { models: [...saved, ...kept] };
      });
    } catch {
      set((s) => ({
        models: [
          ...items.map((it, idx) => ({ ...it, id: `m-${Date.now()}-${idx}` })),
          ...s.models,
        ],
      }));
    }
  },

  archivedGroups: [],
  toggleArchiveGroupExpand: (repoId) =>
    set((s) => ({
      archivedGroups: s.archivedGroups.map((g) =>
        g.repoId === repoId ? { ...g, expanded: !g.expanded } : g
      ),
    })),
  restoreArchivedRepo: (repoId) => {
    void api
      .restoreArchivedRepo(repoId)
      .then(() => get().hydrateFromBackend())
      .catch(() => {});
    set((s) => {
      const grp = s.archivedGroups.find((g) => g.repoId === repoId);
      if (!grp) return s;
      const repoExists = s.repos.some((r) => r.id === repoId);
      return {
        repos: repoExists
          ? s.repos
          : [
              ...s.repos,
              {
                id: grp.repoId,
                name: grp.repoName,
                type: 'Local Git',
                address: `D:\\code\\${grp.repoName}`,
                branches: ['main'],
                commits: [],
              },
            ],
        conversations: [
          ...grp.conversations.map((c) => ({
            id: c.id,
            repoId: grp.repoId,
            title: c.title,
            updatedAt: '已恢复',
            messages: [],
          })),
          ...s.conversations,
        ],
        archivedGroups: s.archivedGroups.filter((g) => g.repoId !== repoId),
      };
    });
  },
  deleteArchivedRepo: (repoId) => {
    set((s) => ({
      archivedGroups: s.archivedGroups.filter((g) => g.repoId !== repoId),
    }));
    void api.deleteArchivedRepo(repoId).catch(() => {});
  },
  restoreArchivedChat: (repoId, chatId) => {
    void api
      .restoreArchivedChat(chatId)
      .then(() => get().hydrateFromBackend())
      .catch(() => {});
    set((s) => {
      const grp = s.archivedGroups.find((g) => g.repoId === repoId);
      const chat = grp?.conversations.find((c) => c.id === chatId);
      if (!grp || !chat) return s;
      const repoExists = s.repos.some((r) => r.id === repoId);
      return {
        repos: repoExists
          ? s.repos
          : [
              ...s.repos,
              {
                id: grp.repoId,
                name: grp.repoName,
                type: 'Local Git',
                address: `D:\\code\\${grp.repoName}`,
                branches: ['main'],
                commits: [],
              },
            ],
        conversations: [
          {
            id: chat.id,
            repoId: grp.repoId,
            title: chat.title,
            updatedAt: '已恢复',
            messages: [],
          },
          ...s.conversations,
        ],
        archivedGroups: s.archivedGroups
          .map((g) =>
            g.repoId === repoId
              ? { ...g, conversations: g.conversations.filter((c) => c.id !== chatId) }
              : g
          )
          .filter((g) => g.conversations.length > 0),
      };
    });
  },
  deleteArchivedChat: (repoId, chatId) => {
    set((s) => ({
      archivedGroups: s.archivedGroups
        .map((g) =>
          g.repoId === repoId
            ? { ...g, conversations: g.conversations.filter((c) => c.id !== chatId) }
            : g
        )
        .filter((g) => g.conversations.length > 0),
    }));
    void api.deleteArchivedChat(chatId).catch(() => {});
  },
}));
