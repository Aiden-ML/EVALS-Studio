import React, { useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Panel, PanelGroup } from 'react-resizable-panels';
import {
  ArrowDown,
  BookmarkPlus,
  ChevronDown,
  ChevronRight,
  ExternalLink,
  FileText,
  GitBranch,
  Play,
  Plus,
  Search,
  Sparkles,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import {
  AtomicCapability,
  useEvalsStore,
} from '../store/useEvalsStore';
import { PixelDragGrip, PixelSpinner, ProviderIcon } from './icons/BrandAndPixelIcons';
import { CapabilityMiniIcon, GitHubCommitList } from './shared/GitHubCommitList';
import {
  cn,
  MemphisButton,
  PixelResizeHandle,
  PushCollapse,
  SegmentedTabs,
  SPRING_DAMPED,
} from './ui/MemphisPrimitives';

const CATEGORIES: AtomicCapability['category'][] = [
  '基础检查与审阅',
  '黑白盒与传统集成',
  'AI 能力评测',
];

export const AutonomousWorkspace: React.FC<{ onToast: (msg: string) => void }> = ({
  onToast,
}) => {
  const autoHierarchyMode = useEvalsStore((s) => s.autoHierarchyMode);
  const setAutoHierarchyMode = useEvalsStore((s) => s.setAutoHierarchyMode);
  const autoLayers = useEvalsStore((s) => s.autoLayers);
  const addCapToAutoLayer = useEvalsStore((s) => s.addCapToAutoLayer);
  const removeCapFromAutoLayer = useEvalsStore((s) => s.removeCapFromAutoLayer);
  const loadTemplateIntoAuto = useEvalsStore((s) => s.loadTemplateIntoAuto);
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

  const [expandedCats, setExpandedCats] = useState<Record<string, boolean>>({
    基础检查与审阅: true,
    黑白盒与传统集成: true,
    'AI 能力评测': true,
  });
  const [dragOverLayer, setDragOverLayer] = useState<number | null>(null);
  const [authorFilter, setAuthorFilter] = useState('ALL');
  const [commitQuery, setCommitQuery] = useState('');
  const [addingCandidateOpen, setAddingCandidateOpen] = useState(false);
  const [runningCapId, setRunningCapId] = useState<string | null>(null);
  const [lastCapRun, setLastCapRun] = useState<{
    capId: string;
    name: string;
    status: string;
    durationMs: number;
    summary: string;
    reportPath?: string | null;
  } | null>(null);

  const selectedRepo = repos.find((r) => r.id === autoRunConfig.repoId) || repos[0];
  const enabledModels = models.filter((m) => m.enabled);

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
        evalMode: '交叉评测',
        reportTemplateId: autoRunConfig.boundReportId || 'rtpl-1',
        persistReport: true,
      });
      const r = res.result as {
        status?: string;
        duration_ms?: number;
        summary?: string;
      };
      setLastCapRun({
        capId: cap.id,
        name: cap.name,
        status: r.status || 'PASS',
        durationMs: Number(r.duration_ms || 0),
        summary: r.summary || '执行完成',
        reportPath: res.reportPath,
      });
      onToast(`「${cap.name}」执行完成：${r.status || 'PASS'}（报告已落盘）`);
    } catch (err) {
      onToast(`单能力试跑失败：${err instanceof Error ? err.message : '后端异常'}`);
    } finally {
      setRunningCapId(null);
    }
  };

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

  const handleSaveCurrentAsTemplate = () => {
    const name = autoRunConfig.evalName.trim() || `自定义编排模板 ${evalTemplates.length + 1}`;
    saveEvalTemplate({
      id: `etpl-${Date.now()}`,
      name,
      tags: [autoHierarchyMode, '自主沉淀'],
      desc: '由自主评测工作台一键沉淀',
      enabled: true,
      hierarchyMode: autoHierarchyMode,
      inheritChatModel: true,
      primaryModel: autoRunConfig.primaryModel,
      candidateModels: [...autoRunConfig.candidateModels],
      evalMode: '交叉评测',
      layers: autoLayers.map((l) => [...l]),
      boundReportTemplateId: autoRunConfig.boundReportId,
    });
    onToast(`已另存为评测模板「${name}」`);
  };

  const getLayerLabel = (idx: number, total: number) => {
    if (idx === 0) return { tag: 'Layer 1 · 顶层', title: '基础检查与静态审阅（串行准入）' };
    if (idx === total - 1 && total >= 3)
      return { tag: `Layer ${idx + 1} · 底层`, title: '事实核验与汇总诊断输出' };
    return { tag: `Layer ${idx + 1} · 中层`, title: '独立沙箱同步 / 双模型交叉并行层' };
  };

  return (
    <div className="h-full w-full overflow-hidden">
      <PanelGroup direction="horizontal" autoSaveId="evals-auto-h" className="h-full w-full">
        {/* ==================== LEFT COLUMN: ATOMIC CAPABILITIES + SAVED TEMPLATES ==================== */}
        <Panel defaultSize={21} minSize={16} maxSize={30} className="bg-white h-full">
          <PanelGroup direction="vertical" autoSaveId="evals-auto-left-v" className="h-full">
            {/* Upper: Categorized Atomic Capabilities (Expanded by default!) */}
            <Panel defaultSize={64} minSize={35} className="flex flex-col overflow-hidden">
              <div className="h-[44px] px-3.5 border-b border-borderLight flex items-center justify-between shrink-0 bg-canvas">
                <span className="text-xs font-black text-ink">原子能力库</span>
                <span className="text-[10.5px] font-semibold text-lightMuted">
                  拖拽或点击加入画布
                </span>
              </div>

              <div className="flex-1 overflow-y-auto p-3 space-y-3">
                {CATEGORIES.map((cat) => {
                  const isOpen = expandedCats[cat] ?? true;
                  const items = capabilities.filter((c) => c.category === cat);
                  return (
                    <div key={cat} className="space-y-1.5">
                      <button
                        type="button"
                        onClick={() =>
                          setExpandedCats((prev) => ({ ...prev, [cat]: !isOpen }))
                        }
                        className="w-full flex items-center justify-between text-[11px] font-black text-muted hover:text-ink cursor-pointer px-1"
                      >
                        <span className="flex items-center gap-1">
                          {isOpen ? (
                            <ChevronDown className="w-3.5 h-3.5" />
                          ) : (
                            <ChevronRight className="w-3.5 h-3.5" />
                          )}
                          {cat}
                        </span>
                        <span className="font-mono text-[10px] text-lightMuted">
                          {items.length}
                        </span>
                      </button>

                      <PushCollapse open={isOpen}>
                        <div className="space-y-1.5 pt-0.5">
                          {items.map((cap) => (
                            <motion.div
                              key={cap.id}
                              draggable
                              onDragStart={(e) => {
                                (e as unknown as React.DragEvent).dataTransfer.setData(
                                  'text/evals-cap',
                                  cap.id
                                );
                              }}
                              onClick={() => {
                                const targetLayer =
                                  cap.category === '基础检查与审阅'
                                    ? 0
                                    : Math.min(1, autoLayers.length - 1);
                                addCapToAutoLayer(targetLayer, cap.id);
                                onToast(`已将「${cap.name}」加入第 ${targetLayer + 1} 层`);
                              }}
                              whileHover={{ x: 2, boxShadow: '2px 2px 0px #0F172A' }}
                              whileTap={{ scale: 0.98 }}
                              transition={SPRING_DAMPED}
                              className="p-2 rounded-[10px] bg-white border-[1.5px] border-ink flex items-center justify-between gap-2 cursor-grab active:cursor-grabbing select-none"
                            >
                              <div className="flex items-center gap-2 min-w-0">
                                <CapabilityMiniIcon kind={cap.iconKind} dotColor={cap.dotColor} />
                                <div className="min-w-0">
                                  <div className="text-xs font-bold text-ink truncate">
                                    {cap.name}
                                  </div>
                                  <div className="text-[10px] font-semibold text-lightMuted">
                                    {cap.tag}
                                  </div>
                                </div>
                              </div>
                              <div className="flex items-center gap-1 shrink-0">
                                <button
                                  type="button"
                                  title={`立即试跑「${cap.name}」`}
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    void handleQuickRunCapability(cap);
                                  }}
                                  className="w-6 h-6 rounded-[6px] border border-transparent hover:border-ink hover:bg-yellow-soft flex items-center justify-center text-muted hover:text-ink transition-colors cursor-pointer"
                                >
                                  {runningCapId === cap.id ? (
                                    <PixelSpinner size={12} />
                                  ) : (
                                    <Play className="w-3 h-3" />
                                  )}
                                </button>
                                <PixelDragGrip className="text-lightMuted shrink-0" />
                              </div>
                            </motion.div>
                          ))}
                        </div>
                      </PushCollapse>
                    </div>
                  );
                })}

                {lastCapRun && (
                  <div className="p-2.5 rounded-[10px] bg-canvas border-[1.5px] border-ink space-y-1 text-[11px]">
                    <div className="flex items-center justify-between gap-1">
                      <span className="font-black text-ink truncate">
                        试跑：{lastCapRun.name}
                      </span>
                      <div className="flex items-center gap-1 shrink-0">
                        <span
                          className={cn(
                            'px-1.5 py-0.5 rounded-full text-[9.5px] font-black border border-ink',
                            lastCapRun.status === 'PASS'
                              ? 'bg-teal-soft text-ink'
                              : lastCapRun.status === 'BLOCK' || lastCapRun.status === 'ERROR'
                              ? 'bg-pink-soft text-ink'
                              : 'bg-yellow-soft text-ink'
                          )}
                        >
                          {lastCapRun.status}
                        </span>
                        <button
                          type="button"
                          onClick={() => setLastCapRun(null)}
                          className="text-muted hover:text-ink cursor-pointer"
                        >
                          <X className="w-3 h-3" />
                        </button>
                      </div>
                    </div>
                    <p className="text-[10.5px] text-muted leading-snug line-clamp-3">
                      {lastCapRun.summary}
                    </p>
                    <div className="text-[9.5px] font-mono text-lightMuted truncate">
                      耗时 {lastCapRun.durationMs}ms
                      {lastCapRun.reportPath ? ` · 已落盘 ${lastCapRun.reportPath}` : ''}
                    </div>
                  </div>
                )}
              </div>
            </Panel>

            <PixelResizeHandle direction="vertical" />

            {/* Lower: Saved Templates (Drag or Click to Load Whole Flow!) */}
            <Panel defaultSize={36} minSize={20} className="flex flex-col overflow-hidden bg-canvas/50">
              <div className="h-[40px] px-3.5 border-b border-borderLight flex items-center justify-between shrink-0 bg-canvas">
                <span className="text-xs font-black text-ink">已有评测模板</span>
                <button
                  type="button"
                  onClick={() => openModal('templates', 'eval')}
                  className="text-[11px] font-bold text-purple hover:underline cursor-pointer"
                >
                  管理全部
                </button>
              </div>

              <div className="flex-1 overflow-y-auto p-3 space-y-2">
                {evalTemplates.map((tpl) => (
                  <motion.div
                    key={tpl.id}
                    draggable
                    onDragStart={(e) => {
                      (e as unknown as React.DragEvent).dataTransfer.setData(
                        'text/evals-tpl',
                        tpl.id
                      );
                    }}
                    onClick={() => {
                      loadTemplateIntoAuto(tpl.id);
                      onToast(`已载入模板「${tpl.name}」的完整层级与模型配置`);
                    }}
                    whileHover={{ x: 2, boxShadow: '2px 2px 0px #0F172A' }}
                    whileTap={{ scale: 0.98 }}
                    transition={SPRING_DAMPED}
                    className="px-3 py-2 rounded-[10px] bg-white border-[1.5px] border-ink flex items-center justify-between gap-2 cursor-pointer"
                  >
                    <div className="min-w-0">
                      <div className="text-xs font-bold text-ink truncate">{tpl.name}</div>
                      <div className="text-[10px] text-lightMuted flex items-center gap-1.5 mt-0.5">
                        <span className="px-1.5 py-0 rounded bg-yellow-soft border border-ink/40 font-bold text-ink">
                          {tpl.hierarchyMode}
                        </span>
                        <span>{tpl.evalMode}</span>
                      </div>
                    </div>
                    <Sparkles className="w-3.5 h-3.5 text-muted shrink-0" />
                  </motion.div>
                ))}
              </div>
            </Panel>
          </PanelGroup>
        </Panel>

        <PixelResizeHandle direction="horizontal" />

        {/* ==================== CENTER COLUMN: DYNAMIC DASHED ORCHESTRATION CANVAS ==================== */}
        <Panel defaultSize={49} minSize={34} className="h-full flex flex-col bg-pixel-grid">
          {/* Sub-Header Bar: Hierarchy Mode Segmented Tabs + Save as Template */}
          <div className="h-[56px] px-5 bg-white border-b-2 border-ink flex items-center justify-between gap-3 shrink-0">
            <div className="flex items-center gap-2.5">
              <span className="text-xs font-black text-ink">层级模式：</span>
              <SegmentedTabs
                id="auto-hierarchy"
                size="sm"
                activeColor="yellow"
                value={autoHierarchyMode}
                onChange={(m) => setAutoHierarchyMode(m)}
                options={[
                  { value: '2级', label: '轻量 · 2级' },
                  { value: '3级', label: '标准 · 3级' },
                  { value: '4级', label: '深度 · 4级' },
                  { value: '自定义', label: '自定义' },
                ]}
              />
            </div>

            <MemphisButton
              variant="white"
              size="sm"
              onClick={handleSaveCurrentAsTemplate}
            >
              <BookmarkPlus className="w-3.5 h-3.5" />
              <span>另存为模板</span>
            </MemphisButton>
          </div>

          {/* Lightweight Dynamic Dashed Drop Zones (NO heavy solid outer Stage containers!) */}
          <div className="flex-1 overflow-y-auto p-6">
            <div className="max-w-[660px] mx-auto space-y-3">
              {autoLayers.map((layerCapIds, layerIdx) => {
                const meta = getLayerLabel(layerIdx, autoLayers.length);
                const isOver = dragOverLayer === layerIdx;

                return (
                  <React.Fragment key={layerIdx}>
                    <motion.div
                      layout
                      onDragOver={(e) => {
                        e.preventDefault();
                        setDragOverLayer(layerIdx);
                      }}
                      onDragLeave={() => setDragOverLayer(null)}
                      onDrop={(e) => {
                        e.preventDefault();
                        setDragOverLayer(null);
                        const tplId = e.dataTransfer.getData('text/evals-tpl');
                        if (tplId) {
                          loadTemplateIntoAuto(tplId);
                          onToast('已通过拖拽载入整套评测模板');
                          return;
                        }
                        const capId = e.dataTransfer.getData('text/evals-cap');
                        if (capId) {
                          addCapToAutoLayer(layerIdx, capId);
                        }
                      }}
                      className={cn(
                        'rounded-[16px] border-2 border-dashed p-4 transition-all',
                        isOver
                          ? 'border-ink bg-yellow-soft/60 scale-[1.01]'
                          : 'border-slate-400 bg-white/55 hover:border-ink/70'
                      )}
                    >
                      {/* Dashed Zone Header */}
                      <div className="flex items-center justify-between mb-3">
                        <div className="flex items-center gap-2">
                          <span className="px-2.5 py-0.5 rounded-full bg-ink text-white font-mono text-[10.5px] font-bold">
                            {meta.tag}
                          </span>
                          <span className="text-xs font-black text-ink">{meta.title}</span>
                        </div>
                        <span className="text-[11px] font-mono font-bold text-muted">
                          {layerCapIds.length > 1
                            ? `并行 · ${layerCapIds.length} 项`
                            : layerCapIds.length === 1
                            ? '串行 · 1 项'
                            : '空槽位'}
                        </span>
                      </div>

                      {/* Dynamic Capability Cards Grid */}
                      {layerCapIds.length === 0 ? (
                        <div className="py-5 text-center text-xs font-semibold text-lightMuted">
                          将左侧「原子能力」或「已有模板」拖拽至此虚线框（支持并行编排）
                        </div>
                      ) : (
                        <div className="grid grid-cols-2 gap-2.5">
                          <AnimatePresence mode="popLayout">
                            {layerCapIds.map((cid, cIdx) => {
                              const cap = capabilities.find((c) => c.id === cid);
                              if (!cap) return null;
                              return (
                                <motion.div
                                  key={`${cid}-${cIdx}`}
                                  layout
                                  initial={{ opacity: 0, scale: 0.88 }}
                                  animate={{ opacity: 1, scale: 1 }}
                                  exit={{ opacity: 0, scale: 0.85 }}
                                  transition={SPRING_DAMPED}
                                  className="bg-white border-2 border-ink rounded-[12px] p-2.5 shadow-memphis-sm flex items-center justify-between gap-2"
                                >
                                  <div className="flex items-center gap-2.5 min-w-0">
                                    <CapabilityMiniIcon
                                      kind={cap.iconKind}
                                      dotColor={cap.dotColor}
                                    />
                                    <div className="min-w-0">
                                      <div className="text-xs font-black text-ink truncate">
                                        {cap.name}
                                      </div>
                                      <div className="text-[10px] font-semibold text-muted">
                                        {cap.tag}
                                      </div>
                                    </div>
                                  </div>
                                  <button
                                    type="button"
                                    onClick={() => removeCapFromAutoLayer(layerIdx, cIdx)}
                                    className="p-1 rounded-full text-lightMuted hover:text-[#DC2626] hover:bg-subtle transition-colors cursor-pointer shrink-0"
                                    title="移除该能力"
                                  >
                                    <X className="w-3.5 h-3.5" />
                                  </button>
                                </motion.div>
                              );
                            })}
                          </AnimatePresence>
                        </div>
                      )}

                      {/* Bound Report Template Pill inside Final Layer */}
                      {layerIdx === autoLayers.length - 1 && (
                        <div className="mt-3 pt-2.5 border-t border-dashed border-slate-300 flex items-center justify-between gap-2">
                          <span className="text-[11px] font-bold text-muted flex items-center gap-1.5">
                            <FileText className="w-3.5 h-3.5 text-purple" />
                            绑定输出报告模板：
                          </span>
                          <div className="flex items-center gap-2">
                            <select
                              value={autoRunConfig.boundReportId}
                              onChange={(e) =>
                                updateAutoRunConfig({ boundReportId: e.target.value })
                              }
                              className="h-7 px-2.5 rounded-full bg-purple-soft border-[1.5px] border-ink text-[11px] font-bold text-ink outline-none cursor-pointer"
                            >
                              {reportTemplates.map((rt) => (
                                <option key={rt.id} value={rt.id}>
                                  {rt.name}
                                </option>
                              ))}
                            </select>
                            <button
                              type="button"
                              onClick={() => openModal('templates', 'report')}
                              className="text-[11px] font-bold text-ink underline cursor-pointer"
                            >
                              预览模板
                            </button>
                          </div>
                        </div>
                      )}
                    </motion.div>

                    {/* Flow Connector Arrow */}
                    {layerIdx < autoLayers.length - 1 && (
                      <div className="flex justify-center py-0.5">
                        <div className="w-6 h-6 rounded-full bg-white border-[1.5px] border-ink flex items-center justify-center shadow-memphis-sm">
                          <ArrowDown className="w-3.5 h-3.5 text-ink stroke-[2.5]" />
                        </div>
                      </div>
                    )}
                  </React.Fragment>
                );
              })}
            </div>
          </div>
        </Panel>

        <PixelResizeHandle direction="horizontal" />

        {/* ==================== RIGHT COLUMN: RUN CONFIG + GITHUB TIMELINE COMMITS ==================== */}
        <Panel defaultSize={30} minSize={24} maxSize={40} className="bg-white h-full">
          <PanelGroup direction="vertical" autoSaveId="evals-auto-right-v" className="h-full">
            {/* Upper: Run Configuration */}
            <Panel defaultSize={52} minSize={36} className="flex flex-col overflow-hidden">
              <div className="h-[44px] px-4 border-b border-borderLight bg-canvas flex items-center justify-between shrink-0">
                <span className="text-xs font-black text-ink">运行配置</span>
                <span className="text-[10.5px] font-mono text-muted">n ≥ 1 交叉验证</span>
              </div>

              <div className="flex-1 overflow-y-auto p-4 space-y-3">
                {/* Eval Task Name */}
                <div className="space-y-1">
                  <label className="text-[11px] font-bold text-muted">评测任务名称</label>
                  <input
                    value={autoRunConfig.evalName}
                    onChange={(e) => updateAutoRunConfig({ evalName: e.target.value })}
                    className="selectable-text w-full h-8 px-3 rounded-[8px] bg-canvas border-[1.5px] border-ink text-xs font-bold text-ink outline-none focus:bg-white"
                  />
                </div>

                {/* Primary Model + Candidate Models */}
                <div className="grid grid-cols-2 gap-2.5">
                  <div className="space-y-1">
                    <label className="text-[11px] font-bold text-muted">主控裁判模型</label>
                    <select
                      value={autoRunConfig.primaryModel}
                      onChange={(e) => updateAutoRunConfig({ primaryModel: e.target.value })}
                      className="w-full h-8 px-2.5 rounded-[8px] bg-white border-[1.5px] border-ink text-xs font-bold text-ink outline-none cursor-pointer"
                    >
                      {enabledModels.map((m) => (
                        <option key={m.id} value={m.name}>
                          {m.name}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="space-y-1">
                    <label className="text-[11px] font-bold text-muted">代码仓库与分支</label>
                    <div className="flex gap-1.5">
                      <select
                        value={autoRunConfig.repoId}
                        onChange={(e) => {
                          const r = repos.find((x) => x.id === e.target.value);
                          updateAutoRunConfig({
                            repoId: e.target.value,
                            branch: r?.branches[0] || 'main',
                            commitSha: r?.commits[0]?.sha || 'f8c21e9',
                          });
                        }}
                        className="flex-1 min-w-0 h-8 px-2 rounded-[8px] bg-white border-[1.5px] border-ink text-xs font-bold text-ink outline-none cursor-pointer"
                      >
                        {repos.map((r) => (
                          <option key={r.id} value={r.id}>
                            {r.name}
                          </option>
                        ))}
                      </select>

                      <select
                        value={autoRunConfig.branch}
                        onChange={(e) => updateAutoRunConfig({ branch: e.target.value })}
                        className="w-[100px] h-8 px-2 rounded-[8px] bg-subtle border-[1.5px] border-ink font-mono text-[11px] font-bold text-ink outline-none cursor-pointer"
                      >
                        {(selectedRepo?.branches || ['main']).map((b) => (
                          <option key={b} value={b}>
                            {b}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>
                </div>

                {/* Candidate Models (n >= 1) */}
                <div className="space-y-1.5 relative">
                  <div className="flex items-center justify-between">
                    <label className="text-[11px] font-bold text-muted">
                      参评交叉模型（n ≥ 1，当前 {autoRunConfig.candidateModels.length} 个）
                    </label>
                    <button
                      type="button"
                      onClick={() => setAddingCandidateOpen((v) => !v)}
                      className="text-[11px] font-bold text-ink hover:underline flex items-center gap-0.5 cursor-pointer"
                    >
                      <Plus className="w-3 h-3" /> 添加模型
                    </button>
                  </div>

                  <div className="flex flex-wrap gap-1.5">
                    {autoRunConfig.candidateModels.map((mName) => {
                      const found = models.find((x) => x.name === mName);
                      return (
                        <span
                          key={mName}
                          className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-teal-soft border-[1.5px] border-ink text-[11px] font-bold text-ink"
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
                    <div className="p-2 rounded-[10px] bg-canvas border border-ink flex flex-wrap gap-1.5 mt-1">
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
                            className="inline-flex items-center gap-1 px-2 py-1 rounded-full bg-white border border-ink text-[11px] font-bold hover:bg-yellow-soft cursor-pointer"
                          >
                            <ProviderIcon provider={m.provider} size={12} />
                            {m.name}
                          </button>
                        ))}
                    </div>
                  </PushCollapse>
                </div>

                {/* Selected Commit Bar + Start CTA */}
                <div className="pt-1 flex items-center justify-between gap-3">
                  <div className="flex items-center gap-1.5 text-xs min-w-0">
                    <GitBranch className="w-3.5 h-3.5 text-muted shrink-0" />
                    <span className="text-muted shrink-0">锁定快照：</span>
                    <span className="px-2 py-0.5 rounded bg-yellow border border-ink font-mono text-[11px] font-black text-ink">
                      #{autoRunConfig.commitSha}
                    </span>
                  </div>

                  <MemphisButton
                    variant="pink"
                    size="md"
                    shadow="md"
                    onClick={() => {
                      startAutonomousEval();
                      onToast('已启动独立沙箱自主评测，正在实时追踪进度');
                    }}
                    className="px-5 font-black"
                  >
                    <Play className="w-3.5 h-3.5 fill-ink" />
                    <span>开始评测</span>
                  </MemphisButton>
                </div>
              </div>
            </Panel>

            <PixelResizeHandle direction="vertical" />

            {/* Lower: GitHub-Style Compact Commit Timeline List */}
            <Panel defaultSize={48} minSize={30} className="flex flex-col overflow-hidden bg-canvas/60">
              <div className="h-[42px] px-4 border-b border-borderLight bg-canvas flex items-center justify-between shrink-0">
                <span className="text-xs font-black text-ink">
                  提交记录 ({filteredCommits.length})
                </span>
                <MemphisButton
                  variant="white"
                  size="xs"
                  onClick={() => openModal('commits')}
                >
                  <ExternalLink className="w-3 h-3" />
                  <span>弹窗展开</span>
                </MemphisButton>
              </div>

              {/* Compact GitHub Filters */}
              <div className="px-3.5 py-2 border-b border-borderLight bg-white flex items-center gap-2 shrink-0">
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
                    placeholder="过滤 SHA 或提交说明..."
                    className="selectable-text w-full h-7 pl-7 pr-2 rounded-[7px] bg-subtle border border-borderLight text-[11px] text-ink outline-none focus:border-ink"
                  />
                </div>
              </div>

              <div className="flex-1 overflow-y-auto p-3.5">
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
            </Panel>
          </PanelGroup>
        </Panel>
      </PanelGroup>
    </div>
  );
};
