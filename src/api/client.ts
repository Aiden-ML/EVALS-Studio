import type {
  ArchivedProjectGroup,
  AtomicCapability,
  AttachmentItem,
  Conversation,
  EvalTemplate,
  ModelConfig,
  RepoItem,
  ReportTemplate,
  TaskRecord,
} from '../store/useEvalsStore';

export interface SkillItem {
  id: string;
  name: string;
  desc: string;
  path?: string | null;
}

export interface BootstrapPayload {
  defaultReportDir: string;
  repos: RepoItem[];
  conversations: Conversation[];
  evalTemplates: EvalTemplate[];
  reportTemplates: ReportTemplate[];
  models: ModelConfig[];
  tasks: TaskRecord[];
  archivedGroups: ArchivedProjectGroup[];
  skills: SkillItem[];
  capabilities?: AtomicCapability[];
}

export interface ModelFetchResult {
  models: string[];
  resolvedBaseUrl: string;
  source: 'remote' | 'fallback';
  message: string;
}

export interface ModelTestResult {
  ok: boolean;
  latencyMs: number;
  model: string;
  replyPreview: string;
  error: string | null;
}

export interface RepoMutationResult {
  repo: RepoItem;
  conversation?: Conversation;
  warning?: string | null;
}

function getOptionalApiToken(): string {
  try {
    const ls = typeof window !== 'undefined' ? window.localStorage.getItem('evals_api_token') : '';
    if (ls && ls.trim()) return ls.trim();
  } catch {
    // ignore storage restrictions
  }
  const envToken = (import.meta as unknown as { env?: Record<string, string | undefined> }).env
    ?.VITE_EVALS_API_TOKEN;
  return (envToken || '').trim();
}

function getAuthHeaders(): Record<string, string> {
  const token = getOptionalApiToken();
  return token ? { 'X-API-Key': token } : {};
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(url, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...getAuthHeaders(),
      ...(init?.headers || {}),
    },
  });
  if (!resp.ok) {
    let detail = `HTTP ${resp.status}`;
    try {
      const errBody = await resp.json();
      detail = errBody.detail || JSON.stringify(errBody);
    } catch {
      detail = await resp.text().catch(() => detail);
    }
    throw new Error(detail);
  }
  return resp.json() as Promise<T>;
}

