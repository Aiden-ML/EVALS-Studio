import React, { useEffect, useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  AlertTriangle,
  BookmarkPlus,
  Check,
  ChevronDown,
  ExternalLink,
  GitBranch,
  Layers,
  PanelRightClose,
  PanelRightOpen,
  Play,
  Plus,
  Search,
  Sparkles,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import { AtomicCapability, useEvalsStore } from '../store/useEvalsStore';
import { ProviderIcon } from './icons/BrandAndPixelIcons';
import { GitHubCommitList } from './shared/GitHubCommitList';
import { PipelineCanvas } from './shared/PipelineCanvas';
import {
  cn,
  MemphisButton,
  MemphisModal,
  PushCollapse,
  SegmentedTabs,
  SPRING_MODAL,
  SPRING_PUSH,
} from './ui/MemphisPrimitives';

export const AutonomousWorkspace: React.FC<{ onToast: (msg: string) => void }> = ({
  onToast,
}) => {
  const autoLayers = useEvalsStore((s) => s.autoLayers);
  const autoActiveTemplateId = useEvalsStore((s) => s.autoActiveTemplateId);
  const autoDirty = useEvalsStore((s) => s.autoDirty);
  const autoFailFast = useEvalsStore((s) => s.autoFailFast);
  const setAutoFailFast = useEvalsStore((s) => s.setAutoFailFast);
  const markAutoClean = useEvalsStore((s) => s.markAutoClean);

  const addCapsToAutoLayer = useEvalsStore((s) => s.addCapsToAutoLayer);
  const addNewAutoLayerWithCaps = useEvalsStore((s) => s.addNewAutoLayerWithCaps);
  const removeCapFromAutoLayer = useEvalsStore((s) => s.removeCapFromAutoLayer);
  const removeAutoLayer = useEvalsStore((s) => s.removeAutoLayer);
  const mergeCapIntoAutoLayer = useEvalsStore((s) => s.mergeCapIntoAutoLayer);
  const extractCapToNewAutoLayer = useEvalsStore((s) => s.extractCapToNewAutoLayer);
  const loadTemplateIntoAuto = useEvalsStore((s) => s.loadTemplateIntoAuto);
  const resetAutoCanvas = useEvalsStore((s) => s.resetAutoCanvas);

  const autoRunConfig = useEvalsStore((s) => s.autoRunConfig);
  const updateAutoRunConfig = useEvalsStore((s) => s.updateAutoRunConfig);
  const startAutonomousEval = useEvalsStore((s) => s.startAutonomousEval);

  const evalTemplates = useEvalsStore((s) => s.evalTemplates);
  const saveEvalTemplate = useEvalsStore((s) => s.saveEvalTemplate);
  const reportTemplates = useEvalsStore((s) => s.reportTemplates);
  const repos = useEvalsStore((s) => s.repos);
  const models = useEvalsStore((s) => s.models);
  const capabilities = useEvalsStore((s) => s.capabilities);
  const openModal = useEvalsStore((s) => s.openModal);

  // Floating UI States
  const [tplDropdownOpen, setTplDropdownOpen] = useState(false);
  const [pendingSwitchTplId, setPendingSwitchTplId] = useState<string | '__BLANK__' | null>(null);
  const [rightDrawerOpen, setRightDrawerOpen] = useState(true);
  const [drawerTab, setDrawerTab] = useState<'config' | 'commits'>('config');

  // Config & Commits filter states
  const [authorFilter, setAuthorFilter] = useState('ALL');
  const [commitQuery, setCommitQuery] = useState('');
  const [addingCandidateOpen, setAddingCandidateOpen] = useState(false);
  const [startingEval, setStartingEval] = useState(false);
  const [runningCapId, setRunningCapId] = useState<string | null>(null);
  const [quickRunResult, setQuickRunResult] = useState<{
    capId: string;
    capName: string;
    status: string;
    durationMs: number;
    summary: string;
    reportPath?: string | null;
    findings: { severity?: string; title?: string; location?: string; detail?: string }[];
  } | null>(null);

  const selectedRepo = repos.find((r) => r.id === autoRunConfig.repoId) || repos[0];
  const enabledModels = models.filter((m) => m.enabled);
  const activeTpl = evalTemplates.find((t) => t.id === autoActiveTemplateId);

  useEffect(() => {
    if (!tplDropdownOpen) return;
    const close = () => setTplDropdownOpen(false);
    window.addEventListener('click', close);
    return () => window.removeEventListener('click', close);
  }, [tplDropdownOpen]);

  const filteredCommits = useMemo(() => {
    const list = selectedRepo?.commits || [];
    return list.filter((c) => {
      if (authorFilter !== 'ALL' && c.author !== authorFilter) return false;
      if (
        commitQuery.trim() &&
        !c.sha.toLowerCase().includes(commitQuery.toLowerCase()) &&
        !c.message.toLowerCase().includes(commitQuery.toLowerCase())
      ) {
        return false;
      }
      return true;
    });
  }, [selectedRepo, authorFilter, commitQuery]);

  const uniqueAuthors = useMemo(
    () => Array.from(new Set((selectedRepo?.commits || []).map((c) => c.author))),
    [selectedRepo]
  );

  const handleRequestSelectTemplate = (target: string | '__BLANK__') => {
    setTplDropdownOpen(false);
    if (target === autoActiveTemplateId) return;
    const isAlreadyBlank =
      autoActiveTemplateId === null &&
      !autoDirty &&
      autoLayers.length === 1 &&
      autoLayers[0].length === 0;
    if (target === '__BLANK__' && isAlreadyBlank) return;

    // Warn user if they edited the canvas before switching templates!
    if (autoDirty) {
      setPendingSwitchTplId(target);
      return;
    }

    applyTemplateSwitch(target);
  };

  const applyTemplateSwitch = (target: string | '__BLANK__') => {
    if (target === '__BLANK__') {
      resetAutoCanvas();
      onToast('已重置为空白单层编排');
    } else {
      loadTemplateIntoAuto(target);
      const tpl = evalTemplates.find((t) => t.id === target);
      if (tpl) onToast(`已载入评测模板「${tpl.name}」`);
    }
    setPendingSwitchTplId(null);
  };

  const handleSaveCurrentAsTemplate = () => {
    const nonEmptyLayers = autoLayers.filter((l) => l.length > 0);
    if (nonEmptyLayers.length === 0) {
      onToast('当前画布暂无评测能力，请先点击 + 添加');
      return;
    }
    const name =
      autoRunConfig.evalName.trim() || `自定义编排模板 ${evalTemplates.length + 1}`;
    const layerMode =
      nonEmptyLayers.length <= 2
        ? '2级'
        : nonEmptyLayers.length === 3
        ? '3级'
        : nonEmptyLayers.length === 4
        ? '4级'
        : '自定义';
    saveEvalTemplate({
      id: `etpl-${Date.now()}`,
      name,
      tags: [`${nonEmptyLayers.length}阶段`, '自主沉淀'],
      desc: '由自主评测画布沉淀',
      enabled: true,
      hierarchyMode: layerMode,
      inheritChatModel: true,
      primaryModel: autoRunConfig.primaryModel,
      candidateModels: [...autoRunConfig.candidateModels],
      evalMode: autoRunConfig.evalMode,
      layers: nonEmptyLayers.map((l) => [...l]),
      boundReportTemplateId: autoRunConfig.boundReportId,
    });
    markAutoClean();
    onToast(`已保存评测模板「${name}」`);
  };

  const handleQuickRunCapability = async (cap: AtomicCapability) => {
    if (runningCapId) return;
    setRunningCapId(cap.id);
    try {
      const res = await api.runCapability(cap.id, {
        repoId: selectedRepo?.id,
        branch: autoRunConfig.branch || selectedRepo?.branches?.[0] || 'main',
        commitSha: autoRunConfig.commitSha || selectedRepo?.commits?.[0]?.sha || '',
        primaryModel: autoRunConfig.primaryModel,
        candidateModels: autoRunConfig.candidateModels,
        evalMode: autoRunConfig.evalMode,
        reportTemplateId: autoRunConfig.boundReportId || 'rtpl-1',
        persistReport: true,
      });
      const r = res.result as {
        status?: string;
        duration_ms?: number;
        durationMs?: number;
        summary?: string;
        findings?: { severity?: string; title?: string; location?: string; detail?: string }[];
      };
      const finalStatus = r.status || 'PASS';
      setQuickRunResult({
        capId: cap.id,
        capName: cap.name,
        status: finalStatus,
        durationMs: r.duration_ms ?? r.durationMs ?? 0,
        summary: r.summary || '已完成原子能力检测',
        reportPath: res.reportPath || null,
        findings: Array.isArray(r.findings) ? r.findings : [],
      });
      onToast(
        `「${cap.name}」试跑完成：${finalStatus}${res.reportPath ? '（报告已落盘）' : ''}`
      );
    } catch (err) {
      onToast(`单能力试跑失败：${err instanceof Error ? err.message : '后端未连接'}`);
    } finally {
      setRunningCapId(null);
    }
  };

  const pendingTplName =
    pendingSwitchTplId === '__BLANK__'
      ? '空白单层编排'
      : evalTemplates.find((t) => t.id === pendingSwitchTplId)?.name || '目标模板';

  return (
    <div className="h-full w-full relative overflow-hidden bg-canvas">
      {/* ==================== FULL-BLEED INFINITE ORCHESTRATION CANVAS ==================== */}
      <PipelineCanvas
        layers={autoLayers}
        capabilities={capabilities}
        reportTemplates={reportTemplates}
        boundReportId={autoRunConfig.boundReportId}
        onChangeBoundReportId={(id) => updateAutoRunConfig({ boundReportId: id })}
        failFast={autoFailFast}
        onToggleFailFast={() => setAutoFailFast(!autoFailFast)}
        onAddCapsToLayer={addCapsToAutoLayer}
        onAddNewLayerWithCaps={addNewAutoLayerWithCaps}
        onRemoveCapFromLayer={removeCapFromAutoLayer}
        onRemoveLayer={removeAutoLayer}
        onMergeCapIntoLayer={mergeCapIntoAutoLayer}
        onExtractCapToNewLayer={extractCapToNewAutoLayer}
        runningCapId={runningCapId}
        onQuickRunCap={handleQuickRunCapability}
        onPreviewReport={() => openModal('templates', 'report')}
        rightOffsetPx={rightDrawerOpen ? 340 : 0}
      />

      {/* ==================== FLOATING TOP-LEFT: TEMPLATE SELECTOR DROPDOWN (NO solid top bar!) ==================== */}
      <div
        className="absolute top-4 left-5 z-20 flex items-center gap-2"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="relative">
          <button
            type="button"
            onClick={() => setTplDropdownOpen((v) => !v)}
            className="h-9 px-3.5 rounded-[10px] bg-white/95 backdrop-blur-sm border border-slate-300 hover:border-ink shadow-sm flex items-center gap-2 text-xs font-bold text-ink transition-colors cursor-pointer"
          >
            <Layers className="w-3.5 h-3.5 text-muted" />
            <span className="max-w-[180px] truncate">
              {activeTpl ? activeTpl.name : '选择评测模板'}
            </span>
            {autoDirty && (
              <span
                title="当前编排有未保存修改"
                className="w-1.5 h-1.5 rounded-full bg-pink shrink-0"
              />
            )}
            <ChevronDown
              className={cn(
                'w-3.5 h-3.5 text-muted transition-transform',
                tplDropdownOpen ? 'rotate-180' : ''
              )}
            />
          </button>

          <AnimatePresence>
            {tplDropdownOpen && (
              <motion.div
                initial={{ opacity: 0, y: 6, scale: 0.96 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: 4, scale: 0.97 }}
                transition={SPRING_MODAL}
                className="absolute top-full mt-1.5 left-0 w-[260px] bg-white border-2 border-ink rounded-[12px] shadow-memphis-lg p-1.5 z-40 space-y-0.5"
              >
                <div className="px-2.5 py-1 flex items-center justify-between text-[10.5px] font-bold text-lightMuted">
                  <span>载入评测模板</span>
                  <button
                    type="button"
                    onClick={() => {
                      setTplDropdownOpen(false);
                      openModal('templates', 'eval');
                    }}
                    className="text-ink hover:underline cursor-pointer"
                  >
                    管理模板
                  </button>
                </div>

                <button
                  type="button"
                  onClick={() => handleRequestSelectTemplate('__BLANK__')}
                  className={cn(
                    'w-full px-2.5 py-2 rounded-[8px] flex items-center justify-between text-xs cursor-pointer transition-colors',
                    autoActiveTemplateId === null
                      ? 'bg-subtle font-bold text-ink'
                      : 'font-medium text-muted hover:text-ink hover:bg-subtle/60'
                  )}
                >
                  <span className="flex items-center gap-2">
                    <Sparkles className="w-3.5 h-3.5" />
                    <span>空白单层编排</span>
                  </span>
                  {autoActiveTemplateId === null && <Check className="w-3.5 h-3.5" />}
                </button>

                <div className="my-1 border-t border-borderLight" />

                <div className="max-h-[240px] overflow-y-auto space-y-0.5">
                  {evalTemplates.map((tpl) => {
                    const selected = tpl.id === autoActiveTemplateId;
                    return (
                      <button
                        key={tpl.id}
                        type="button"
                        onClick={() => handleRequestSelectTemplate(tpl.id)}
                        className={cn(
                          'w-full px-2.5 py-2 rounded-[8px] flex items-center justify-between gap-2 text-left text-xs cursor-pointer transition-colors',
                          selected
                            ? 'bg-yellow-soft font-bold text-ink'
                            : 'font-medium text-ink hover:bg-subtle/70'
                        )}
                      >
                        <div className="min-w-0">
                          <div className="truncate font-bold">{tpl.name}</div>
                          <div className="text-[10px] text-lightMuted">
                            {tpl.layers.length} 阶段 · {tpl.evalMode}
                          </div>
                        </div>
                        {selected && <Check className="w-3.5 h-3.5 shrink-0" />}
                      </button>
                    );
                  })}
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>

      {/* ==================== FLOATING TOP-RIGHT: SAVE TEMPLATE + START EVAL + DRAWER TOGGLE ==================== */}
      <div className="absolute top-4 right-5 z-30 flex items-center gap-2">
        <MemphisButton
          variant="white"
          size="sm"
          pill={false}
          shadow="none"
          onClick={handleSaveCurrentAsTemplate}
          className="h-9 rounded-[10px] border border-slate-300 hover:border-ink bg-white/95 backdrop-blur-sm shadow-sm"
        >
          <BookmarkPlus className="w-3.5 h-3.5" />
          <span>保存模板</span>
        </MemphisButton>

        <MemphisButton
          variant="pink"
          size="sm"
          pill={false}
          disabled={startingEval}
          onClick={async () => {
            const hasAny = autoLayers.some((l) => l.length > 0);
            if (!hasAny) {
              onToast('请至少在画布中添加 1 项评测能力再开始评测');
              return;
            }
            setStartingEval(true);
            try {
              await startAutonomousEval();
              onToast('已启动真实分层编排评测（SSE 实时推流中）');
            } catch (err) {
              onToast(`启动评测失败：${err instanceof Error ? err.message : '后端未连接'}`);
            } finally {
              setStartingEval(false);
            }
          }}
          className="h-9 px-4 rounded-[10px] font-black"
        >
          <Play className="w-3.5 h-3.5 fill-ink" />
          <span>{startingEval ? '启动中...' : '开始评测'}</span>
        </MemphisButton>

        <button
          type="button"
          onClick={() => setRightDrawerOpen((v) => !v)}
          title={rightDrawerOpen ? '收起右侧运行配置浮窗' : '展开右侧运行配置浮窗'}
          className="h-9 px-2.5 rounded-[10px] bg-white/95 backdrop-blur-sm border border-slate-300 hover:border-ink shadow-sm text-ink inline-flex items-center gap-1.5 text-xs font-bold transition-colors cursor-pointer"
        >
          {rightDrawerOpen ? (
            <PanelRightClose className="w-4 h-4" />
          ) : (
            <>
              <PanelRightOpen className="w-4 h-4" />
              <span>运行配置</span>
            </>
          )}
        </button>
      </div>

      {/* ==================== FLOATING COLLAPSIBLE RIGHT CONFIG & COMMITS DRAWER ==================== */}
      <AnimatePresence>
        {rightDrawerOpen && (
          <motion.aside
            initial={{ x: 380, opacity: 0 }}
            animate={{ x: 0, opacity: 1 }}
            exit={{ x: 380, opacity: 0 }}
            transition={SPRING_PUSH}
            className="absolute top-[64px] right-5 bottom-5 w-[348px] z-20 bg-white/95 backdrop-blur-md border-2 border-ink rounded-[16px] shadow-memphis-lg flex flex-col overflow-hidden"
          >
            {/* Drawer Tab Header */}
            <div className="h-[46px] px-3.5 bg-canvas border-b border-borderLight flex items-center justify-between shrink-0">
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={() => setDrawerTab('config')}
                  className={cn(
                    'px-3 py-1 rounded-[8px] text-xs font-bold transition-colors cursor-pointer',
                    drawerTab === 'config'
                      ? 'bg-white border border-ink text-ink shadow-xs'
                      : 'text-muted hover:text-ink'
                  )}
                >
                  运行配置
                </button>
                <button
                  type="button"
                  onClick={() => setDrawerTab('commits')}
                  className={cn(
                    'px-3 py-1 rounded-[8px] text-xs font-bold transition-colors cursor-pointer flex items-center gap-1.5',
                    drawerTab === 'commits'
                      ? 'bg-white border border-ink text-ink shadow-xs'
                      : 'text-muted hover:text-ink'
                  )}
                >
                  <span>提交记录</span>
                  <span className="font-mono text-[10px] text-lightMuted">
                    {filteredCommits.length}
                  </span>
                </button>
              </div>

              {drawerTab === 'commits' && (
                <button
                  type="button"
                  onClick={() => openModal('commits')}
                  className="text-[11px] font-bold text-muted hover:text-ink inline-flex items-center gap-1 cursor-pointer"
                >
                  <ExternalLink className="w-3 h-3" />
                  <span>展开</span>
                </button>
              )}
            </div>

            {/* Tab 1: Run Configuration */}
            {drawerTab === 'config' ? (
              <div className="flex-1 overflow-y-auto p-4 space-y-3.5">
                <div className="space-y-1">
                  <label className="text-[11px] font-bold text-muted">评测任务名称</label>
                  <input
                    value={autoRunConfig.evalName}
                    onChange={(e) => updateAutoRunConfig({ evalName: e.target.value })}
                    placeholder="输入本次评测任务名称..."
                    className="selectable-text w-full h-8.5 px-3 rounded-[8px] bg-canvas border border-slate-300 focus:border-ink text-xs font-bold text-ink outline-none"
                  />
                </div>

                <div className="space-y-1">
                  <label className="text-[11px] font-bold text-muted">主控裁判模型</label>
                  <select
                    value={autoRunConfig.primaryModel}
                    onChange={(e) => updateAutoRunConfig({ primaryModel: e.target.value })}
                    className="w-full h-8.5 px-2.5 rounded-[8px] bg-white border border-slate-300 focus:border-ink text-xs font-bold text-ink outline-none cursor-pointer"
                  >
                    {enabledModels.map((m) => (
                      <option key={m.id} value={m.name}>
                        {m.name}
                      </option>
                    ))}
                  </select>
                </div>

                {/* Candidate Models (n >= 1) */}
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between">
                    <label className="text-[11px] font-bold text-muted">
                      参评交叉模型（{autoRunConfig.candidateModels.length}）
                    </label>
                    <button
                      type="button"
                      onClick={() => setAddingCandidateOpen((v) => !v)}
                      className="text-[11px] font-bold text-ink hover:underline flex items-center gap-0.5 cursor-pointer"
                    >
                      <Plus className="w-3 h-3" /> 添加
                    </button>
                  </div>

                  <div className="flex flex-wrap gap-1.5">
                    {autoRunConfig.candidateModels.map((mName) => {
                      const found = models.find((x) => x.name === mName);
                      return (
                        <span
                          key={mName}
                          className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-teal-soft/80 border border-ink/70 text-[11px] font-bold text-ink"
                        >
                          <ProviderIcon provider={found?.provider || 'deepseek'} size={13} />
                          <span>{mName}</span>
                          {autoRunConfig.candidateModels.length > 1 && (
                            <button
                              type="button"
                              onClick={() =>
                                updateAutoRunConfig({
                                  candidateModels: autoRunConfig.candidateModels.filter(
                                    (c) => c !== mName
                                  ),
                                })
                              }
                              className="hover:text-[#DC2626] cursor-pointer"
                            >
                              <X className="w-3 h-3" />
                            </button>
                          )}
                        </span>
                      );
                    })}
                  </div>

                  <PushCollapse open={addingCandidateOpen}>
                    <div className="p-2 rounded-[10px] bg-canvas border border-slate-300 flex flex-wrap gap-1.5 mt-1">
                      {models
                        .filter((m) => !autoRunConfig.candidateModels.includes(m.name))
                        .map((m) => (
                          <button
                            key={m.id}
                            type="button"
                            onClick={() => {
                              updateAutoRunConfig({
                                candidateModels: [...autoRunConfig.candidateModels, m.name],
                              });
                              setAddingCandidateOpen(false);
                            }}
                            className="inline-flex items-center gap-1 px-2 py-1 rounded-full bg-white border border-slate-300 hover:border-ink text-[11px] font-bold hover:bg-yellow-soft cursor-pointer"
                          >
                            <ProviderIcon provider={m.provider} size={12} />
                            {m.name}
                          </button>
                        ))}
                    </div>
                  </PushCollapse>
                </div>

                {/* Eval Collaboration Mode */}
                <div className="space-y-1">
                  <label className="text-[11px] font-bold text-muted">评测协同方式</label>
                  <SegmentedTabs
                    id="auto-eval-mode"
                    size="sm"
                    activeColor="teal"
                    className="w-full justify-between"
                    value={autoRunConfig.evalMode}
                    onChange={(m) => updateAutoRunConfig({ evalMode: m })}
                    options={[
                      { value: '同步评测', label: '同步评测' },
                      { value: '交叉评测', label: '交叉评测' },
                    ]}
                  />
                </div>

                {/* Repo & Branch */}
                <div className="grid grid-cols-2 gap-2">
                  <div className="space-y-1">
                    <label className="text-[11px] font-bold text-muted">目标仓库</label>
                    <select
                      value={autoRunConfig.repoId}
                      onChange={(e) => {
                        const r = repos.find((x) => x.id === e.target.value);
                        const nextBranch = r?.branches[0] || 'main';
                        const branchCommit = r?.commits.find((c) => c.branch === nextBranch);
                        updateAutoRunConfig({
                          repoId: e.target.value,
                          branch: nextBranch,
                          commitSha: branchCommit?.sha || '',
                        });
                      }}
                      className="w-full h-8.5 px-2 rounded-[8px] bg-white border border-slate-300 text-xs font-bold text-ink outline-none cursor-pointer"
                    >
                      {repos.map((r) => (
                        <option key={r.id} value={r.id}>
                          {r.name}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="space-y-1">
                    <label className="text-[11px] font-bold text-muted">分支</label>
                    <select
                      value={autoRunConfig.branch}
                      onChange={(e) => {
                        const nextBranch = e.target.value;
                        const branchCommit = selectedRepo?.commits.find((c) => c.branch === nextBranch);
                        updateAutoRunConfig({
                          branch: nextBranch,
                          commitSha: branchCommit?.sha || '',
                        });
                      }}
                      className="w-full h-8.5 px-2 rounded-[8px] bg-subtle border border-slate-300 font-mono text-[11px] font-bold text-ink outline-none cursor-pointer"
                    >
                      {(selectedRepo?.branches || ['main']).map((b) => (
                        <option key={b} value={b}>
                          {b}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                {/* Selected Commit Snapshot Quick Card */}
                <div className="p-3 rounded-[11px] bg-canvas border border-slate-200 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <GitBranch className="w-3.5 h-3.5 text-muted shrink-0" />
                    <span className="text-[11px] font-semibold text-muted shrink-0">锁定快照</span>
                    <span className="px-2 py-0.5 rounded bg-yellow-soft border border-ink/50 font-mono text-[11px] font-black text-ink truncate">
                      #{autoRunConfig.commitSha || 'HEAD'}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => setDrawerTab('commits')}
                    className="text-[11px] font-bold text-purple hover:underline cursor-pointer shrink-0"
                  >
                    切换提交
                  </button>
                </div>
              </div>
            ) : (
              /* Tab 2: GitHub Compact Commit Timeline List */
              <div className="flex-1 flex flex-col overflow-hidden">
                <div className="px-3 py-2 border-b border-borderLight bg-white flex items-center gap-1.5 shrink-0">
                  <select
                    value={authorFilter}
                    onChange={(e) => setAuthorFilter(e.target.value)}
                    className="h-7 px-2 rounded-[7px] bg-subtle border border-borderLight text-[11px] font-bold text-ink outline-none cursor-pointer"
                  >
                    <option value="ALL">All users</option>
                    {uniqueAuthors.map((au) => (
                      <option key={au} value={au}>
                        {au}
                      </option>
                    ))}
                  </select>

                  <div className="flex-1 relative">
                    <Search className="w-3.5 h-3.5 text-lightMuted absolute left-2.5 top-1/2 -translate-y-1/2" />
                    <input
                      value={commitQuery}
                      onChange={(e) => setCommitQuery(e.target.value)}
                      placeholder="过滤 SHA / 提交..."
                      className="selectable-text w-full h-7 pl-7 pr-2 rounded-[7px] bg-subtle border border-borderLight text-[11px] text-ink outline-none focus:border-ink"
                    />
                  </div>
                </div>

                <div className="flex-1 overflow-y-auto p-3">
                  <GitHubCommitList
                    commits={filteredCommits}
                    selectedSha={autoRunConfig.commitSha}
                    onSelect={(c) => {
                      updateAutoRunConfig({ commitSha: c.sha, branch: c.branch });
                      onToast(`已切换评测目标快照至 #${c.sha}`);
                    }}
                    compact
                  />
                </div>
              </div>
            )}
          </motion.aside>
        )}
      </AnimatePresence>

      {/* ==================== FLOATING QUICK-RUN RESULT INSPECTOR ==================== */}
      <AnimatePresence>
        {quickRunResult && (
          <motion.div
            initial={{ opacity: 0, y: 16, scale: 0.97 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 12, scale: 0.97 }}
            transition={SPRING_MODAL}
            className={cn(
              'absolute bottom-16 left-5 z-30 w-[440px] max-w-[calc(100vw-400px)] bg-white/95 backdrop-blur-md border-2 border-ink rounded-[14px] shadow-memphis-lg overflow-hidden'
            )}
          >
            <div className="px-3.5 py-2.5 bg-canvas border-b border-borderLight flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 min-w-0">
                <span
                  className={cn(
                    'px-2 py-0.5 rounded-full text-[10px] font-black border shrink-0',
                    quickRunResult.status === 'PASS'
                      ? 'bg-teal-soft border-ink text-ink'
                      : quickRunResult.status === 'WARN'
                      ? 'bg-yellow-soft border-ink text-ink'
                      : 'bg-red-50 border-[#DC2626] text-[#DC2626]'
                  )}
                >
                  {quickRunResult.status}
                </span>
                <span className="text-xs font-black text-ink truncate">
                  {quickRunResult.capName}
                </span>
                <span className="font-mono text-[10.5px] text-lightMuted shrink-0">
                  {quickRunResult.durationMs}ms
                </span>
              </div>
              <button
                type="button"
                onClick={() => setQuickRunResult(null)}
                title="关闭试跑结果"
                className="p-1 rounded-md text-lightMuted hover:text-ink hover:bg-subtle cursor-pointer"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>

            <div className="p-3.5 space-y-2 max-h-[220px] overflow-y-auto text-xs">
              <p className="text-ink font-medium leading-relaxed selectable-text">
                {quickRunResult.summary}
              </p>

              {quickRunResult.findings.length > 0 && (
                <div className="space-y-1.5 pt-1 border-t border-borderLight">
                  <div className="text-[10.5px] font-bold text-muted">
                    发现明细（{quickRunResult.findings.length}）
                  </div>
                  {quickRunResult.findings.slice(0, 4).map((f, idx) => (
                    <div
                      key={idx}
                      className="p-2 rounded-[8px] bg-canvas border border-borderLight text-[11px] space-y-0.5"
                    >
                      <div className="flex items-center gap-1.5 font-bold text-ink">
                        <span className="font-mono text-[10px] px-1.5 py-0.2 rounded bg-yellow-soft border border-ink/40">
                          {f.severity || 'INFO'}
                        </span>
                        <span className="truncate">{f.title || '检测项'}</span>
                      </div>
                      {f.location && (
                        <div className="font-mono text-[10px] text-lightMuted truncate">
                          {f.location}
                        </div>
                      )}
                      {f.detail && (
                        <div className="text-muted line-clamp-2">{f.detail}</div>
                      )}
                    </div>
                  ))}
                </div>
              )}

              {quickRunResult.reportPath && (
                <div className="pt-1.5 border-t border-dashed border-borderLight font-mono text-[10.5px] text-muted truncate selectable-text">
                  报告落盘：{quickRunResult.reportPath}
                </div>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* ==================== SWITCH TEMPLATE UNSAVED CONFIRMATION MODAL ==================== */}
      <MemphisModal
        open={pendingSwitchTplId !== null}
        onClose={() => setPendingSwitchTplId(null)}
        maxWidth="max-w-[440px]"
        heightClass="h-auto"
      >
        <div className="p-6 space-y-4 bg-white">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-[10px] bg-yellow-soft border-2 border-ink flex items-center justify-center text-ink shrink-0">
              <AlertTriangle className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-base font-black text-ink">切换模板将覆盖当前编排</h3>
              <p className="text-xs text-muted mt-0.5">
                即将载入「{pendingTplName}」
              </p>
            </div>
          </div>

          <div className="rounded-[10px] bg-canvas border border-borderLight p-3.5 text-xs text-muted leading-relaxed">
            当前画布中的阶段编排与修改尚未保存，切换模板后<strong className="text-ink">不会保留当前编排内容</strong>。如需保留，请先点击右上角「保存模板」。
          </div>

          <div className="flex justify-end gap-2.5 pt-1">
            <MemphisButton
              variant="white"
              size="sm"
              onClick={() => setPendingSwitchTplId(null)}
            >
              取消
            </MemphisButton>
            <MemphisButton
              variant="pink"
              size="sm"
              onClick={() => pendingSwitchTplId && applyTemplateSwitch(pendingSwitchTplId)}
            >
              确认切换（不保留当前内容）
            </MemphisButton>
          </div>
        </div>
      </MemphisModal>
    </div>
  );
};
