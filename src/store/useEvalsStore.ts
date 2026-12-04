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
    verdict: 'BLOCK 拦截' | 'PASS 通过' | 'WARN 关注';
    taskId?: string;
  };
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
  category: '基础检查与审阅' | '黑白盒与传统集成' | 'AI 能力评测';
  iconKind: 'dual' | 'check' | 'code' | 'partition' | 'boundary' | 'db' | 'rag' | 'bars';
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
  { id: 'cap-dual', name: '双模型交叉审阅', category: '基础检查与审阅', iconKind: 'dual', tag: 'AI 审阅', dotColor: '#0F172A' },
  { id: 'cap-fact', name: 'Fact-Check 核验', category: '基础检查与审阅', iconKind: 'check', tag: '事实核验', dotColor: '#86CCCA' },
  { id: 'cap-lint', name: '代码规范卫生', category: '基础检查与审阅', iconKind: 'code', tag: 'Lint', dotColor: '#0F172A' },
  { id: 'cap-eq', name: '黑白盒 · 等价类划分', category: '黑白盒与传统集成', iconKind: 'partition', tag: '传统 · 同步', dotColor: '#86CCCA' },
  { id: 'cap-bound', name: '边界值分析', category: '黑白盒与传统集成', iconKind: 'boundary', tag: '传统 · 同步', dotColor: '#86CCCA' },
  { id: 'cap-sql', name: 'HTTP + SQL 落库校验', category: '黑白盒与传统集成', iconKind: 'db', tag: '集成 · 同步', dotColor: '#86CCCA' },
  { id: 'cap-rag-ret', name: 'RAG 检索召回', category: 'AI 能力评测', iconKind: 'rag', tag: 'AI · 交叉', dotColor: '#FF71CE' },
  { id: 'cap-rag-faith', name: 'RAG 防幻觉 Faithfulness', category: 'AI 能力评测', iconKind: 'rag', tag: 'AI · 交叉', dotColor: '#FF71CE' },
  { id: 'cap-agent-tool', name: 'Agent 工具准确率', category: 'AI 能力评测', iconKind: 'bars', tag: 'AI · 交叉', dotColor: '#FF71CE' },
];

export const SKILLS_LIST = [
  { id: 'security-audit', name: 'security-audit', desc: '安全与并发裸奔检查' },
  { id: 'release-hygiene', name: 'release-hygiene', desc: '死代码与发布规范核验' },
  { id: 'technical-writing', name: 'technical-writing', desc: '需求与接口文档对齐核验' },
];

const INITIAL_REPORT_MD = `# 企业 PR 缺陷诊断单

> 仓库：{{ repo_name }} · 分支：{{ branch }} · 提交：{{ commit_sha }} · 模型：{{ models }}

## 1. 跨模型审阅发现 {{ cross_review_findings }}

| 文件路径 | 风险等级 | 问题描述 | 修复建议 |
| :--- | :---: | :--- | :--- |
| \`src/service/OrderDeduct.java\` | **P0 严重** | 并发扣款行锁顺序冲突（2 处死锁路径） | 统一按 \`account_id\` 升序加锁 |
| \`src/dao/AccountMapper.xml\` | **P1 高危** | 缺少乐观锁版本校验 | 更新条件补充 \`version\` 字段 |

## 2. 自动化压测与事务快照 {{ sandbox_results }}

Evals Runner 200 并发压测捕获 2 次行锁死锁回滚，建议统一加锁顺序并补充乐观锁校验。

\`\`\`sql
SELECT balance, version FROM account_wallet
WHERE user_id = #{userId} FOR UPDATE;
\`\`\``;

const RENDERED_TASK_REPORT_MD = `# 企业 PR 缺陷诊断单

> 仓库：order-service · 分支：feat/pay-v2 · 提交：#f8c21e9 · 综合通过率：96.4%

## 1. 跨模型审阅发现

| 文件路径 | 风险等级 | 问题描述 | 修复建议 |
| :--- | :---: | :--- | :--- |
| \`src/service/OrderDeduct.java\` | **P0 严重** | 并发扣款行锁顺序冲突（捕获 2 处死锁） | 在 \`deductBatch()\` 统一按 \`account_id\` 升序加锁 |
| \`src/dao/AccountMapper.xml\` | **P1 高危** | 缺少乐观锁 \`version\` 校验 | SQL 更新补充 \`WHERE version = #{version}\` |

## 2. 自动化压测与事务快照

Evals Runner 200 线程并发压测捕获 2 次死锁回滚（等待超时 500ms），双模型（Claude 3.7 Sonnet × DeepSeek-V4 Pro）交叉一致性 92%。

\`\`\`sql
SELECT balance, version FROM account_wallet
WHERE user_id = #{userId} FOR UPDATE;
\`\`\``;

