import React, { useEffect, useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Panel, PanelGroup } from 'react-resizable-panels';
import {
  ArrowDown,
  Braces,
  Check,
  ChevronDown,
  ChevronUp,
  Code,
  FileText,
  Heading1,
  Heading2,
  Plus,
  Quote,
  Save,
  SlidersHorizontal,
  Table,
  Trash2,
  X,
} from 'lucide-react';
import {
  ATOMIC_CAPABILITIES,
  EvalTemplate,
  ReportTemplate,
  useEvalsStore,
} from '../../store/useEvalsStore';
import { PixelDragGrip } from '../icons/BrandAndPixelIcons';
import { CapabilityMiniIcon } from '../shared/GitHubCommitList';
import {
  cn,
  MarkdownRenderer,
  MemphisButton,
  MemphisModal,
  ModalCloseButton,
  PixelResizeHandle,
  SegmentedTabs,
  SPRING_DAMPED,
  SPRING_MODAL,
  ToggleSwitch,
} from '../ui/MemphisPrimitives';

const REPORT_VARIABLES = [
  { token: '{{ repo_name }}', desc: '当前评测仓库名称' },
  { token: '{{ branch }}', desc: '分支名称' },
  { token: '{{ commit_sha }}', desc: '提交快照短哈希' },
  { token: '{{ models }}', desc: '主模型 × 参评模型组合' },
  { token: '{{ cross_review_findings }}', desc: '跨模型交叉审阅问题表' },
  { token: '{{ sandbox_results }}', desc: '并发与集成断言结果' },
  { token: '{{ block_status }}', desc: '准入拦截结论 (PASS / BLOCK)' },
];

