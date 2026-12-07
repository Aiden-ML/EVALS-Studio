import { afterEach, describe, expect, it, vi } from 'vitest';
import { api } from '../api/client';

describe('API client & SSE streaming protocol', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it('attaches X-API-Key header and SSE query token when evals_api_token is stored', async () => {
    const store = new Map<string, string>([['evals_api_token', 'secret-token-xyz']]);
    vi.stubGlobal('window', {
      localStorage: {
        getItem: (k: string) => store.get(k) ?? null,
      },
    });

    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => [],
    });
    vi.stubGlobal('fetch', fetchMock);

    await api.listTasks();

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [, init] = fetchMock.mock.calls[0];
    expect((init.headers as Record<string, string>)['X-API-Key']).toBe('secret-token-xyz');
    expect(api.getTaskStreamUrl('task-1')).toBe('/api/tasks/task-1/stream?token=secret-token-xyz');
  });

  it('parses chunked multi-frame Agent SSE streams including HITL queue & approval events', async () => {
    const encoder = new TextEncoder();
    const chunks = [
      'event: init\ndata: {"runId":"run-1","agentMessageId":"a-1","routeMode":"autonomous_loop"}\n\n',
      'event: approval_required\ndata: {"id":"apr-1","runId":"run-1","title":"Approval"}\n\n',
      'event: queue_updated\ndata: {"runId":"run-1","queue":[{"id":"q-1","content":"focus auth","status":"queued"}]}\n\n',
      'event: content_delta\ndata: {"delta":"All checks "}\n\nevent: content_delta\ndata: {"delta":"passed."}\n\n',
      'event: done\ndata: {"runId":"run-1","assistantMessage":{"id":"a-1","role":"agent","content":"All checks passed."}}\n\n',
    ];
    let idx = 0;
    const mockBody = {
      getReader: () => ({
        read: async () => {
          if (idx >= chunks.length) return { value: undefined, done: true };
          const val = encoder.encode(chunks[idx++]);
          return { value: val, done: false };
        },
      }),
    };

    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        body: mockBody,
      })
    );

    const received: Array<{ ev: string; data: Record<string, unknown> }> = [];
    await api.streamAgentChat(
      { conversationId: 'conv-1', message: 'check repo', requireApproval: true },
      (ev, data) => received.push({ ev, data })
    );

    expect(received.map((r) => r.ev)).toEqual([
      'init',
      'approval_required',
      'queue_updated',
      'content_delta',
      'content_delta',
      'done',
    ]);
    expect(received[0].data.runId).toBe('run-1');
    expect(received[1].data.id).toBe('apr-1');
  });

  it('surfaces backend HTTP error detail cleanly on non-2xx responses', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        status: 401,
        json: async () => ({ detail: '未授权访问：缺少或无效的 API Token' }),
      })
    );

    await expect(api.listCapabilities()).rejects.toThrow('未授权访问');
  });
});