const INITIAL_COMMITS: CommitRecord[] = [
  {
    sha: 'f8c21e9',
    message: 'feat(pay): 增加并发锁与幂等性校验 (#19)',
    author: 'zhangwei',
    timeAgo: '10m ago · ✓ 11/11',
    dateGroup: 'Commits on Nov 28, 2026',
    branch: 'feat/pay-v2',
    badge: 'Verified',
    avatarBg: '#FFCE5C',
  },
  {
    sha: '5e74f52',
    message: 'fix(order): 修复超卖边界条件异常 (#18)',
    author: 'linlin',
    timeAgo: '2h ago · ✓ PASS',
    dateGroup: 'Commits on Nov 28, 2026',
    branch: 'feat/pay-v2',
    badge: 'PASS',
    avatarBg: '#CCFBF1',
  },
  {
    sha: 'd12b18e',
    message: 'chore(sql): 优化订单流水索引结构',
    author: 'chenmo',
    timeAgo: '5h ago',
    dateGroup: 'Commits on Nov 28, 2026',
    branch: 'main',
    avatarBg: '#E0E7FF',
  },
  {
    sha: '70f11ec',
    message: 'fix(sandbox): serialize profile writes',
    author: 'Aiden-ML',
    timeAgo: '2d ago · ✓ PASS',
    dateGroup: 'Commits on Nov 26, 2026',
    branch: 'fix/order',
    badge: 'Verified',
    avatarBg: '#FCE7F3',
  },
  {
    sha: '6b97af4',
    message: 'Merge pull request #14 from Aiden-ML/dev',
    author: 'Aiden-ML',
    timeAgo: '2d ago',
    dateGroup: 'Commits on Nov 26, 2026',
    branch: 'main',
    avatarBg: '#FCE7F3',
  },
  {
    sha: 'd3b3834',
    message: 'test(ui): await input and completion readiness',
    author: 'Aiden-ML',
    timeAgo: '3d ago',
    dateGroup: 'Commits on Nov 26, 2026',
    branch: 'main',
    avatarBg: '#FCE7F3',
  },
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

  // Autonomous Orchestration State (persisted seamlessly across dual-track switches!)
  autoHierarchyMode: '2级' | '3级' | '4级' | '自定义';
  setAutoHierarchyMode: (m: '2级' | '3级' | '4级' | '自定义') => void;
  autoLayers: string[][];
  addCapToAutoLayer: (layerIdx: number, capId: string) => void;
  removeCapFromAutoLayer: (layerIdx: number, capIdx: number) => void;
  loadTemplateIntoAuto: (tplId: string) => void;
  autoRunConfig: {
    evalName: string;
    primaryModel: string;
    candidateModels: string[];
    repoId: string;
    branch: string;
    commitSha: string;
    boundReportId: string;
  };
  updateAutoRunConfig: (patch: Partial<EvalsState['autoRunConfig']>) => void;
  startAutonomousEval: () => void;

  // Templates
  evalTemplates: EvalTemplate[];
  reportTemplates: ReportTemplate[];
  toggleEvalTemplate: (id: string) => void;
  deleteEvalTemplate: (id: string) => void;
  saveEvalTemplate: (tpl: EvalTemplate) => void;
  toggleReportTemplate: (id: string) => void;
  deleteReportTemplate: (id: string) => void;
  saveReportTemplate: (tpl: ReportTemplate) => void;

  // Tasks
  tasks: TaskRecord[];
  selectedTaskId: string;
  selectTask: (id: string) => void;
  toggleTaskStageExpand: (taskId: string, stageId: string) => void;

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
          tasks: data.tasks.length > 0 ? data.tasks : s.tasks,
          selectedTaskId: data.tasks[0]?.id || s.selectedTaskId,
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
            commitSha: firstRepo?.commits?.[0]?.sha || '',
            boundReportId: data.reportTemplates[0]?.id || s.autoRunConfig.boundReportId,
          },
        };
      });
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

  repos: [
    {
      id: 'repo-order',
      name: 'order-service',
      type: 'Local Git',
      address: 'D:\\code\\order-service',
      customReportDir: 'D:\\EvalsWorkspaces\\order-service\\reports',
      pinned: true,
      branches: ['feat/pay-v2', 'main', 'fix/order'],
      commits: INITIAL_COMMITS,
    },
    {
      id: 'repo-rag',
      name: 'rag-assistant',
      type: 'GitHub Remote',
      address: 'github.com/Aiden-ML/rag-assistant',
      branches: ['main', 'feat/chunk-v3'],
      commits: INITIAL_COMMITS.slice(0, 4),
    },
    {
      id: 'repo-gateway',
      name: 'api-gateway',
      type: 'Local Git',
      address: 'D:\\code\\api-gateway',
      branches: ['main', 'feat/ratelimit'],
      commits: INITIAL_COMMITS.slice(0, 3),
    },
  ],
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

  conversations: [
    {
      id: 'conv-1',
      repoId: 'repo-order',
      title: '并发扣款死锁复测',
      pinned: true,
      updatedAt: '2 分钟前',
      messages: [
        {
          id: 'msg-u1',
          role: 'user',
          attachments: [{ id: 'att-1', name: '支付需求说明书.pdf', size: '1.4 MB', kind: 'pdf' }],
          content:
            '请基于最新提交 `#f8c21e9`，对照支付需求说明书中的幂等与行锁要求，复测高并发扣款场景下的死锁风险。',
        },
        {
          id: 'msg-a1',
          role: 'agent',
          thinkingDuration: '2.3s',
          thinkingExpanded: false,
          thinking:
            '1. 读取提交 #f8c21e9 变更集：涉及 OrderDeduct.java 与 AccountMapper.xml。\n2. 对照《支付需求说明书.pdf》第 4.2 节：批量扣款需满足账户级幂等且禁止跨表逆序加锁。\n3. 编排三阶段流水线：顶层双模型审阅 → 中层 Evals Runner 200 线程并发 SQL 压测 → 生成企业缺陷诊断单。',
          pixelStates: [
            'done', 'done', 'done', 'done', 'done', 'done',
            'pink', 'pink', 'pink', 'pink', 'pink', 'pink',
          ],
          stages: [
            {
              id: 'st-1',
              stageLabel: 'Stage 1',
              title: '基础检查 ✓',
              modeTag: '串行',
              status: 'done',
              summaryText: '1.2s',
              expanded: false,
              items: [
                { id: 'i1', name: '双模型交叉审阅', mode: 'Claude × DeepSeek', status: 'done', duration: '0.8s' },
                { id: 'i2', name: '代码规范卫生', mode: 'Lint', status: 'done', duration: '0.4s' },
              ],
            },
            {
              id: 'st-2',
              stageLabel: 'Stage 2',
              title: '并发 SQL 集成 + 双模型交叉',
              modeTag: '并行沙箱',
              status: 'done',
              summaryText: '100%',
              expanded: false,
              items: [
                { id: 'i3', name: '黑白盒 · 等价类划分', mode: '沙箱引擎 · 42/42', status: 'done', duration: '11s' },
                { id: 'i4', name: 'HTTP + SQL 落库校验', mode: '捕获 2 处死锁', status: 'done', duration: '18s' },
              ],
            },
            {
              id: 'st-3',
              stageLabel: 'Stage 3',
              title: '报告输出',
              modeTag: '自动落盘',
              status: 'done',
              summaryText: '已生成',
              expanded: false,
              items: [
                { id: 'i5', name: '写入企业 PR 缺陷诊断单.md', mode: 'Markdown', status: 'done', duration: '0.3s' },
              ],
            },
          ],
          content:
            '已完成 `#f8c21e9` 的三阶段交叉评测。在 **200 并发线程梯度压测**下捕获到 `account_balance` 与 `order_ledger` 存在交叉加锁顺序，触发了 2 次事务死锁回滚：',
          reportCard: {
            title: '企业缺陷诊断单：并发扣款行锁顺序冲突',
            summary:
              '检测到 2 处高危死锁路径（account_balance 与 order_ledger 交叉加锁），建议按账户 ID 升序加锁后重测。',
            verdict: 'BLOCK 拦截',
            taskId: 'task-1',
          },
        },
      ],
    },
    {
      id: 'conv-2',
      repoId: 'repo-order',
      title: 'v1.2 PR 双模型审阅',
      updatedAt: '1 小时前',
      messages: [
        {
          id: 'msg-u2',
          role: 'user',
          content: '帮我用 @PR 双审阅模板 快速扫描一下 `#5e74f52` 的超卖修复是否有遗漏边界。',
        },
        {
          id: 'msg-a2',
          role: 'agent',
          thinkingDuration: '1.6s',
          thinkingExpanded: false,
          thinking: '正在对比库存扣减 SQL 条件 `stock >= #{count}` 与 Redis 预扣减回滚补偿逻辑...',
          content:
            '双模型（Claude 3.7 Sonnet × DeepSeek-V4 Pro）交叉审阅通过：\n- 库存扣减已补充 `WHERE stock >= #{qty}` 原子防超卖条件；\n- 异常分支已包含幂等令牌释放，未发现高危死锁或超卖漏洞。',
          reportCard: {
            title: 'PR 双审阅简报：超卖边界条件修复验证',
            summary: '42 项等价类与零值边界断言全部通过，双模型无分歧。',
            verdict: 'PASS 通过',
            taskId: 'task-2',
          },
        },
      ],
    },
    {
      id: 'conv-o3',
      repoId: 'repo-order',
      title: '订单状态机幂等回归校验',
      updatedAt: '3 小时前',
      messages: [
        {
          id: 'msg-uo3',
          role: 'user',
          content: '核验取消订单与异步支付回调并发到达时的状态机跃迁合法性。',
        },
        {
          id: 'msg-ao3',
          role: 'agent',
          content: '已完成 18 组并发时序交错用例测试，`PAID -> CANCELLED` 非法逆向跃迁已被乐观锁全部拦截。',
        },
      ],
    },
    {
      id: 'conv-o4',
      repoId: 'repo-order',
      title: '优惠券拆单分摊精度边界测试',
      updatedAt: '昨天',
      messages: [
        {
          id: 'msg-uo4',
          role: 'user',
          content: '检查尾差 1 分钱场景下多子单退款总和是否严格等于实付金额。',
        },
        {
          id: 'msg-ao4',
          role: 'agent',
          content: '边界值分析通过：尾差固定补偿至最后一笔有效子单，累计退款零误差。',
        },
      ],
    },
    {
      id: 'conv-o5',
      repoId: 'repo-order',
      title: '分库分表路由键死代码清理核验',
      updatedAt: '2 天前',
      messages: [],
    },
    {
      id: 'conv-o6',
      repoId: 'repo-order',
      title: 'Hikari 连接池峰值超时复盘',
      updatedAt: '3 天前',
      messages: [],
    },
    {
      id: 'conv-o7',
      repoId: 'repo-order',
      title: '对账流水表联合索引覆盖率审阅',
      updatedAt: '4 天前',
      messages: [],
    },
    {
      id: 'conv-3',
      repoId: 'repo-rag',
      title: '切片策略防幻觉回归',
      updatedAt: '昨天',
      messages: [
        {
          id: 'msg-u3',
          role: 'user',
          content: '评估语义滑窗切片 512 tokens 下的 Faithfulness 防幻觉指标。',
        },
        {
          id: 'msg-a3',
          role: 'agent',
          content: '当前 `rag-assistant` 在 512 切片窗口下 Faithfulness 得分为 **0.94**，较上一版本提升 +4.2%。',
        },
      ],
    },
    {
      id: 'conv-gw1',
      repoId: 'repo-gateway',
      title: '令牌桶限流突发流量边界测试',
      updatedAt: '昨天',
      messages: [],
    },
  ],
  activeConversationId: 'conv-1',
  selectedChatModel: 'Claude 3.7 Sonnet',
  setSelectedChatModel: (m) => set({ selectedChatModel: m }),
  selectConversation: (id) => set({ activeConversationId: id }),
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
      mode: 'agent',
    }));
    void api
      .createConversation(repoId)
      .then((created) => {
        set((s) => ({
          conversations: s.conversations.map((c) => (c.id === tempId ? created : c)),
          activeConversationId: s.activeConversationId === tempId ? created.id : s.activeConversationId,
        }));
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

  /** Realistic multi-stage streaming simulation (Thinking -> Stage Steps -> Token Markdown -> Diagnosis Card) */
  sendAgentMessage: (text, attachments) => {
    const state = get();
    const convId = state.activeConversationId;
    if (!convId) return;

    const userMsg: ChatMessage = {
      id: 'u-' + Date.now(),
      role: 'user',
      content: text,
      attachments: attachments.length ? attachments : undefined,
    };

    const agentMsgId = 'a-' + (Date.now() + 1);
    const initialAgentMsg: ChatMessage = {
      id: agentMsgId,
      role: 'agent',
      content: '',
      isStreaming: true,
      thinking: '',
      thinkingExpanded: true,
      pixelStates: Array(12).fill('pending'),
      stages: [
        {
          id: 'live-s1',
          stageLabel: 'Stage 1',
          title: '顶层 · 基础检查与静态审阅',
          modeTag: '串行',
          status: 'running',
          summaryText: '执行中...',
          expanded: true,
          items: [
            { id: 'ls1', name: '解析 Git 差异与调用链上下文', mode: 'AST 分析', status: 'running' },
            { id: 'ls2', name: '双模型交叉静态审阅', mode: `${state.selectedChatModel} × DeepSeek`, status: 'pending' },
          ],
        },
        {
          id: 'live-s2',
          stageLabel: 'Stage 2',
          title: '中层 · 独立沙箱并发与等价类验证',
          modeTag: '并行 · 2 项',
          status: 'pending',
          summaryText: '等待中',
          expanded: false,
          items: [
            { id: 'ls3', name: '黑白盒等价类边界用例', mode: '隔离沙箱', status: 'pending' },
            { id: 'ls4', name: '高并发事务一致性与锁顺序检测', mode: 'SQL 探针', status: 'pending' },
          ],
        },
        {
          id: 'live-s3',
          stageLabel: 'Stage 3',
          title: '底层 · 汇总诊断与本地落盘',
          modeTag: 'Markdown',
          status: 'pending',
          summaryText: '等待中',
          expanded: false,
          items: [
            { id: 'ls5', name: '渲染企业 PR 缺陷诊断单并写入报告目录', mode: '自动落盘', status: 'pending' },
          ],
        },
      ],
    };

    set((s) => ({
      conversations: s.conversations.map((c) =>
        c.id === convId
          ? {
              ...c,
              updatedAt: '刚刚',
              title: c.messages.length === 0 ? text.slice(0, 16) : c.title,
              messages: [...c.messages, userMsg, initialAgentMsg],
            }
          : c
      ),
    }));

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

    const thoughtChunks = [
      '正在读取当前绑定仓库最新提交与变更 AST 语法树...\n',
      `已匹配模型策略：主模型 ${state.selectedChatModel} + 交叉复核模型 DeepSeek-V4 Pro。\n`,
      '识别到高风险并发临界区，正在动态编排 3 层评测沙箱流水线并挂载只读工作树...',
    ];

    // Stream thinking chunks
    thoughtChunks.forEach((chunk, idx) => {
      setTimeout(() => {
        patchAgent((m) => ({
          ...m,
          thinking: (m.thinking || '') + chunk,
          pixelStates: m.pixelStates?.map((p, pi) => (pi <= idx + 1 ? 'running' : p)),
        }));
      }, (idx + 1) * 420);
    });

    // Transition Stage 1 -> Stage 2 (auto-collapse thinking smoothly, expand Stage 2 with push physics!)
    setTimeout(() => {
      patchAgent((m) => ({
        ...m,
        thinkingDuration: '1.8s',
        thinkingExpanded: false,
        pixelStates: ['done', 'done', 'done', 'done', 'running', 'running', 'running', 'pending', 'pending', 'pending', 'pending', 'pending'],
        stages: m.stages?.map((st) => {
          if (st.id === 'live-s1') {
            return {
              ...st,
              status: 'done',
              summaryText: '1.1s ✓',
              expanded: false,
              items: st.items.map((it) => ({ ...it, status: 'done', duration: '0.5s' })),
            };
          }
          if (st.id === 'live-s2') {
            return {
              ...st,
              status: 'running',
              summaryText: '并行执行中 (1/2)',
              expanded: true,
              items: [
                { ...st.items[0], status: 'done', duration: '1.4s' },
                { ...st.items[1], status: 'running' },
              ],
            };
          }
          return st;
        }),
      }));
    }, 1750);

    // Transition Stage 2 -> Stage 3 + Start streaming Markdown answer tokens!
    const finalAnswer = `已完成针对输入指令的自动化分层评测。

### 核心评测结论
- **静态与规范审阅**：语法与接口契约校验全部通过，双模型审查一致性 **94.5%**；
- **并发与边界压测**：已执行 \`120\` 组等价类与并发锁冲突探针，幂等键校验表现稳定，但建议对批量锁按主键升序排列以避免极端竞争。

\`\`\`sql
-- 推荐的幂等与升序加锁写法
SELECT id, balance, version FROM account_wallet
WHERE id IN (:sortedIds) FOR UPDATE;
\`\`\``;

    setTimeout(() => {
      patchAgent((m) => ({
        ...m,
        pixelStates: [
          'done', 'done', 'done', 'done', 'done', 'done',
          'pink', 'pink', 'pink', 'pink', 'pink', 'pink',
        ],
        stages: m.stages?.map((st) => ({
          ...st,
          status: 'done',
          summaryText: st.id === 'live-s1' ? '1.1s' : st.id === 'live-s2' ? '100%' : '已落盘',
          expanded: false,
          items: st.items.map((it) => ({ ...it, status: 'done', duration: it.duration || '0.9s' })),
        })),
      }));

      // Stream markdown smoothly in chunks
      let cursor = 0;
      const timer = setInterval(() => {
        cursor += 12;
        if (cursor >= finalAnswer.length) {
          clearInterval(timer);
          patchAgent((m) => ({
            ...m,
            content: finalAnswer,
            isStreaming: false,
            reportCard: {
              title: '自动化评测报告：并发幂等与边界复测完成',
              summary: '全链路 3 层 5 项原子能力执行完毕，报告已自动写入项目落盘目录。点击查看详情。',
              verdict: 'PASS 通过',
              taskId: 'task-1',
            },
          }));
        } else {
          patchAgent((m) => ({
            ...m,
            content: finalAnswer.slice(0, cursor),
          }));
        }
      }, 35);
    }, 3100);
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
  autoLayers: [
    ['cap-dual', 'cap-lint'],
    ['cap-eq', 'cap-sql', 'cap-rag-faith'],
    ['cap-fact'],
  ],
  addCapToAutoLayer: (layerIdx, capId) =>
    set((s) => ({
      autoLayers: s.autoLayers.map((layer, idx) =>
        idx === layerIdx && !layer.includes(capId) ? [...layer, capId] : layer
      ),
    })),
  removeCapFromAutoLayer: (layerIdx, capIdx) =>
    set((s) => ({
      autoLayers: s.autoLayers.map((layer, idx) =>
        idx === layerIdx ? layer.filter((_, i) => i !== capIdx) : layer
      ),
    })),
  loadTemplateIntoAuto: (tplId) =>
    set((s) => {
      const tpl = s.evalTemplates.find((t) => t.id === tplId);
      if (!tpl) return s;
      return {
        autoHierarchyMode: tpl.hierarchyMode,
        autoLayers: tpl.layers.map((l) => [...l]),
        autoRunConfig: {
          ...s.autoRunConfig,
          evalName: `${tpl.name} · 自主评测`,
          primaryModel: tpl.primaryModel,
          candidateModels: [...tpl.candidateModels],
          boundReportId: tpl.boundReportTemplateId,
        },
      };
    }),
  autoRunConfig: {
    evalName: '支付模块 v1.2 并发提测',
    primaryModel: 'Claude 3.7 Sonnet',
    candidateModels: ['DeepSeek-V4 Pro', 'GPT-4o'],
    repoId: 'repo-order',
    branch: 'feat/pay-v2',
    commitSha: 'f8c21e9',
    boundReportId: 'rtpl-1',
  },
  updateAutoRunConfig: (patch) =>
    set((s) => ({ autoRunConfig: { ...s.autoRunConfig, ...patch } })),
  startAutonomousEval: () => {
    const s = get();
    const repo = s.repos.find((r) => r.id === s.autoRunConfig.repoId) || s.repos[0];
    const totalCards = Math.max(3, s.autoLayers.reduce((acc, l) => acc + l.length, 0) + 1);
    const newTaskId = 'task-' + Date.now();
    const newTask: TaskRecord = {
      id: newTaskId,
      name: s.autoRunConfig.evalName || '自主编排评测任务',
      repoId: repo.id,
      repoName: repo.name,
      branch: s.autoRunConfig.branch,
      commitSha: s.autoRunConfig.commitSha,
      driver: '人工',
      status: '运行中',
      progressPct: 35,
      createdAt: Date.now(),
      timeLabel: '刚刚',
      modelsLabel: `${s.autoRunConfig.primaryModel} × ${s.autoRunConfig.candidateModels.join(' / ')}`,
      savePath: repo.customReportDir || s.defaultReportDir,
      cardStates: Array.from({ length: totalCards }, (_, i) =>
        i === 0 ? 'done' : i === 1 ? 'running' : 'pending'
      ),
      stages: s.autoLayers.map((layer, idx) => ({
        id: `auto-st-${idx}`,
        stageLabel: `Stage ${idx + 1}`,
        title: idx === 0 ? '顶层 · 基础检查' : idx === 1 ? '中层 · 同步 / 交叉评测' : `第 ${idx + 1} 层评测`,
        modeTag: idx === 0 ? '串行' : `并行 · ${layer.length} 项`,
        status: idx === 0 ? 'done' : idx === 1 ? 'running' : 'pending',
        summaryText: idx === 0 ? `已完成 ${layer.length}/${layer.length}` : idx === 1 ? `进行中 1/${Math.max(1, layer.length)}` : '未执行',
        expanded: idx === 1,
        items: layer.map((cid, ci) => {
          const cap = ATOMIC_CAPABILITIES.find((c) => c.id === cid);
          return {
            id: `${cid}-${ci}`,
            name: cap?.name || cid,
            mode: cap?.tag || '沙箱',
            status: idx === 0 ? 'done' : idx === 1 && ci === 0 ? 'running' : 'pending',
            duration: idx === 0 ? '1.1s' : undefined,
          };
        }),
      })),
      reportMarkdown: RENDERED_TASK_REPORT_MD,
      logs: [
        { ts: '16:10:01', level: 'INFO', stage: 'Stage1', text: `Mounting ${repo.name}@${s.autoRunConfig.commitSha} in isolated worktree` },
        { ts: '16:10:03', level: 'PASS', stage: 'Stage1', text: 'Top-level static & dual-model checks passed (1.1s)' },
        { ts: '16:10:05', level: 'INFO', stage: 'Stage2', text: `Running cross-eval with ${s.autoRunConfig.candidateModels.join(', ')}...` },
      ],
    };
    set((st) => ({
      tasks: [newTask, ...st.tasks],
      selectedTaskId: newTaskId,
      activeModal: 'tasks',
    }));
  },

  evalTemplates: [
    {
      id: 'etpl-1',
      name: 'feat/fix 提测模板',
      tags: ['提测', '交叉'],
      desc: '覆盖等价类与落库集成校验',
      enabled: true,
      hierarchyMode: '3级',
      inheritChatModel: true,
      primaryModel: 'Claude 3.7 Sonnet',
      candidateModels: ['DeepSeek-V4 Pro', 'GPT-4o'],
      evalMode: '交叉评测',
      layers: [['cap-dual', 'cap-lint'], ['cap-eq', 'cap-sql', 'cap-rag-faith'], ['cap-fact']],
      boundReportTemplateId: 'rtpl-1',
    },
    {
      id: 'etpl-2',
      name: 'PR 双审阅模板',
      tags: ['快检', '双模型'],
      desc: '交叉审阅与规范卫生快速流',
      enabled: true,
      hierarchyMode: '2级',
      inheritChatModel: true,
      primaryModel: 'DeepSeek-V4 Pro',
      candidateModels: ['Claude 3.7 Sonnet'],
      evalMode: '交叉评测',
      layers: [['cap-dual', 'cap-lint'], ['cap-fact']],
      boundReportTemplateId: 'rtpl-1',
    },
    {
      id: 'etpl-3',
      name: '传统 + RAG 混合验收模板',
      tags: ['全量', 'AI'],
      desc: '全链路集成与防幻觉联合验收',
      enabled: false,
      hierarchyMode: '3级',
      inheritChatModel: false,
      primaryModel: 'Gemini 2.5 Pro',
      candidateModels: ['DeepSeek-V4 Pro'],
      evalMode: '同步评测',
      layers: [['cap-lint'], ['cap-eq', 'cap-bound', 'cap-sql'], ['cap-rag-ret', 'cap-rag-faith']],
      boundReportTemplateId: 'rtpl-2',
    },
    {
      id: 'etpl-4',
      name: '安全红线阻断快检',
      tags: ['安全', '2级'],
      desc: '高危注入与死锁快速阻断',
      enabled: true,
      hierarchyMode: '2级',
      inheritChatModel: true,
      primaryModel: 'Claude 3.7 Sonnet',
      candidateModels: ['GLM-5.3'],
      evalMode: '交叉评测',
      layers: [['cap-dual'], ['cap-sql']],
      boundReportTemplateId: 'rtpl-1',
    },
  ],
  reportTemplates: [
    { id: 'rtpl-1', name: '企业 PR 缺陷诊断单', tags: ['PR', '缺陷'], enabled: true, markdown: INITIAL_REPORT_MD },
    { id: 'rtpl-2', name: '版本全量验收报告', tags: ['回归', '全量'], enabled: true, markdown: '# 版本全量验收报告\n\n> 仓库：{{ repo_name }} · 分支：{{ branch }}\n\n## 1. 验收指标汇总\n\n{{ cross_review_findings }}' },
    { id: 'rtpl-3', name: 'AI 价值与幻觉审计', tags: ['AI', '交叉'], enabled: true, markdown: '# AI 价值与幻觉审计单\n\n> 评测模型：{{ models }}\n\n## Faithfulness 明细\n\n{{ sandbox_results }}' },
    { id: 'rtpl-4', name: '开源发布自检清单', tags: ['合规'], enabled: false, markdown: '# 开源发布自检清单\n\n- 许可证核验：PASS\n- 敏感凭据扫描：{{ block_status }}' },
    { id: 'rtpl-5', name: '极简冒烟结论摘要', tags: ['快检'], enabled: true, markdown: '# 极简冒烟结论摘要\n\n提交 `{{ commit_sha }}` 冒烟结果：**{{ block_status }}**' },
  ],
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

  tasks: [
    {
      id: 'task-1',
      name: '并发扣款死锁复测 · feat/pay-v2',
      repoId: 'repo-order',
      repoName: 'order-service',
      branch: 'feat/pay-v2',
      commitSha: 'f8c21e9',
      driver: 'Agent',
      status: '运行中',
      progressPct: 68,
      createdAt: Date.now() - 120_000,
      timeLabel: '2 分钟前',
      modelsLabel: 'Claude 3.7 Sonnet × DeepSeek-V4 Pro',
      savePath: 'D:\\EvalsWorkspaces\\order-service\\reports\\run-042.md',
      cardStates: ['done', 'done', 'done', 'done', 'running', 'pending'],
      stages: [
        {
          id: 'tk1-s1',
          stageLabel: 'Stage 1',
          title: '顶层 · 基础检查',
          modeTag: '串行',
          status: 'done',
          summaryText: '已完成 2 / 2 · 1.2s',
          expanded: false,
          items: [
            { id: 'c1', name: '双模型交叉审阅', mode: 'AI 审阅', status: 'done', duration: '0.8s' },
            { id: 'c2', name: '代码规范卫生', mode: 'Lint', status: 'done', duration: '0.4s' },
          ],
        },
        {
          id: 'tk1-s2',
          stageLabel: 'Stage 2',
          title: '中层 · 同步 / 交叉评测',
          modeTag: '并行 · 3 项',
          status: 'running',
          summaryText: '进行中 2 / 3',
          expanded: true,
          items: [
            { id: 'c3', name: '黑白盒 · 等价类划分', mode: '传统 · 并行', status: 'done', duration: '14s' },
            { id: 'c4', name: 'HTTP + SQL 落库校验', mode: '集成 · 并行', status: 'done', duration: '22s' },
            { id: 'c5', name: 'RAG 防幻觉 Faithfulness', mode: 'AI · 双模型交叉', status: 'running', duration: '65%' },
          ],
        },
        {
          id: 'tk1-s3',
          stageLabel: 'Stage 3',
          title: '底层 · 汇总输出与报告落盘',
          modeTag: '串行',
          status: 'pending',
          summaryText: '未执行 0 / 1',
          expanded: false,
          items: [
            { id: 'c6', name: '生成企业 PR 缺陷诊断单.md', mode: 'Markdown 落盘', status: 'pending' },
          ],
        },
      ],
      reportMarkdown: RENDERED_TASK_REPORT_MD,
      logs: [
        { ts: '12:41:02', level: 'INFO', stage: 'Stage1', text: 'Mounting worktree order-service@f8c21e9 (read-only)' },
        { ts: '12:41:03', level: 'INFO', stage: 'Stage1', text: 'Dual-model review OK: 0 syntax errs, 2 lock order hints' },
        { ts: '12:41:03', level: 'PASS', stage: 'Stage1', text: 'Code hygiene & dead-code check passed (1.2s)' },
        { ts: '12:41:04', level: 'INFO', stage: 'Stage2', text: 'Launching 3 parallel workers in sandbox-ord-042' },
        { ts: '12:41:18', level: 'PASS', stage: 'Stage2', text: 'Equivalence partition: 42/42 assertions passed' },
        { ts: '12:41:24', level: 'WARN', stage: 'Stage2', text: 'Deadlock detected: account_balance <-> order_ledger' },
        { ts: '12:41:24', level: 'WARN', stage: 'Stage2', text: 'Tx#8841 rolled back after 500ms lock wait timeout' },
        { ts: '12:41:26', level: 'PASS', stage: 'Stage2', text: 'HTTP+SQL consistency finished (2 deadlocks logged)' },
        { ts: '12:41:29', level: 'INFO', stage: 'Stage2', text: 'Candidate DeepSeek-V4 Pro verifying claims (65%)...' },
      ],
    },
    {
      id: 'task-2',
      name: 'v1.2 PR 双模型交叉审阅',
      repoId: 'repo-order',
      repoName: 'order-service',
      branch: 'feat/pay-v2',
      commitSha: '5e74f52',
      driver: '人工',
      status: '已通过',
      progressPct: 100,
      createdAt: Date.now() - 3600_000,
      timeLabel: '1 小时前',
      modelsLabel: 'Claude 3.7 Sonnet × GPT-4o',
      savePath: 'D:\\EvalsWorkspaces\\order-service\\reports\\run-041.md',
      cardStates: ['done', 'done', 'done', 'done'],
      stages: [
        {
          id: 'tk2-s1',
          stageLabel: 'Stage 1',
          title: '顶层 · 基础检查',
          modeTag: '串行',
          status: 'done',
          summaryText: '已完成 2 / 2 · 1.0s',
          expanded: true,
          items: [
            { id: 'k1', name: '双模型交叉审阅', mode: 'AI 审阅', status: 'done', duration: '0.7s' },
            { id: 'k2', name: '代码规范卫生', mode: 'Lint', status: 'done', duration: '0.3s' },
          ],
        },
        {
          id: 'tk2-s2',
          stageLabel: 'Stage 2',
          title: '底层 · 汇总落盘',
          modeTag: '串行',
          status: 'done',
          summaryText: '已完成 2 / 2 · 0.5s',
          expanded: false,
          items: [
            { id: 'k3', name: 'Fact-Check 核验', mode: '事实核验', status: 'done', duration: '0.3s' },
            { id: 'k4', name: '写入验收报告', mode: 'Markdown', status: 'done', duration: '0.2s' },
          ],
        },
      ],
      reportMarkdown: '# v1.2 PR 双模型交叉审阅报告\n\n> 提交：`#5e74f52` · 综合判定：**PASS 通过**\n\n- 全部 42 条超卖边界等价类用例断言通过；\n- 双模型审阅无高危分歧。',
      logs: [
        { ts: '11:30:10', level: 'INFO', stage: 'Stage1', text: 'Checking commit #5e74f52 on order-service' },
        { ts: '11:30:12', level: 'PASS', stage: 'Stage2', text: 'All assertions passed cleanly. Report saved.' },
      ],
    },
    {
      id: 'task-3',
      name: '高并发边界等价类压测',
      repoId: 'repo-order',
      repoName: 'order-service',
      branch: 'main',
      commitSha: 'd12b18e',
      driver: 'Agent',
      status: '异常',
      progressPct: 100,
      createdAt: Date.now() - 86400_000,
      timeLabel: '昨天 18:20',
      modelsLabel: 'DeepSeek-V4 Pro × GLM-5.3',
      savePath: 'D:\\EvalsWorkspaces\\order-service\\reports\\run-039.md',
      cardStates: ['done', 'done', 'pending'],
      stages: [
        {
          id: 'tk3-s1',
          stageLabel: 'Stage 1',
          title: '顶层 · 基础检查',
          modeTag: '串行',
          status: 'done',
          summaryText: '已完成 2 / 2',
          expanded: true,
          items: [
            { id: 'e1', name: 'SQL 索引变更静态扫描', mode: 'Lint', status: 'done', duration: '0.9s' },
            { id: 'e2', name: '连接池压测探针（超时中断）', mode: 'ERR', status: 'pending', duration: 'ERR' },
          ],
        },
      ],
      reportMarkdown: '# 高并发边界压测异常诊断\n\n> 状态：**BLOCK 异常中断**\n\n压测沙箱在 500 并发下触发数据库连接池耗尽（`HikariPool-1 - Connection is not available`）。',
      logs: [
        { ts: '18:20:04', level: 'ERR', stage: 'Stage1', text: 'HikariPool-1 - Connection is not available, request timed out after 3000ms' },
      ],
    },
    {
      id: 'task-4',
      name: '切片策略防幻觉交叉回归',
      repoId: 'repo-rag',
      repoName: 'rag-assistant',
      branch: 'main',
      commitSha: '70f11ec',
      driver: 'Agent',
      status: '运行中',
      progressPct: 40,
      createdAt: Date.now() - 40_000,
      timeLabel: '刚刚',
      modelsLabel: 'Gemini 2.5 Pro × Claude 3.7 Sonnet',
      savePath: 'D:\\EvalsWorkspaces\\reports\\rag-run-012.md',
      cardStates: ['done', 'running', 'pending', 'pending'],
      stages: [
        {
          id: 'tk4-s1',
          stageLabel: 'Stage 1',
          title: '中层 · RAG 检索与防幻觉评测',
          modeTag: '并行 · 2 项',
          status: 'running',
          summaryText: '进行中 1 / 2',
          expanded: true,
          items: [
            { id: 'r1', name: 'RAG 检索召回 Contextual Recall', mode: 'AI 评测引擎', status: 'done', duration: '8.4s' },
            { id: 'r2', name: 'RAG 防幻觉 Faithfulness', mode: '双模型交叉', status: 'running', duration: '40%' },
          ],
        },
      ],
      reportMarkdown: '# 切片策略防幻觉交叉回归（生成中...）\n\n> 当前已完成检索召回评测（Recall = 0.91），正在执行双模型防幻觉交叉打分...',
      logs: [
        { ts: '16:05:11', level: 'PASS', stage: 'Stage1', text: 'Contextual Recall score: 0.912 (threshold >= 0.85)' },
        { ts: '16:05:18', level: 'INFO', stage: 'Stage1', text: 'Evaluating Faithfulness across 50 golden QA pairs...' },
      ],
    },
  ],
  selectedTaskId: 'task-1',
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

  models: [
    { id: 'm-1', name: 'DeepSeek-V4 Pro', provider: 'deepseek', providerLabel: 'DeepSeek', enabled: true },
    { id: 'm-2', name: 'DeepSeek-V4.1-Flash', provider: 'deepseek', providerLabel: 'DeepSeek', enabled: true },
    { id: 'm-3', name: 'GLM-5.3', provider: 'zai', providerLabel: 'Z.AI', enabled: true },
    { id: 'm-4', name: 'Claude 3.7 Sonnet', provider: 'claude', providerLabel: 'Claude', enabled: true },
    { id: 'm-5', name: 'Gemini 2.5 Pro', provider: 'gemini', providerLabel: 'Gemini', enabled: true },
    { id: 'm-6', name: 'Kimi-K2', provider: 'kimi', providerLabel: 'KIMI', enabled: true },
    { id: 'm-7', name: 'MiniMax-M1', provider: 'minimax', providerLabel: 'MiniMax', enabled: true },
    { id: 'm-8', name: 'MiMo-7B-RL', provider: 'mimo', providerLabel: 'MIMO', enabled: true },
    { id: 'm-9', name: 'GPT-4o', provider: 'openai', providerLabel: 'OpenAI', enabled: false },
  ],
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

  archivedGroups: [
    {
      repoId: 'arch-billing',
      repoName: 'legacy-billing',
      wholeRepoArchived: true,
      expanded: true,
      conversations: [
        { id: 'ac-1', title: '旧版账单全量回归测试', archivedDate: '11-18' },
        { id: 'ac-2', title: '对账接口高并发压测', archivedDate: '11-12' },
        { id: 'ac-3', title: '历史分账规则兼容核验', archivedDate: '11-05' },
      ],
    },
    {
      repoId: 'repo-order',
      repoName: 'order-service',
      wholeRepoArchived: false,
      expanded: true,
      conversations: [
        { id: 'ac-4', title: '2025 Q4 支付链路评估', archivedDate: '10-30' },
        { id: 'ac-5', title: '退款幂等逻辑复盘', archivedDate: '10-15' },
        { id: 'ac-6', title: '高并发锁等待性能分析', archivedDate: '10-08' },
      ],
    },
    {
      repoId: 'repo-rag',
      repoName: 'rag-assistant',
      wholeRepoArchived: false,
      expanded: false,
      conversations: [
        { id: 'ac-7', title: '早期 Embedding 维度对比', archivedDate: '09-22' },
        { id: 'ac-8', title: 'Prompt 注入防护初测', archivedDate: '09-14' },
      ],
    },
  ],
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