export const api = {
  getBootstrap: () => requestJson<BootstrapPayload>('/api/bootstrap'),

  listCapabilities: () => requestJson<AtomicCapability[]>('/api/capabilities'),

  runCapability: (capId: string, payload: Record<string, unknown>) =>
    requestJson<{
      result: Record<string, unknown>;
      reportMarkdown?: string | null;
      reportPath?: string | null;
    }>(`/api/capabilities/${encodeURIComponent(capId)}/run`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  updateDefaultReportDir: (defaultReportDir: string) =>
    requestJson<{ defaultReportDir: string }>('/api/settings', {
      method: 'PATCH',
      body: JSON.stringify({ defaultReportDir }),
    }),

  // Repos
  createRepo: (payload: {
    name: string;
    type: 'Local Git' | 'GitHub Remote';
    address: string;
    customReportDir?: string;
  }) =>
    requestJson<RepoMutationResult>('/api/repos', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  updateRepo: (
    repoId: string,
    patch: { name?: string; address?: string; customReportDir?: string; pinned?: boolean }
  ) =>
    requestJson<RepoMutationResult>(`/api/repos/${encodeURIComponent(repoId)}`, {
      method: 'PATCH',
      body: JSON.stringify(patch),
    }),

  syncRepo: (repoId: string) =>
    requestJson<RepoMutationResult>(`/api/repos/${encodeURIComponent(repoId)}/sync`, {
      method: 'POST',
    }),

  reorderRepos: (orderedIds: string[]) =>
    requestJson<{ ok: boolean }>('/api/repos/reorder', {
      method: 'PATCH',
      body: JSON.stringify({ orderedIds }),
    }),

  archiveRepo: (repoId: string) =>
    requestJson<{ ok: boolean }>(`/api/repos/${encodeURIComponent(repoId)}/archive`, {
      method: 'POST',
    }),

  deleteRepo: (repoId: string) =>
    requestJson<{ ok: boolean }>(`/api/repos/${encodeURIComponent(repoId)}`, {
      method: 'DELETE',
    }),

  // Models
  fetchRemoteModels: (payload: { provider: string; apiKey: string; baseUrl?: string }) =>
    requestJson<ModelFetchResult>('/api/models/fetch', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  addModelsBatch: (
    items: Array<{
      name: string;
      provider: string;
      providerLabel: string;
      enabled: boolean;
      baseUrl?: string;
      apiKey?: string;
      extraConfig?: Record<string, unknown>;
    }>
  ) =>
    requestJson<ModelConfig[]>('/api/models/batch', {
      method: 'POST',
      body: JSON.stringify({ items }),
    }),

  toggleModel: (modelId: string) =>
    requestJson<ModelConfig>(`/api/models/${encodeURIComponent(modelId)}/toggle`, {
      method: 'PATCH',
    }),

  testModel: (modelId: string) =>
    requestJson<ModelTestResult>(`/api/models/${encodeURIComponent(modelId)}/test`, {
      method: 'POST',
    }),

  deleteModel: (modelId: string) =>
    requestJson<{ ok: boolean }>(`/api/models/${encodeURIComponent(modelId)}`, {
      method: 'DELETE',
    }),

  // Templates
  saveEvalTemplate: (tpl: EvalTemplate) =>
    requestJson<EvalTemplate>(`/api/templates/eval/${encodeURIComponent(tpl.id)}`, {
      method: 'PUT',
      body: JSON.stringify(tpl),
    }),

  toggleEvalTemplate: (id: string) =>
    requestJson<EvalTemplate>(`/api/templates/eval/${encodeURIComponent(id)}/toggle`, {
      method: 'PATCH',
    }),

  deleteEvalTemplate: (id: string) =>
    requestJson<{ ok: boolean }>(`/api/templates/eval/${encodeURIComponent(id)}`, {
      method: 'DELETE',
    }),

  saveReportTemplate: (tpl: ReportTemplate) =>
    requestJson<ReportTemplate>(`/api/templates/report/${encodeURIComponent(tpl.id)}`, {
      method: 'PUT',
      body: JSON.stringify(tpl),
    }),

  toggleReportTemplate: (id: string) =>
    requestJson<ReportTemplate>(`/api/templates/report/${encodeURIComponent(id)}/toggle`, {
      method: 'PATCH',
    }),

  deleteReportTemplate: (id: string) =>
    requestJson<{ ok: boolean }>(`/api/templates/report/${encodeURIComponent(id)}`, {
      method: 'DELETE',
    }),

  // Conversations & Attachments
  createConversation: (repoId: string, title = '新建评测对话') =>
    requestJson<Conversation>('/api/conversations', {
      method: 'POST',
      body: JSON.stringify({ repoId, title }),
    }),

  updateConversation: (convId: string, patch: { title?: string; pinned?: boolean }) =>
    requestJson<Conversation>(`/api/conversations/${encodeURIComponent(convId)}`, {
      method: 'PATCH',
      body: JSON.stringify(patch),
    }),

  archiveConversation: (convId: string) =>
    requestJson<{ ok: boolean }>(`/api/conversations/${encodeURIComponent(convId)}/archive`, {
      method: 'POST',
    }),

  deleteConversation: (convId: string) =>
    requestJson<{ ok: boolean }>(`/api/conversations/${encodeURIComponent(convId)}`, {
      method: 'DELETE',
    }),

  uploadAttachment: async (repoId: string, file: File): Promise<AttachmentItem> => {
    const form = new FormData();
    form.append('repoId', repoId);
    form.append('file', file);
    const resp = await fetch('/api/attachments', {
      method: 'POST',
      headers: getAuthHeaders(),
      body: form,
    });
    if (!resp.ok) {
      throw new Error(`上传失败 (HTTP ${resp.status})`);
    }
    return resp.json() as Promise<AttachmentItem>;
  },

  // Orchestrated Tasks & Live SSE
  listTasks: () => requestJson<TaskRecord[]>('/api/tasks'),

  getTask: (taskId: string) =>
    requestJson<TaskRecord>(`/api/tasks/${encodeURIComponent(taskId)}`),

  startTask: (payload: {
    name: string;
    layers: string[][];
    repoId?: string;
    branch?: string;
    commitSha?: string;
    driver?: 'Agent' | '人工';
    primaryModel?: string;
    candidateModels?: string[];
    evalMode?: '同步评测' | '交叉评测';
    reportTemplateId?: string;
    failFast?: boolean;
    requirementsText?: string;
    attachmentIds?: string[];
    extraParams?: Record<string, unknown>;
  }) =>
    requestJson<TaskRecord>('/api/tasks/run', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  cancelTask: (taskId: string) =>
    requestJson<TaskRecord>(`/api/tasks/${encodeURIComponent(taskId)}/cancel`, {
      method: 'POST',
    }),

  resumeTask: (taskId: string) =>
    requestJson<TaskRecord>(`/api/tasks/${encodeURIComponent(taskId)}/resume`, {
      method: 'POST',
    }),

  deleteTask: (taskId: string) =>
    requestJson<{ ok: boolean }>(`/api/tasks/${encodeURIComponent(taskId)}`, {
      method: 'DELETE',
    }),

  getTaskStreamUrl: (taskId: string) => {
    const base = `/api/tasks/${encodeURIComponent(taskId)}/stream`;
    const token = getOptionalApiToken();
    return token ? `${base}?token=${encodeURIComponent(token)}` : base;
  },

  // Agent Chat Real SSE Stream
  streamAgentChat: async (
    payload: {
      conversationId: string;
      repoId?: string;
      message: string;
      modelName?: string;
      attachmentIds?: string[];
      attachmentsMeta?: AttachmentItem[];
      branch?: string;
      commitSha?: string;
      requireApproval?: boolean;
    },
    onEvent: (event: string, data: Record<string, unknown>) => void,
    signal?: AbortSignal
  ): Promise<void> => {
    const resp = await fetch('/api/agent/chat/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
      body: JSON.stringify(payload),
      signal,
    });
    if (!resp.ok || !resp.body) {
      let detail = `HTTP ${resp.status}`;
      try {
        const errBody = await resp.json();
        detail = errBody.detail || detail;
      } catch {
        // keep default detail
      }
      throw new Error(detail);
    }

    const reader = resp.body.getReader();
    const decoder = new TextDecoder('utf-8');
    let buffer = '';

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const frames = buffer.split('\n\n');
      buffer = frames.pop() || '';
      for (const frame of frames) {
        if (!frame.trim() || frame.startsWith(':')) continue;
        let evName = 'message';
        const dataLines: string[] = [];
        for (const line of frame.split('\n')) {
          if (line.startsWith('event:')) {
            evName = line.slice(6).trim();
          } else if (line.startsWith('data:')) {
            dataLines.push(line.slice(5).trim());
          }
        }
        if (dataLines.length > 0) {
          try {
            const parsed = JSON.parse(dataLines.join('\n')) as Record<string, unknown>;
            onEvent(evName, parsed);
          } catch {
            // ignore malformed frame
          }
        }
      }
    }
  },

  // Agent HITL Steering Queue & Approval Gate
  enqueueAgentSteering: (runId: string, message: string) =>
    requestJson<{ item: Record<string, unknown>; queue: Record<string, unknown>[] }>(
      `/api/agent/runs/${encodeURIComponent(runId)}/queue`,
      {
        method: 'POST',
        body: JSON.stringify({ message }),
      }
    ),

  withdrawAgentSteering: (runId: string, itemId: string) =>
    requestJson<{ ok: boolean; queue: Record<string, unknown>[] }>(
      `/api/agent/runs/${encodeURIComponent(runId)}/queue/${encodeURIComponent(itemId)}`,
      {
        method: 'DELETE',
      }
    ),

  resolveAgentApproval: (
    runId: string,
    payload: {
      approvalId: string;
      decision: 'approve' | 'reject';
      note?: string;
      editedLayers?: string[][];
    }
  ) =>
    requestJson<Record<string, unknown>>(
      `/api/agent/runs/${encodeURIComponent(runId)}/approval`,
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    ),

  cancelAgentRun: (runId: string) =>
    requestJson<{ ok: boolean; runId: string }>(
      `/api/agent/runs/${encodeURIComponent(runId)}/cancel`,
      {
        method: 'POST',
      }
    ),

  // Archive
  restoreArchivedRepo: (repoId: string) =>
    requestJson<{ ok: boolean }>(`/api/archive/repos/${encodeURIComponent(repoId)}/restore`, {
      method: 'POST',
    }),

  deleteArchivedRepo: (repoId: string) =>
    requestJson<{ ok: boolean }>(`/api/archive/repos/${encodeURIComponent(repoId)}`, {
      method: 'DELETE',
    }),

  restoreArchivedChat: (chatId: string) =>
    requestJson<{ ok: boolean }>(`/api/archive/chats/${encodeURIComponent(chatId)}/restore`, {
      method: 'POST',
    }),

  deleteArchivedChat: (chatId: string) =>
    requestJson<{ ok: boolean }>(`/api/archive/chats/${encodeURIComponent(chatId)}`, {
      method: 'DELETE',
    }),
};
