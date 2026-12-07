import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../api/client';
import { useEvalsStore } from '../store/useEvalsStore';

describe('useEvalsStore core workflows & HITL state transitions', () => {
  beforeEach(() => {
    useEvalsStore.setState({
      autoLayers: [['cap-lint'], ['cap-sec']],
      autoDirty: false,
      autoFailFast: true,
      agentRequireApproval: false,
      agentRunsByConv: {},
      activeAgentRunId: null,
      activeAgentConvId: null,
      agentSteeringQueue: [],
      pendingAgentApproval: null,
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('supports autonomous canvas layer merge, extract, and Fail-Fast toggle', () => {
    const store = useEvalsStore.getState();

    // Merge cap-sec from layer 1 into layer 0 -> single parallel layer
    store.mergeCapIntoAutoLayer(1, 'cap-sec', 0);
    expect(useEvalsStore.getState().autoLayers).toEqual([['cap-lint', 'cap-sec']]);
    expect(useEvalsStore.getState().autoDirty).toBe(true);

    // Extract cap-sec back into a new downstream serial layer
    store.extractCapToNewAutoLayer(0, 'cap-sec', 1);
    expect(useEvalsStore.getState().autoLayers).toEqual([['cap-lint'], ['cap-sec']]);

    // Toggle Fail-Fast
    store.setAutoFailFast(false);
    expect(useEvalsStore.getState().autoFailFast).toBe(false);
  });

  it('handles HITL approval toggle, steering queue enqueue/withdraw, and approval resolution', async () => {
    const enqueueSpy = vi.spyOn(api, 'enqueueAgentSteering').mockResolvedValue({
      item: { id: 'q-1', content: 'focus auth', status: 'queued', createdAt: 1 },
      queue: [{ id: 'q-1', content: 'focus auth', status: 'queued', createdAt: 1 }],
    });
    const withdrawSpy = vi.spyOn(api, 'withdrawAgentSteering').mockResolvedValue({
      ok: true,
      queue: [{ id: 'q-1', content: 'focus auth', status: 'cancelled', createdAt: 1 }],
    });
    const resolveSpy = vi.spyOn(api, 'resolveAgentApproval').mockResolvedValue({
      id: 'apr-1',
      status: 'approved',
    });

    const store = useEvalsStore.getState();
    store.toggleAgentRequireApproval();
    expect(useEvalsStore.getState().agentRequireApproval).toBe(true);

    useEvalsStore.setState({
      activeAgentRunId: 'run-42',
      activeAgentConvId: 'conv-1',
      pendingAgentApproval: {
        id: 'apr-1',
        runId: 'run-42',
        actionType: 'run_eval_pipeline',
        title: 'Security Gate',
        summary: '1 stage / 1 cap',
        payload: { layers: [['cap-sca']] },
        createdAt: 1,
        status: 'pending',
      },
    });

    const queued = await useEvalsStore.getState().enqueueAgentSteering('focus auth');
    expect(queued).toBe(true);
    expect(enqueueSpy).toHaveBeenCalledWith('run-42', 'focus auth');
    expect(useEvalsStore.getState().agentSteeringQueue).toHaveLength(1);

    await useEvalsStore.getState().withdrawAgentSteering('q-1');
    expect(withdrawSpy).toHaveBeenCalledWith('run-42', 'q-1');
    expect(useEvalsStore.getState().agentSteeringQueue[0].status).toBe('cancelled');

    await useEvalsStore.getState().resolveAgentApproval('approve', 'LGTM');
    expect(resolveSpy).toHaveBeenCalledWith('run-42', {
      approvalId: 'apr-1',
      decision: 'approve',
      note: 'LGTM',
      editedLayers: undefined,
    });
    expect(useEvalsStore.getState().pendingAgentApproval).toBeNull();
  });

  it('preserves concurrent approval gates across two Agent sessions when switching back and forth', async () => {
    const controllers = new Map<
      string,
      { emit: (ev: string, data: Record<string, unknown>) => void; finish: () => void }
    >();

    vi.spyOn(api, 'streamAgentChat').mockImplementation((payload, onEvent) => {
      return new Promise<void>((resolve) => {
        controllers.set(payload.conversationId, {
          emit: onEvent,
          finish: resolve,
        });
      });
    });

    const resolveSpy = vi.spyOn(api, 'resolveAgentApproval').mockResolvedValue({
      id: 'apr-a',
      status: 'approved',
    });

    useEvalsStore.setState({
      repos: [
        {
          id: 'repo-1',
          name: 'demo',
          type: 'Local Git',
          address: '/tmp/demo',
          branches: ['main'],
          commits: [],
        },
      ],
      conversations: [
        { id: 'conv-a', repoId: 'repo-1', title: 'Session A', updatedAt: '刚刚', messages: [] },
        { id: 'conv-b', repoId: 'repo-1', title: 'Session B', updatedAt: '刚刚', messages: [] },
      ],
      activeConversationId: 'conv-a',
      selectedChatModel: 'deepseek-chat',
      agentRequireApproval: true,
    });

    // 1. Start Session A and enter approval gate
    useEvalsStore.getState().sendAgentMessage('eval A', []);
    await Promise.resolve();
    const ctrlA = controllers.get('conv-a');
    expect(ctrlA).toBeDefined();
    ctrlA!.emit('init', { runId: 'run-a', agentMessageId: 'msg-a' });
    ctrlA!.emit('approval_required', {
      id: 'apr-a',
      runId: 'run-a',
      actionType: 'run_eval_pipeline',
      title: 'Gate A',
      summary: 'Approve A',
      payload: { layers: [['cap-lint']] },
      createdAt: 1,
      status: 'pending',
    });
    expect(useEvalsStore.getState().pendingAgentApproval?.id).toBe('apr-a');

    // 2. Switch to Session B, start it, and enter approval gate B
    useEvalsStore.getState().selectConversation('conv-b');
    expect(useEvalsStore.getState().pendingAgentApproval).toBeNull();
    useEvalsStore.getState().sendAgentMessage('eval B', []);
    await Promise.resolve();
    const ctrlB = controllers.get('conv-b');
    expect(ctrlB).toBeDefined();
    ctrlB!.emit('init', { runId: 'run-b', agentMessageId: 'msg-b' });
    ctrlB!.emit('approval_required', {
      id: 'apr-b',
      runId: 'run-b',
      actionType: 'run_eval_pipeline',
      title: 'Gate B',
      summary: 'Approve B',
      payload: { layers: [['cap-sec']] },
      createdAt: 2,
      status: 'pending',
    });
    expect(useEvalsStore.getState().pendingAgentApproval?.id).toBe('apr-b');

    // 3. Switch back to Session A -> Gate A must still be intact!
    useEvalsStore.getState().selectConversation('conv-a');
    expect(useEvalsStore.getState().activeAgentRunId).toBe('run-a');
    expect(useEvalsStore.getState().pendingAgentApproval?.id).toBe('apr-a');

    // 4. Complete Session B in background -> Gate A must STILL remain intact!
    ctrlB!.emit('done', { assistantMessage: { id: 'msg-b', role: 'agent', content: 'done B' } });
    ctrlB!.finish();
    await Promise.resolve();
    expect(useEvalsStore.getState().agentRunsByConv['conv-b']).toBeUndefined();
    expect(useEvalsStore.getState().pendingAgentApproval?.id).toBe('apr-a');

    // 5. Approve Session A successfully
    await useEvalsStore.getState().resolveAgentApproval('approve', 'approved A');
    expect(resolveSpy).toHaveBeenCalledWith('run-a', {
      approvalId: 'apr-a',
      decision: 'approve',
      note: 'approved A',
      editedLayers: undefined,
    });
    expect(useEvalsStore.getState().pendingAgentApproval).toBeNull();

    ctrlA!.emit('done', { assistantMessage: { id: 'msg-a', role: 'agent', content: 'done A' } });
    ctrlA!.finish();
    await Promise.resolve();
    expect(useEvalsStore.getState().agentRunsByConv['conv-a']).toBeUndefined();
  });
});