export const TemplatesModal: React.FC<{ onToast: (msg: string) => void }> = ({ onToast }) => {
  const activeModal = useEvalsStore((s) => s.activeModal);
  const modalSubTab = useEvalsStore((s) => s.modalSubTab);
  const openModal = useEvalsStore((s) => s.openModal);
  const closeModal = useEvalsStore((s) => s.closeModal);

  const evalTemplates = useEvalsStore((s) => s.evalTemplates);
  const toggleEvalTemplate = useEvalsStore((s) => s.toggleEvalTemplate);
  const deleteEvalTemplate = useEvalsStore((s) => s.deleteEvalTemplate);
  const saveEvalTemplate = useEvalsStore((s) => s.saveEvalTemplate);

  const reportTemplates = useEvalsStore((s) => s.reportTemplates);
  const toggleReportTemplate = useEvalsStore((s) => s.toggleReportTemplate);
  const deleteReportTemplate = useEvalsStore((s) => s.deleteReportTemplate);
  const saveReportTemplate = useEvalsStore((s) => s.saveReportTemplate);

  const models = useEvalsStore((s) => s.models);

  const open = activeModal === 'templates';

  // ---- Eval Template Editing Draft ----
  const [selectedEvalId, setSelectedEvalId] = useState<string>(evalTemplates[0]?.id || '');
  const [evalDraft, setEvalDraft] = useState<EvalTemplate | null>(evalTemplates[0] || null);
  const [configFloatingOpen, setConfigFloatingOpen] = useState(true);
  const [dragOverLayer, setDragOverLayer] = useState<number | null>(null);

  useEffect(() => {
    const found = evalTemplates.find((t) => t.id === selectedEvalId) || evalTemplates[0];
    if (found) {
      setSelectedEvalId(found.id);
      setEvalDraft({
        ...found,
        tags: [...found.tags],
        candidateModels: [...found.candidateModels],
        layers: found.layers.map((l) => [...l]),
      });
    }
  }, [selectedEvalId, evalTemplates]);

  // ---- Report Template WYSIWYG Editing Draft ----
  const [selectedReportId, setSelectedReportId] = useState<string>(reportTemplates[0]?.id || '');
  const [reportDraft, setReportDraft] = useState<ReportTemplate | null>(reportTemplates[0] || null);
  const [editingBlockIdx, setEditingBlockIdx] = useState<number | null>(null);
  const [varPopoverOpen, setVarPopoverOpen] = useState(false);
  const [newBlockLine, setNewBlockLine] = useState('');

  useEffect(() => {
    const found = reportTemplates.find((t) => t.id === selectedReportId) || reportTemplates[0];
    if (found) {
      setSelectedReportId(found.id);
      setReportDraft({ ...found, tags: [...found.tags] });
      setEditingBlockIdx(null);
    }
  }, [selectedReportId, reportTemplates]);

  // Split markdown into logical blocks (fenced code blocks stay intact; paragraphs/tables/headings split by double newline)
  const markdownBlocks = useMemo(() => {
    if (!reportDraft) return [];
    const raw = reportDraft.markdown;
    const blocks: string[] = [];
    const regex = /(```[\s\S]*?```)/g;
    let lastIdx = 0;
    let match: RegExpExecArray | null;
    while ((match = regex.exec(raw)) !== null) {
      const before = raw.slice(lastIdx, match.index).trim();
      if (before) {
        before.split(/\n{2,}/).forEach((b) => {
          if (b.trim()) blocks.push(b.trim());
        });
      }
      blocks.push(match[1]);
      lastIdx = regex.lastIndex;
    }
    const tail = raw.slice(lastIdx).trim();
    if (tail) {
      tail.split(/\n{2,}/).forEach((b) => {
        if (b.trim()) blocks.push(b.trim());
      });
    }
    return blocks;
  }, [reportDraft]);

  const updateBlockAt = (idx: number, nextText: string) => {
    if (!reportDraft) return;
    const copy = [...markdownBlocks];
    if (!nextText.trim()) {
      copy.splice(idx, 1);
    } else {
      copy[idx] = nextText;
    }
    setReportDraft({ ...reportDraft, markdown: copy.join('\n\n') });
  };

  const appendSnippetToReport = (snippet: string) => {
    if (!reportDraft) return;
    if (editingBlockIdx !== null && markdownBlocks[editingBlockIdx] !== undefined) {
      const copy = [...markdownBlocks];
      copy[editingBlockIdx] = `${copy[editingBlockIdx]} ${snippet}`;
      setReportDraft({ ...reportDraft, markdown: copy.join('\n\n') });
    } else {
      setReportDraft({
        ...reportDraft,
        markdown: `${reportDraft.markdown.trim()}\n\n${snippet}`,
      });
    }
  };

  const handleSetEvalHierarchy = (mode: EvalTemplate['hierarchyMode']) => {
    if (!evalDraft) return;
    const count = mode === '2级' ? 2 : mode === '3级' ? 3 : 4;
    const nextLayers = [...evalDraft.layers];
    while (nextLayers.length < count) nextLayers.push([]);
    setEvalDraft({ ...evalDraft, hierarchyMode: mode, layers: nextLayers.slice(0, count) });
  };

  return (
    <MemphisModal open={open} onClose={closeModal} maxWidth="max-w-[1220px]" heightClass="h-[750px] max-h-[90vh]">
      {/* ==================== MODAL HEADER WITH CENTERED CAPSULE SWITCH ==================== */}
      <div className="h-[60px] px-5 bg-white border-b-2 border-ink flex items-center justify-between relative shrink-0">
        <div className="flex items-center gap-2.5">
          <span className="text-base font-black text-ink">模板管理</span>
          <span className="text-xs font-semibold text-lightMuted">
            {modalSubTab === 'eval' ? '拖拽编排评测流水线' : '所见即所得 Markdown 报告模板'}
          </span>
        </div>

        {/* Strictly Centered Capsule Switch (Penpot requirement #7!) */}
        <div className="absolute left-1/2 -translate-x-1/2">
          <SegmentedTabs
            id="templates-modal-switch"
            value={modalSubTab}
            onChange={(tab) => openModal('templates', tab)}
            activeColor={modalSubTab === 'eval' ? 'yellow' : 'pink'}
            options={[
              { value: 'eval', label: '评测模板' },
              { value: 'report', label: '报告模板' },
            ]}
          />
        </div>

        <ModalCloseButton onClick={closeModal} />
      </div>

      {/* ==================== TAB 1: EVAL TEMPLATES (弹窗 01) ==================== */}
      {modalSubTab === 'eval' && evalDraft && (
        <div className="flex-1 overflow-hidden">
          <PanelGroup direction="horizontal" autoSaveId="evals-tpl-eval-h" className="h-full">
            {/* Left Vertical Split: Single-Line Template List + Atomic Capabilities */}
            <Panel defaultSize={25} minSize={20} maxSize={34} className="bg-white h-full">
              <PanelGroup direction="vertical" className="h-full">
                {/* Upper: Single-Line Compact Template List (Name + Red Trash + ToggleSwitch) */}
                <Panel defaultSize={46} minSize={28} className="flex flex-col overflow-hidden">
                  <div className="h-[42px] px-3.5 bg-canvas border-b border-borderLight flex items-center justify-between shrink-0">
                    <span className="text-xs font-black text-ink">
                      评测模板 ({evalTemplates.length})
                    </span>
                    <MemphisButton
                      variant="yellow"
                      size="xs"
                      onClick={() => {
                        const id = `etpl-${Date.now()}`;
                        const fresh: EvalTemplate = {
                          id,
                          name: `新建评测模板 ${evalTemplates.length + 1}`,
                          tags: ['3级', '交叉'],
                          desc: '自定义评测流',
                          enabled: true,
                          hierarchyMode: '3级',
                          inheritChatModel: true,
                          primaryModel: 'Claude 3.7 Sonnet',
                          candidateModels: ['DeepSeek-V4 Pro'],
                          evalMode: '交叉评测',
                          layers: [['cap-dual'], ['cap-eq'], ['cap-fact']],
                          boundReportTemplateId: reportTemplates[0]?.id || 'rtpl-1',
                        };
                        saveEvalTemplate(fresh);
                        setSelectedEvalId(id);
                      }}
                    >
                      <Plus className="w-3 h-3" /> 新建
                    </MemphisButton>
                  </div>

                  <div className="flex-1 overflow-y-auto p-2.5 space-y-1.5">
                    {evalTemplates.map((tpl) => {
                      const active = tpl.id === selectedEvalId;
                      return (
                        <div
                          key={tpl.id}
                          onClick={() => setSelectedEvalId(tpl.id)}
                          className={cn(
                            'h-9 px-3 rounded-[9px] flex items-center justify-between gap-2 cursor-pointer transition-all',
                            active
                              ? 'bg-yellow-soft border-[1.5px] border-ink font-bold text-ink shadow-memphis-press'
                              : 'bg-white border border-borderLight hover:bg-subtle text-ink font-semibold'
                          )}
                        >
                          <span className="text-xs truncate">{tpl.name}</span>
                          <div className="flex items-center gap-2 shrink-0">
                            {evalTemplates.length > 1 && (
                              <button
                                type="button"
                                title="删除模板"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  deleteEvalTemplate(tpl.id);
                                  onToast(`已删除模板「${tpl.name}」`);
                                }}
                                className="p-1 text-[#DC2626] hover:bg-red-50 rounded cursor-pointer"
                              >
                                <Trash2 className="w-3.5 h-3.5" />
                              </button>
                            )}
                            <ToggleSwitch
                              size="sm"
                              checked={tpl.enabled}
                              onChange={() => toggleEvalTemplate(tpl.id)}
                              title="启用后可在 Agent 对话中通过 @ 调用"
                            />
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </Panel>

                <PixelResizeHandle direction="vertical" />

                {/* Lower: Atomic Capabilities */}
                <Panel defaultSize={54} minSize={30} className="flex flex-col overflow-hidden">
                  <div className="h-[38px] px-3.5 bg-canvas border-b border-borderLight flex items-center justify-between shrink-0">
                    <span className="text-xs font-black text-ink">原子能力</span>
                    <span className="text-[10px] text-lightMuted">拖拽或点击加入右侧</span>
                  </div>
                  <div className="flex-1 overflow-y-auto p-2.5 space-y-1.5">
                    {ATOMIC_CAPABILITIES.map((cap) => (
                      <motion.div
                        key={cap.id}
                        draggable
                        onDragStart={(e) => {
                          (e as unknown as React.DragEvent).dataTransfer.setData(
                            'text/evals-tpl-cap',
                            cap.id
                          );
                        }}
                        onClick={() => {
                          const targetIdx = Math.min(1, evalDraft.layers.length - 1);
                          if (!evalDraft.layers[targetIdx].includes(cap.id)) {
                            const nextLayers = evalDraft.layers.map((l, i) =>
                              i === targetIdx ? [...l, cap.id] : l
                            );
                            setEvalDraft({ ...evalDraft, layers: nextLayers });
                          }
                        }}
                        whileHover={{ x: 2 }}
                        className="p-2 rounded-[9px] bg-white border-[1.5px] border-ink flex items-center justify-between gap-2 cursor-grab active:cursor-grabbing"
                      >
                        <div className="flex items-center gap-2 min-w-0">
                          <CapabilityMiniIcon kind={cap.iconKind} dotColor={cap.dotColor} />
                          <span className="text-xs font-bold text-ink truncate">{cap.name}</span>
                        </div>
                        <PixelDragGrip className="text-lightMuted shrink-0" />
                      </motion.div>
                    ))}
                  </div>
                </Panel>
              </PanelGroup>
            </Panel>

            <PixelResizeHandle direction="horizontal" />

            {/* Right: Dynamic Dashed Canvas + Collapsible Top-Right Floating Config Panel */}
            <Panel defaultSize={75} minSize={50} className="h-full flex flex-col bg-pixel-grid relative">
              {/* Sub-bar */}
              <div className="h-[52px] px-5 bg-white border-b border-borderLight flex items-center justify-between shrink-0">
                <div className="flex items-center gap-2.5">
                  <span className="text-xs font-black text-ink">层级模式：</span>
                  <SegmentedTabs
                    id="tpl-hierarchy"
                    size="sm"
                    activeColor="yellow"
                    value={evalDraft.hierarchyMode}
                    onChange={handleSetEvalHierarchy}
                    options={[
                      { value: '2级', label: '轻量 · 2级' },
                      { value: '3级', label: '标准 · 3级' },
                      { value: '4级', label: '深度 · 4级' },
                      { value: '自定义', label: '自定义' },
                    ]}
                  />
                </div>

                <div className="flex items-center gap-2">
                  <MemphisButton
                    variant="subtle"
                    size="sm"
                    onClick={() => setConfigFloatingOpen((v) => !v)}
                  >
                    <SlidersHorizontal className="w-3.5 h-3.5" />
                    <span>{configFloatingOpen ? '收起配置浮窗' : '展开配置浮窗'}</span>
                    {configFloatingOpen ? (
                      <ChevronUp className="w-3.5 h-3.5" />
                    ) : (
                      <ChevronDown className="w-3.5 h-3.5" />
                    )}
                  </MemphisButton>

                  <MemphisButton
                    variant="pink"
                    size="sm"
                    onClick={() => {
                      saveEvalTemplate(evalDraft);
                      onToast(`已保存评测模板「${evalDraft.name}」`);
                    }}
                  >
                    <Save className="w-3.5 h-3.5" />
                    <span>保存模板</span>
                  </MemphisButton>
                </div>
              </div>

              {/* Dashed Orchestration Layers */}
              <div className="flex-1 overflow-y-auto p-6 pr-[310px]">
                <div className="max-w-[560px] space-y-3">
                  {evalDraft.layers.map((layer, lIdx) => (
                    <React.Fragment key={lIdx}>
                      <div
                        onDragOver={(e) => {
                          e.preventDefault();
                          setDragOverLayer(lIdx);
                        }}
                        onDragLeave={() => setDragOverLayer(null)}
                        onDrop={(e) => {
                          e.preventDefault();
                          setDragOverLayer(null);
                          const capId = e.dataTransfer.getData('text/evals-tpl-cap');
                          if (capId && !layer.includes(capId)) {
                            const nextLayers = evalDraft.layers.map((arr, idx) =>
                              idx === lIdx ? [...arr, capId] : arr
                            );
                            setEvalDraft({ ...evalDraft, layers: nextLayers });
                          }
                        }}
                        className={cn(
                          'rounded-[14px] border-2 border-dashed p-4 transition-all',
                          dragOverLayer === lIdx
                            ? 'border-ink bg-yellow-soft/65'
                            : 'border-slate-400 bg-white/60'
                        )}
                      >
                        <div className="flex items-center justify-between mb-2.5">
                          <span className="px-2.5 py-0.5 rounded-full bg-ink text-white font-mono text-[10.5px] font-bold">
                            Layer {lIdx + 1}
                          </span>
                          <span className="text-[11px] font-mono text-muted">
                            {layer.length > 1 ? `并行 · ${layer.length} 项` : '串行'}
                          </span>
                        </div>

                        {layer.length === 0 ? (
                          <div className="py-4 text-center text-xs text-lightMuted">
                            拖拽原子能力至此虚线框
                          </div>
                        ) : (
                          <div className="grid grid-cols-2 gap-2">
                            {layer.map((cid, cIdx) => {
                              const cap = ATOMIC_CAPABILITIES.find((x) => x.id === cid);
                              if (!cap) return null;
                              return (
                                <div
                                  key={`${cid}-${cIdx}`}
                                  className="bg-white border-2 border-ink rounded-[10px] p-2 shadow-memphis-sm flex items-center justify-between gap-2"
                                >
                                  <div className="flex items-center gap-2 min-w-0">
                                    <CapabilityMiniIcon
                                      kind={cap.iconKind}
                                      dotColor={cap.dotColor}
                                    />
                                    <span className="text-xs font-bold text-ink truncate">
                                      {cap.name}
                                    </span>
                                  </div>
                                  <button
                                    type="button"
                                    onClick={() => {
                                      const nextLayers = evalDraft.layers.map((arr, idx) =>
                                        idx === lIdx ? arr.filter((_, i) => i !== cIdx) : arr
                                      );
                                      setEvalDraft({ ...evalDraft, layers: nextLayers });
                                    }}
                                    className="text-muted hover:text-[#DC2626] cursor-pointer"
                                  >
                                    <X className="w-3.5 h-3.5" />
                                  </button>
                                </div>
                              );
                            })}
                          </div>
                        )}

                        {lIdx === evalDraft.layers.length - 1 && (
                          <div className="mt-3 pt-2.5 border-t border-dashed border-slate-300 flex items-center justify-between">
                            <span className="text-[11px] font-bold text-muted flex items-center gap-1">
                              <FileText className="w-3.5 h-3.5 text-purple" />
                              绑定报告模板：
                            </span>
                            <select
                              value={evalDraft.boundReportTemplateId}
                              onChange={(e) =>
                                setEvalDraft({
                                  ...evalDraft,
                                  boundReportTemplateId: e.target.value,
                                })
                              }
                              className="h-7 px-2.5 rounded-full bg-purple-soft border border-ink text-[11px] font-bold text-ink outline-none cursor-pointer"
                            >
                              {reportTemplates.map((rt) => (
                                <option key={rt.id} value={rt.id}>
                                  {rt.name}
                                </option>
                              ))}
                            </select>
                          </div>
                        )}
                      </div>

                      {lIdx < evalDraft.layers.length - 1 && (
                        <div className="flex justify-center">
                          <div className="w-5 h-5 rounded-full bg-white border border-ink flex items-center justify-center">
                            <ArrowDown className="w-3 h-3 text-ink" />
                          </div>
                        </div>
                      )}
                    </React.Fragment>
                  ))}
                </div>
              </div>

              {/* Collapsible Top-Right Floating Template Config Card (NO repo/branch/commit!) */}
              <AnimatePresence>
                {configFloatingOpen && (
                  <motion.div
                    initial={{ opacity: 0, y: -10, scale: 0.96 }}
                    animate={{ opacity: 1, y: 0, scale: 1 }}
                    exit={{ opacity: 0, y: -10, scale: 0.96 }}
                    transition={SPRING_MODAL}
                    className="absolute top-[66px] right-4 w-[285px] bg-white border-2 border-ink rounded-[14px] shadow-memphis-lg p-3.5 space-y-3 z-20"
                  >
                    <div className="flex items-center justify-between pb-1.5 border-b border-borderLight">
                      <span className="text-xs font-black text-ink">模板参数配置</span>
                      <button
                        type="button"
                        onClick={() => setConfigFloatingOpen(false)}
                        className="text-[11px] font-bold text-muted hover:text-ink cursor-pointer"
                      >
                        收起 ▲
                      </button>
                    </div>

                    <div className="space-y-1">
                      <label className="text-[11px] font-bold text-muted">模板名称</label>
                      <input
                        value={evalDraft.name}
                        onChange={(e) => setEvalDraft({ ...evalDraft, name: e.target.value })}
                        className="selectable-text w-full h-8 px-2.5 rounded-[7px] bg-canvas border-[1.5px] border-ink text-xs font-bold text-ink outline-none"
                      />
                    </div>

                    <div className="flex items-center justify-between py-0.5">
                      <span className="text-xs font-bold text-ink">继承对话主模型</span>
                      <ToggleSwitch
                        size="sm"
                        checked={evalDraft.inheritChatModel}
                        onChange={(v) => setEvalDraft({ ...evalDraft, inheritChatModel: v })}
                      />
                    </div>

                    {!evalDraft.inheritChatModel && (
                      <div className="space-y-1">
                        <label className="text-[11px] font-bold text-muted">指定主模型</label>
                        <select
                          value={evalDraft.primaryModel}
                          onChange={(e) =>
                            setEvalDraft({ ...evalDraft, primaryModel: e.target.value })
                          }
                          className="w-full h-8 px-2 rounded-[7px] bg-white border-[1.5px] border-ink text-xs font-bold text-ink outline-none"
                        >
                          {models.map((m) => (
                            <option key={m.id} value={m.name}>
                              {m.name}
                            </option>
                          ))}
                        </select>
                      </div>
                    )}

                    <div className="space-y-1">
                      <label className="text-[11px] font-bold text-muted">
                        参评模型（n ≥ 1）
                      </label>
                      <div className="flex flex-wrap gap-1.5">
                        {evalDraft.candidateModels.map((cm) => (
                          <span
                            key={cm}
                            className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-teal-soft border border-ink text-[10.5px] font-bold text-ink"
                          >
                            {cm}
                            {evalDraft.candidateModels.length > 1 && (
                              <button
                                type="button"
                                onClick={() =>
                                  setEvalDraft({
                                    ...evalDraft,
                                    candidateModels: evalDraft.candidateModels.filter(
                                      (x) => x !== cm
                                    ),
                                  })
                                }
                                className="hover:text-[#DC2626] cursor-pointer"
                              >
                                <X className="w-2.5 h-2.5" />
                              </button>
                            )}
                          </span>
                        ))}
                      </div>
                    </div>

                    <div className="space-y-1">
                      <label className="text-[11px] font-bold text-muted">评测协同方式</label>
                      <SegmentedTabs
                        id="tpl-eval-mode"
                        size="sm"
                        activeColor="teal"
                        className="w-full justify-between"
                        value={evalDraft.evalMode}
                        onChange={(m) => setEvalDraft({ ...evalDraft, evalMode: m })}
                        options={[
                          { value: '同步评测', label: '同步评测' },
                          { value: '交叉评测', label: '交叉评测' },
                        ]}
                      />
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>
            </Panel>
          </PanelGroup>
        </div>
      )}

      {/* ==================== TAB 2: WYSIWYG REPORT TEMPLATES (弹窗 02) ==================== */}
      {modalSubTab === 'report' && reportDraft && (
        <div className="flex-1 overflow-hidden">
          <PanelGroup direction="horizontal" autoSaveId="evals-tpl-report-h" className="h-full">
            {/* Left: Single-Line Compact Report Template List */}
            <Panel defaultSize={25} minSize={20} maxSize={34} className="bg-white h-full flex flex-col">
              <div className="h-[44px] px-3.5 bg-canvas border-b border-borderLight flex items-center justify-between shrink-0">
                <span className="text-xs font-black text-ink">
                  报告模板 ({reportTemplates.length})
                </span>
                <MemphisButton
                  variant="pink"
                  size="xs"
                  onClick={() => {
                    const id = `rtpl-${Date.now()}`;
                    const fresh: ReportTemplate = {
                      id,
                      name: `自定义验收单 ${reportTemplates.length + 1}`,
                      tags: ['Markdown'],
                      enabled: true,
                      markdown:
                        '# 新建评测验收单\n\n> 仓库：{{ repo_name }} · 分支：{{ branch }} · 提交：{{ commit_sha }}\n\n## 1. 核验结论\n\n综合判定：{{ block_status }}',
                    };
                    saveReportTemplate(fresh);
                    setSelectedReportId(id);
                  }}
                >
                  <Plus className="w-3 h-3" /> 新建
                </MemphisButton>
              </div>

              <div className="flex-1 overflow-y-auto p-3 space-y-1.5">
                {reportTemplates.map((rt) => {
                  const active = rt.id === selectedReportId;
                  return (
                    <div
                      key={rt.id}
                      onClick={() => setSelectedReportId(rt.id)}
                      className={cn(
                        'h-9 px-3 rounded-[9px] flex items-center justify-between gap-2 cursor-pointer transition-all',
                        active
                          ? 'bg-pink-soft border-[1.5px] border-ink font-bold text-ink shadow-memphis-press'
                          : 'bg-white border border-borderLight hover:bg-subtle text-ink font-semibold'
                      )}
                    >
                      <span className="text-xs truncate">{rt.name}</span>
                      <div className="flex items-center gap-2 shrink-0">
                        {reportTemplates.length > 1 && (
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              deleteReportTemplate(rt.id);
                              onToast(`已删除报告模板「${rt.name}」`);
                            }}
                            className="p-1 text-[#DC2626] hover:bg-red-50 rounded cursor-pointer"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        )}
                        <ToggleSwitch
                          size="sm"
                          checked={rt.enabled}
                          onChange={() => toggleReportTemplate(rt.id)}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </Panel>

            <PixelResizeHandle direction="horizontal" />

            {/* Right: Full-Width WYSIWYG Direct-Rendered Markdown Paper Canvas (NO split pane!) */}
            <Panel defaultSize={75} minSize={50} className="h-full flex flex-col bg-pixel-grid">
              {/* Formatting & Variable Insertion Toolbar */}
              <div className="h-[52px] px-5 bg-white border-b border-borderLight flex items-center justify-between gap-3 shrink-0">
                <div className="flex items-center gap-1.5">
                  <input
                    value={reportDraft.name}
                    onChange={(e) => setReportDraft({ ...reportDraft, name: e.target.value })}
                    className="selectable-text h-8 w-[190px] px-2.5 rounded-[8px] bg-canvas border-[1.5px] border-ink text-xs font-black text-ink outline-none mr-2"
                  />

                  <MemphisButton
                    variant="subtle"
                    size="xs"
                    pill={false}
                    onClick={() => appendSnippetToReport('## 新增章节标题')}
                    title="插入二级标题"
                  >
                    <Heading1 className="w-3.5 h-3.5" />
                  </MemphisButton>
                  <MemphisButton
                    variant="subtle"
                    size="xs"
                    pill={false}
                    onClick={() => appendSnippetToReport('### 子项说明')}
                    title="插入三级标题"
                  >
                    <Heading2 className="w-3.5 h-3.5" />
                  </MemphisButton>
                  <MemphisButton
                    variant="subtle"
                    size="xs"
                    pill={false}
                    onClick={() => appendSnippetToReport('> 补充上下文说明：{{ models }}')}
                    title="插入引用块"
                  >
                    <Quote className="w-3.5 h-3.5" />
                  </MemphisButton>
                  <MemphisButton
                    variant="subtle"
                    size="xs"
                    pill={false}
                    onClick={() =>
                      appendSnippetToReport(
                        '| 检查维度 | 状态 | 说明 |\n| :--- | :---: | :--- |\n| 幂等性校验 | PASS | 断言全部通过 |'
                      )
                    }
                    title="插入 GFM 表格"
                  >
                    <Table className="w-3.5 h-3.5" />
                  </MemphisButton>
                  <MemphisButton
                    variant="subtle"
                    size="xs"
                    pill={false}
                    onClick={() =>
                      appendSnippetToReport('```sql\nSELECT * FROM order_ledger LIMIT 10;\n```')
                    }
                    title="插入代码块"
                  >
                    <Code className="w-3.5 h-3.5" />
                  </MemphisButton>

                  {/* Insert {{ variable }} Chip Dropdown */}
                  <div className="relative ml-1">
                    <MemphisButton
                      variant="white"
                      size="xs"
                      onClick={() => setVarPopoverOpen((v) => !v)}
                      className="bg-purple-soft"
                    >
                      <Braces className="w-3 h-3" />
                      <span>+ 插入变量</span>
                    </MemphisButton>

                    <AnimatePresence>
                      {varPopoverOpen && (
                        <motion.div
                          initial={{ opacity: 0, y: 6, scale: 0.95 }}
                          animate={{ opacity: 1, y: 0, scale: 1 }}
                          exit={{ opacity: 0, y: 4, scale: 0.96 }}
                          transition={SPRING_DAMPED}
                          className="absolute top-full mt-1.5 left-0 w-[290px] bg-white border-2 border-ink rounded-[12px] shadow-memphis-lg p-1.5 z-30 space-y-0.5"
                        >
                          {REPORT_VARIABLES.map((v) => (
                            <button
                              key={v.token}
                              type="button"
                              onClick={() => {
                                appendSnippetToReport(v.token);
                                setVarPopoverOpen(false);
                              }}
                              className="w-full px-2.5 py-1.5 rounded-[8px] hover:bg-purple-soft/70 flex items-center justify-between text-left cursor-pointer"
                            >
                              <span className="font-mono text-[11px] font-bold text-ink">
                                {v.token}
                              </span>
                              <span className="text-[10.5px] text-muted">{v.desc}</span>
                            </button>
                          ))}
                        </motion.div>
                      )}
                    </AnimatePresence>
                  </div>
                </div>

                <MemphisButton
                  variant="pink"
                  size="sm"
                  onClick={() => {
                    saveReportTemplate(reportDraft);
                    setEditingBlockIdx(null);
                    onToast(`已保存报告模板「${reportDraft.name}」`);
                  }}
                >
                  <Check className="w-3.5 h-3.5" />
                  <span>保存模板</span>
                </MemphisButton>
              </div>

              {/* WYSIWYG Paper Document Sheet (Click any block to edit inline -> blur renders live!) */}
              <div className="flex-1 overflow-y-auto p-6">
                <div className="max-w-[760px] mx-auto bg-white border-2 border-ink rounded-[16px] shadow-memphis p-7 space-y-3">
                  <div className="flex items-center justify-between pb-2 border-b border-dashed border-borderLight text-[11px] text-lightMuted">
                    <span>所见即所得 Markdown 画布 · 点击任意段落或表格即可原地编辑</span>
                    <span className="font-mono text-purple font-bold">WYSIWYG Live Document</span>
                  </div>

                  {markdownBlocks.map((block, bIdx) => {
                    const isEditing = editingBlockIdx === bIdx;
                    return (
                      <div key={bIdx} className="group relative">
                        {isEditing ? (
                          <motion.div
                            initial={{ opacity: 0.8, scale: 0.99 }}
                            animate={{ opacity: 1, scale: 1 }}
                            className="rounded-[10px] border-2 border-purple bg-purple-soft/20 p-2.5"
                          >
                            <textarea
                              autoFocus
                              rows={Math.max(2, block.split('\n').length)}
                              value={block}
                              onChange={(e) => updateBlockAt(bIdx, e.target.value)}
                              onBlur={() => setEditingBlockIdx(null)}
                              onKeyDown={(e) => {
                                if (e.key === 'Escape' || (e.key === 'Enter' && e.ctrlKey)) {
                                  setEditingBlockIdx(null);
                                }
                              }}
                              className="selectable-text w-full bg-transparent font-mono text-xs text-ink outline-none resize-y leading-relaxed"
                            />
                            <div className="flex justify-end text-[10px] text-muted pt-1">
                              点击外部或按 Esc 立即渲染为排版视图
                            </div>
                          </motion.div>
                        ) : (
                          <div
                            onClick={() => setEditingBlockIdx(bIdx)}
                            className="rounded-[8px] px-2.5 py-1.5 -mx-2.5 hover:bg-subtle/70 border border-transparent hover:border-dashed hover:border-slate-300 transition-colors cursor-text"
                          >
                            <MarkdownRenderer content={block} highlightVariables />
                          </div>
                        )}
                      </div>
                    );
                  })}

                  {/* Bottom Live Cursor Line (/ 插入块 · {{ 插入变量) */}
                  <div className="pt-2 flex items-center gap-2 border-t border-dashed border-borderLight/70">
                    <span className="w-[2px] h-4 bg-[#2563EB] animate-caret shrink-0" />
                    <input
                      value={newBlockLine}
                      onChange={(e) => setNewBlockLine(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' && newBlockLine.trim()) {
                          appendSnippetToReport(newBlockLine.trim());
                          setNewBlockLine('');
                        }
                      }}
                      placeholder="继续输入 Markdown 内容并回车追加，支持直接键入 {{ repo_name }} 变量胶囊..."
                      className="selectable-text w-full text-xs text-ink placeholder:text-lightMuted bg-transparent outline-none"
                    />
                  </div>
                </div>
              </div>
            </Panel>
          </PanelGroup>
        </div>
      )}
    </MemphisModal>
  );
};
