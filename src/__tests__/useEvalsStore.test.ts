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
});
