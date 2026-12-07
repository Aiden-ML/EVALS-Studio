import React, { useEffect, useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Panel, PanelGroup } from 'react-resizable-panels';
import {
  Check,
  ChevronDown,
  ChevronRight,
  Download,
  FolderGit2,
  Maximize2,
  Minimize2,
  RotateCcw,
  Search,
  Square,
  Trash2,
} from 'lucide-react';
import { TaskRecord, useEvalsStore } from '../../store/useEvalsStore';
import {
  cn,
  MarkdownRenderer,
  MemphisButton,
  MemphisModal,
  ModalCloseButton,
  PixelResizeHandle,
  PushCollapse,
  SegmentedPixelProgress,
  SPRING_MODAL,
  SPRING_SLIDER,
} from '../ui/MemphisPrimitives';

function triggerDownload(filename: string, content: string) {
  const blob = new Blob([content], { type: 'text/plain;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

/** Clean custom dropdown filter (replaces awkward multi-pill capsules!) */
function FilterDropdown<T extends string>({
  prefix,
  value,
  options,
  openId,
  id,
  setOpenId,
  onChange,
}: {
  id: string;
  prefix: string;
  value: T;
  options: { value: T; label: string }[];
  openId: string | null;
  setOpenId: (id: string | null) => void;
  onChange: (val: T) => void;
}) {
  const isOpen = openId === id;
  const activeLabel = options.find((o) => o.value === value)?.label || value;

  return (
    <div className="relative" onClick={(e) => e.stopPropagation()}>
      <button
        type="button"
        onClick={() => setOpenId(isOpen ? null : id)}
        className={cn(
          'h-8 px-3 rounded-[8px] bg-white border flex items-center gap-2 text-xs font-semibold text-ink transition-colors cursor-pointer select-none',
          isOpen ? 'border-ink bg-subtle/40' : 'border-slate-300 hover:border-slate-500'
        )}
      >
        <span className="text-lightMuted font-medium">{prefix}：</span>
        <span className="font-bold text-ink">{activeLabel}</span>
        <ChevronDown
          className={cn(
            'w-3.5 h-3.5 text-muted transition-transform duration-150',
            isOpen ? 'rotate-180' : ''
          )}
        />
      </button>

      <AnimatePresence>
        {isOpen && (
          <motion.div
            initial={{ opacity: 0, y: 6, scale: 0.97 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 4, scale: 0.98 }}
            transition={SPRING_MODAL}
            className="absolute top-full mt-1.5 left-0 min-w-[148px] bg-white border-2 border-ink rounded-[10px] shadow-memphis-sm p-1 z-40 space-y-0.5"
          >
            {options.map((opt) => {
              const selected = opt.value === value;
              return (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => {
                    onChange(opt.value);
                    setOpenId(null);
                  }}
                  className={cn(
                    'w-full px-2.5 py-1.5 rounded-[7px] flex items-center justify-between gap-3 text-xs cursor-pointer transition-colors',
                    selected
                      ? 'bg-subtle font-bold text-ink'
                      : 'font-medium text-muted hover:text-ink hover:bg-subtle/60'
                  )}
                >
                  <span>{opt.label}</span>
                  {selected && <Check className="w-3.5 h-3.5 text-ink stroke-[2.5]" />}
                </button>
              );
            })}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

export const TasksModal: React.FC<{ onToast: (msg: string) => void }> = ({ onToast }) => {
  const activeModal = useEvalsStore((s) => s.activeModal);
  const closeModal = useEvalsStore((s) => s.closeModal);
  const tasks = useEvalsStore((s) => s.tasks);
  const repos = useEvalsStore((s) => s.repos);
  const selectedTaskId = useEvalsStore((s) => s.selectedTaskId);
  const selectTask = useEvalsStore((s) => s.selectTask);
  const toggleTaskStageExpand = useEvalsStore((s) => s.toggleTaskStageExpand);
  const cancelTask = useEvalsStore((s) => s.cancelTask);
  const resumeTask = useEvalsStore((s) => s.resumeTask);
  const deleteTask = useEvalsStore((s) => s.deleteTask);

  const open = activeModal === 'tasks';

  // Top Filters & Sorts
  const [repoFilter, setRepoFilter] = useState<string>('ALL');
  const [driverFilter, setDriverFilter] = useState<'ALL' | 'Agent' | '人工'>('ALL');
  const [statusFilter, setStatusFilter] = useState<'ALL' | '运行中' | '已通过' | '异常'>('ALL');
  const [sortBy, setSortBy] = useState<'time' | 'name'>('time');
  const [collapsedProjects, setCollapsedProjects] = useState<Record<string, boolean>>({});
  const [openDropdownId, setOpenDropdownId] = useState<string | null>(null);

  useEffect(() => {
    if (!openDropdownId) return;
    const close = () => setOpenDropdownId(null);
    window.addEventListener('click', close);
    return () => window.removeEventListener('click', close);
  }, [openDropdownId]);

  // Right 3 Sub-Tabs + Fullscreen for Tab 2 & Tab 3
  const [detailTab, setDetailTab] = useState<'flow' | 'report' | 'logs'>('flow');
  const [isFullscreenPane, setIsFullscreenPane] = useState(false);

  // Log Tab Filters
  const [logStageFilter, setLogStageFilter] = useState('ALL');
  const [logLevelFilter, setLogLevelFilter] = useState('ALL');
  const [logSearch, setLogSearch] = useState('');

  const filteredTasks = useMemo(() => {
    return tasks.filter((t) => {
      if (repoFilter !== 'ALL' && t.repoId !== repoFilter) return false;
      if (driverFilter !== 'ALL' && t.driver !== driverFilter) return false;
      if (statusFilter !== 'ALL' && t.status !== statusFilter) return false;
      return true;
    });
  }, [tasks, repoFilter, driverFilter, statusFilter]);

  const groupedByRepo = useMemo(() => {
    const map = new Map<string, { repoId: string; repoName: string; items: TaskRecord[] }>();
    filteredTasks.forEach((t) => {
      const grp = map.get(t.repoId) || { repoId: t.repoId, repoName: t.repoName, items: [] };
      grp.items.push(t);
      map.set(t.repoId, grp);
    });
    const list = Array.from(map.values());
    list.forEach((g) => {
      g.items.sort((a, b) =>
        sortBy === 'time' ? b.createdAt - a.createdAt : a.name.localeCompare(b.name, 'zh-CN')
      );
    });
    return list;
  }, [filteredTasks, sortBy]);

  const activeTask =
    tasks.find((t) => t.id === selectedTaskId) || filteredTasks[0] || tasks[0];

  const filteredLogs = useMemo(() => {
    if (!activeTask) return [];
    return activeTask.logs.filter((l) => {
      if (logStageFilter !== 'ALL' && l.stage !== logStageFilter) return false;
      if (logLevelFilter !== 'ALL' && l.level !== logLevelFilter) return false;
      if (
        logSearch.trim() &&
        !l.text.toLowerCase().includes(logSearch.toLowerCase())
      ) {
        return false;
      }
      return true;
    });
  }, [activeTask, logStageFilter, logLevelFilter, logSearch]);

  const allCollapsed =
    groupedByRepo.length > 0 && groupedByRepo.every((g) => collapsedProjects[g.repoId]);

  const toggleAllProjects = () => {
    const next: Record<string, boolean> = {};
    groupedByRepo.forEach((g) => {
      next[g.repoId] = !allCollapsed;
    });
    setCollapsedProjects(next);
  };

  return (
    <MemphisModal
      open={open}
      onClose={() => {
        setIsFullscreenPane(false);
        closeModal();
      }}
      maxWidth={isFullscreenPane ? 'max-w-[96vw]' : 'max-w-[1220px]'}
      heightClass={isFullscreenPane ? 'h-[92vh] max-h-[94vh]' : 'h-[750px] max-h-[90vh]'}
    >
      {/* Modal Header */}
      <div className="h-[58px] px-5 bg-white border-b-2 border-ink flex items-center justify-between shrink-0">
        <div className="flex items-center gap-3">
          <span className="text-base font-black text-ink">任务记录</span>
          <span className="text-xs font-semibold text-muted">
            运行中 {tasks.filter((t) => t.status === '运行中').length} · 共 {tasks.length} 项
          </span>
        </div>
        <ModalCloseButton
          onClick={() => {
            setIsFullscreenPane(false);
            closeModal();
          }}
        />
      </div>

      {/* Filter & Sort Sub-Bar: Clean Dropdowns instead of capsule button clusters! */}
      {!isFullscreenPane && (
        <div className="px-5 py-2.5 bg-canvas border-b border-borderLight flex flex-wrap items-center justify-between gap-2.5 shrink-0">
          <div className="flex flex-wrap items-center gap-2">
            <FilterDropdown
              id="repo"
              prefix="项目"
              value={repoFilter}
              openId={openDropdownId}
              setOpenId={setOpenDropdownId}
              onChange={setRepoFilter}
              options={[
                { value: 'ALL', label: '全部项目' },
                ...repos.map((r) => ({ value: r.id, label: r.name })),
              ]}
            />

            <FilterDropdown
              id="driver"
              prefix="驱动"
              value={driverFilter}
              openId={openDropdownId}
              setOpenId={setOpenDropdownId}
              onChange={setDriverFilter}
              options={[
                { value: 'ALL', label: '全部' },
                { value: 'Agent', label: 'Agent' },
                { value: '人工', label: '人工' },
              ]}
            />

            <FilterDropdown
              id="status"
              prefix="状态"
              value={statusFilter}
              openId={openDropdownId}
              setOpenId={setOpenDropdownId}
              onChange={setStatusFilter}
              options={[
                { value: 'ALL', label: '全部' },
                { value: '运行中', label: '运行中' },
                { value: '已通过', label: '已通过' },
                { value: '异常', label: '异常' },
              ]}
            />

            <FilterDropdown
              id="sort"
              prefix="排序"
              value={sortBy}
              openId={openDropdownId}
              setOpenId={setOpenDropdownId}
              onChange={setSortBy}
              options={[
                { value: 'time', label: '按时间 ↓' },
                { value: 'name', label: '按名称 A-Z' },
              ]}
            />
          </div>

          <button
            type="button"
            onClick={toggleAllProjects}
            className="h-8 px-3 rounded-[8px] bg-white border border-slate-300 hover:border-slate-500 text-xs font-semibold text-muted hover:text-ink transition-colors cursor-pointer"
          >
            {allCollapsed ? '全部展开' : '全部收起'}
          </button>
        </div>
      )}

      {/* Body Split */}
      <div className="flex-1 overflow-hidden">
        <PanelGroup direction="horizontal" autoSaveId="evals-tasks-h" className="h-full">
          {/* Left: Project Header Cards + Vertical-Dashed Borderless Task Rows */}
          {!isFullscreenPane && (
            <>
              <Panel defaultSize={36} minSize={26} maxSize={48} className="bg-white h-full overflow-y-auto p-4 space-y-3">
                {groupedByRepo.map((grp) => {
                  const isCollapsed = Boolean(collapsedProjects[grp.repoId]);
                  return (
                    <div key={grp.repoId} className="space-y-1.5">
                      {/* Project Header Card */}
                      <button
                        type="button"
                        onClick={() =>
                          setCollapsedProjects((prev) => ({
                            ...prev,
                            [grp.repoId]: !isCollapsed,
                          }))
                        }
                        className="w-full px-3.5 py-2.5 rounded-[11px] bg-canvas border-[1.5px] border-ink flex items-center justify-between cursor-pointer hover:bg-subtle/70 transition-colors"
                      >
                        <div className="flex items-center gap-2">
                          {isCollapsed ? (
                            <ChevronRight className="w-4 h-4 text-ink" />
                          ) : (
                            <ChevronDown className="w-4 h-4 text-ink" />
                          )}
                          <FolderGit2 className="w-4 h-4 text-ink" />
                          <span className="text-xs font-black text-ink">{grp.repoName}</span>
                        </div>
                        <span className="text-[11px] font-mono font-bold text-muted">
                          {grp.items.length} 个任务
                        </span>
                      </button>

                      {/* Vertical Dashed Line + Borderless Rows */}
                      <PushCollapse open={!isCollapsed}>
                        <div className="ml-4 pl-3.5 border-l-[1.5px] border-dashed border-slate-400 space-y-1 pt-1">
                          {grp.items.map((tk) => {
                            const isSelected = tk.id === activeTask?.id;
                            const hasSkipped = (tk.skippedCapabilities?.length ?? 0) > 0;
                            const isAllSkipped = tk.gate === 'SKIPPED';
                            const statusLabel =
                              tk.status === '运行中'
                                ? '运行中'
                                : isAllSkipped
                                ? '未执行'
                                : hasSkipped
                                ? '未全量执行'
                                : tk.status;
                            const statusBadge =
                              tk.status === '运行中'
                                ? 'bg-yellow text-ink border-ink'
                                : isAllSkipped || hasSkipped
                                ? 'bg-[#FEF3C7] text-[#B45309] border-[#F59E0B]'
                                : tk.status === '已通过'
                                ? 'bg-[#DCFCE7] text-[#15803D] border-[#16A34A]'
                                : 'bg-[#FEE2E2] text-[#B91C1C] border-[#DC2626]';
                            return (
                              <div
                                key={tk.id}
                                onClick={() => selectTask(tk.id)}
                                className={cn(
                                  'px-3 py-2 rounded-[9px] flex items-center justify-between gap-2 cursor-pointer transition-colors',
                                  isSelected
                                    ? 'bg-yellow-soft/85 border-[1.5px] border-ink font-bold'
                                    : 'hover:bg-subtle'
                                )}
                              >
                                <div className="min-w-0">
                                  <div className="text-xs font-bold text-ink truncate">
                                    {tk.name}
                                  </div>
                                  <div className="flex items-center gap-1.5 mt-0.5 text-[10.5px] text-lightMuted">
                                    <span
                                      className={cn(
                                        'px-1.5 py-0 rounded font-bold border text-[9.5px]',
                                        tk.driver === 'Agent'
                                          ? 'bg-pink-soft text-ink border-ink/50'
                                          : 'bg-subtle text-muted border-borderLight'
                                      )}
                                    >
                                      {tk.driver}
                                    </span>
                                    <span className="font-mono">#{tk.commitSha}</span>
                                    <span>· {tk.timeLabel}</span>
                                  </div>
                                  {hasSkipped && (
                                    <div className="mt-0.5 text-[10px] font-semibold text-[#B45309] truncate">
                                      未执行：{tk.skippedCapabilities!.join('、')}
                                    </div>
                                  )}
                                </div>

                                <span
                                  className={cn(
                                    'px-2 py-0.5 rounded-full text-[10px] font-bold border shrink-0',
                                    statusBadge
                                  )}
                                >
                                  {statusLabel}
                                </span>
                              </div>
                            );
                          })}
                        </div>
                      </PushCollapse>
                    </div>
                  );
                })}
              </Panel>
              <PixelResizeHandle direction="horizontal" />
            </>
          )}

          {/* Right: 3 Refined Sub-Tabs (评测流程与实时进度 | 报告预览 | 沙箱日志) */}
          <Panel defaultSize={isFullscreenPane ? 100 : 64} minSize={45} className="h-full flex flex-col bg-pixel-grid">
            {!activeTask ? (
              <div className="flex-1 flex flex-col items-center justify-center p-8 text-center text-muted gap-2">
                <div className="text-sm font-black text-ink">暂无评测任务记录</div>
                <div className="text-xs text-lightMuted">
                  在「自主编排」画布点击「开始评测」后，此处将实时展示分层执行进度、日志与落盘报告。
                </div>
              </div>
            ) : (
              <>
                {/* Sub-Tab Header */}
                <div className="h-[48px] px-5 bg-white border-b border-borderLight flex items-center justify-between shrink-0">
                  <div className="flex items-center gap-6 h-full">
                    {(
                      [
                        { id: 'flow', label: '评测流程与实时进度' },
                        { id: 'report', label: '报告预览' },
                        { id: 'logs', label: '沙箱日志' },
                      ] as const
                    ).map((tb) => {
                      const active = detailTab === tb.id;
                      return (
                        <button
                          key={tb.id}
                          type="button"
                          onClick={() => {
                            setDetailTab(tb.id);
                            if (tb.id === 'flow') setIsFullscreenPane(false);
                          }}
                          className={cn(
                            'relative h-full flex items-center text-xs font-black cursor-pointer transition-colors',
                            active ? 'text-ink' : 'text-muted hover:text-ink'
                          )}
                        >
                          {tb.label}
                          {active && (
                            <motion.div
                              layoutId="taskDetailUnderline"
                              transition={SPRING_SLIDER}
                              className="absolute bottom-0 inset-x-0 h-[3px] bg-ink rounded-t-full"
                            />
                          )}
                        </button>
                      );
                    })}
                  </div>

                  <div className="text-[11px] font-mono text-muted truncate max-w-[300px]">
                    {activeTask.repoName}@{activeTask.branch} · #{activeTask.commitSha}
                  </div>
                </div>

                {/* -------- Sub-Tab 1: 评测流程与实时进度 (Read-Only 3-Color Bar + Collapsible Dashed Tree!) -------- */}
                {detailTab === 'flow' && (
                  <div className="flex-1 overflow-y-auto p-5 space-y-4">
                    {/* Task Summary + Read-Only 3-Color Card Progress Bar */}
                    <div className="bg-white border-2 border-ink rounded-[14px] p-4 shadow-memphis-sm space-y-3">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="flex items-center gap-2">
                            <span className="text-sm font-black text-ink truncate">{activeTask.name}</span>
                            <span className="font-mono text-[11px] font-black px-2 py-0.5 rounded-full bg-subtle border border-borderLight text-ink shrink-0">
                              {activeTask.progressPct}%
                            </span>
                            {activeTask.gate && (
                              <span
                                className={cn(
                                  'font-mono text-[10.5px] font-bold px-2 py-0.5 rounded-full border shrink-0',
                                  activeTask.gate.startsWith('BLOCK')
                                    ? 'bg-[#FEE2E2] text-[#B91C1C] border-[#FCA5A5]'
                                    : activeTask.gate === 'SKIPPED' ||
                                      activeTask.gate === 'WARN' ||
                                      activeTask.gate === 'CANCELLED'
                                    ? 'bg-[#FEF3C7] text-[#B45309] border-[#F59E0B]'
                                    : 'bg-[#DCFCE7] text-[#15803D] border-[#86EFAC]'
                                )}
                              >
                                门禁：{activeTask.gate}
                              </span>
                            )}
                          </div>
                          {activeTask.skippedCapabilities && activeTask.skippedCapabilities.length > 0 && (
                            <div className="mt-1.5 px-2.5 py-1.5 rounded-[8px] bg-[#FEF3C7] border border-[#F59E0B] text-[11px] font-bold text-[#92400E]">
                              未执行项（已跳过）：{activeTask.skippedCapabilities.join('、')} — 结果不可视为全量通过
                            </div>
                          )}
                          <div className="text-[11px] text-muted mt-1 break-all">
                            参评模型：{activeTask.modelsLabel} · 落盘路径：
                            <code className="ml-1 px-1.5 py-0.5 bg-subtle rounded font-mono text-[10.5px]">
                              {activeTask.reportPath || activeTask.savePath}
                            </code>
                          </div>
                        </div>

                        <div className="flex items-center gap-2 shrink-0">
                          {activeTask.status === '运行中' && (
                            <MemphisButton
                              variant="white"
                              size="xs"
                              onClick={async () => {
                                try {
                                  await cancelTask(activeTask.id);
                                  onToast('已发送任务中止信号');
                                } catch (err) {
                                  onToast(`中止失败：${err instanceof Error ? err.message : '未知错误'}`);
                                }
                              }}
                              className="border-[#DC2626] text-[#DC2626] hover:bg-red-50"
                            >
                              <Square className="w-3 h-3 fill-current" />
                              <span>停止</span>
                            </MemphisButton>
                          )}
                          {activeTask.canResume && (
                            <MemphisButton
                              variant="yellow"
                              size="xs"
                              onClick={async () => {
                                try {
                                  await resumeTask(activeTask.id);
                                  onToast('已从 SQLite 断点恢复执行');
                                } catch (err) {
                                  onToast(`续跑失败：${err instanceof Error ? err.message : '未知错误'}`);
                                }
                              }}
                            >
                              <RotateCcw className="w-3 h-3" />
                              <span>断点续跑</span>
                            </MemphisButton>
                          )}
                          {activeTask.status !== '运行中' && (
                            <button
                              type="button"
                              title="删除任务记录"
                              onClick={async () => {
                                await deleteTask(activeTask.id);
                                onToast('已删除任务记录');
                              }}
                              className="p-1.5 rounded-md text-lightMuted hover:text-[#DC2626] hover:bg-red-50 cursor-pointer"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          )}
                        </div>
                      </div>

                      <div className="flex items-center justify-end gap-3 text-[11px] font-bold">
                        <span className="flex items-center gap-1">
                          <i className="w-2.5 h-2.5 rounded-sm bg-[#4ADE80] border border-ink inline-block" />
                          已完成
                        </span>
                        <span className="flex items-center gap-1">
                          <i className="w-2.5 h-2.5 rounded-sm bg-yellow border border-ink inline-block" />
                          进行中
                        </span>
                        <span className="flex items-center gap-1">
                          <i className="w-2.5 h-2.5 rounded-sm bg-white border border-ink inline-block" />
                          未执行
                        </span>
                      </div>

                      {/* Read-Only Segmented Progress Bar */}
                      <SegmentedPixelProgress states={activeTask.cardStates} />
                    </div>

                    {/* Collapsible Vertical-Dashed Layer Tree */}
                    <div className="bg-white border-2 border-ink rounded-[14px] p-4 shadow-memphis-sm space-y-2.5">
                      <div className="text-xs font-black text-ink mb-1">
                        层级执行树（点击任意层级展开并行卡片与耗时）
                      </div>

                      <div className="pl-2 border-l-[1.5px] border-dashed border-slate-400 space-y-2">
                        {activeTask.stages.map((st) => {
                          const badgeStyle =
                            st.status === 'done'
                              ? 'bg-[#4ADE80] text-ink'
                              : st.status === 'running'
                              ? 'bg-yellow text-ink animate-pulse'
                              : 'bg-white text-muted';

                          return (
                            <div
                              key={st.id}
                              className="rounded-[10px] border-[1.5px] border-ink bg-canvas/70 overflow-hidden"
                            >
                              <button
                                type="button"
                                onClick={() => toggleTaskStageExpand(activeTask.id, st.id)}
                                className="w-full px-3.5 py-2.5 flex items-center justify-between text-xs hover:bg-subtle/80 transition-colors cursor-pointer"
                              >
                                <div className="flex items-center gap-2">
                                  {st.expanded ? (
                                    <ChevronDown className="w-4 h-4 text-ink" />
                                  ) : (
                                    <ChevronRight className="w-4 h-4 text-muted" />
                                  )}
                                  <span
                                    className={cn(
                                      'px-2 py-0.5 rounded-full border border-ink text-[10px] font-black',
                                      badgeStyle
                                    )}
                                  >
                                    {st.stageLabel}
                                  </span>
                                  <span className="font-black text-ink">{st.title}</span>
                                  <span className="px-2 py-0.5 rounded bg-white border border-borderLight text-[10.5px] font-bold text-muted">
                                    {st.modeTag}
                                  </span>
                                </div>
                                <span className="font-mono text-[11px] font-bold text-ink">
                                  {st.summaryText}
                                </span>
                              </button>

                              <PushCollapse open={st.expanded}>
                                <div className="ml-7 mr-3.5 mb-3 pl-3.5 border-l-[1.5px] border-dashed border-slate-400 space-y-1.5 pt-1">
                                  {st.items.map((it) => (
                                    <div
                                      key={it.id}
                                      className="px-3 py-1.5 rounded-[8px] bg-white border border-borderLight flex items-center justify-between text-xs"
                                    >
                                      <div className="flex items-center gap-2">
                                        <span
                                          className={cn(
                                            'w-2.5 h-2.5 rounded-full border border-ink',
                                            it.status === 'done'
                                              ? 'bg-[#4ADE80]'
                                              : it.status === 'running'
                                              ? 'bg-yellow animate-ping'
                                              : 'bg-white'
                                          )}
                                        />
                                        <span className="font-bold text-ink">{it.name}</span>
                                        <span className="text-[10.5px] text-lightMuted">
                                          [{it.mode}]
                                        </span>
                                      </div>
                                      <span className="font-mono text-[11px] font-bold text-muted">
                                        {it.duration ||
                                          (it.status === 'running' ? '执行中...' : '等待')}
                                      </span>
                                    </div>
                                  ))}
                                </div>
                              </PushCollapse>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  </div>
                )}

                {/* -------- Sub-Tab 2: Report Preview (Read-Only Markdown + Fullscreen + Export) -------- */}
                {detailTab === 'report' && (
                  <div className="flex-1 flex flex-col overflow-hidden p-5">
                    <div className="flex-1 bg-white border-2 border-ink rounded-[14px] shadow-memphis-sm flex flex-col overflow-hidden">
                      <div className="h-[44px] px-4 bg-canvas border-b border-borderLight flex items-center justify-between shrink-0">
                        {/* Top-Left Fullscreen Toggle */}
                        <div className="flex items-center gap-2">
                          <MemphisButton
                            variant="white"
                            size="xs"
                            pill={false}
                            onClick={() => setIsFullscreenPane((v) => !v)}
                            title={isFullscreenPane ? '退出全屏阅读' : '全屏阅读报告'}
                          >
                            {isFullscreenPane ? (
                              <Minimize2 className="w-3.5 h-3.5" />
                            ) : (
                              <Maximize2 className="w-3.5 h-3.5" />
                            )}
                            <span>{isFullscreenPane ? '退出全屏' : '全屏'}</span>
                          </MemphisButton>
                          <span className="text-[11px] text-lightMuted font-semibold">
                            只读 Markdown 渲染视图
                          </span>
                        </div>

                        {/* Top-Right Export MD */}
                        <MemphisButton
                          variant="teal"
                          size="xs"
                          onClick={() => {
                            triggerDownload(
                              `${activeTask.repoName}-${activeTask.commitSha}-report.md`,
                              activeTask.reportMarkdown
                            );
                            onToast('报告已导出为 .md 文件');
                          }}
                        >
                          <Download className="w-3.5 h-3.5" />
                          <span>导出 MD</span>
                        </MemphisButton>
                      </div>

                      <div className="flex-1 overflow-y-auto p-6">
                        <MarkdownRenderer content={activeTask.reportMarkdown} />
                      </div>
                    </div>
                  </div>
                )}

                {/* -------- Sub-Tab 3: 沙箱日志 (Top-Left Fullscreen + Stage/Level/Search + Export Full Log + Continuous Selectable Stream!) -------- */}
                {detailTab === 'logs' && (
                  <div className="flex-1 flex flex-col overflow-hidden p-5">
                    <div className="flex-1 bg-[#0F172A] border-2 border-ink rounded-[14px] shadow-memphis-sm flex flex-col overflow-hidden">
                      {/* Toolbar */}
                      <div className="px-3.5 py-2 bg-[#1E293B] border-b border-slate-700 flex flex-wrap items-center justify-between gap-2 shrink-0">
                        {/* Left: Top-Left Fullscreen + Stage & Level Filters + Keyword Search */}
                        <div className="flex flex-wrap items-center gap-2">
                          <button
                            type="button"
                            onClick={() => setIsFullscreenPane((v) => !v)}
                            title={isFullscreenPane ? '退出全屏' : '全屏查看沙箱日志'}
                            className="h-7 px-2.5 rounded-[6px] bg-slate-800 border border-slate-600 text-slate-200 hover:bg-slate-700 text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer"
                          >
                            {isFullscreenPane ? (
                              <Minimize2 className="w-3.5 h-3.5" />
                            ) : (
                              <Maximize2 className="w-3.5 h-3.5" />
                            )}
                            <span>{isFullscreenPane ? '退出全屏' : '全屏'}</span>
                          </button>

                          <select
                            value={logStageFilter}
                            onChange={(e) => setLogStageFilter(e.target.value)}
                            className="h-7 px-2 rounded-[6px] bg-slate-800 border border-slate-600 text-slate-200 text-[11px] font-semibold outline-none cursor-pointer"
                          >
                            <option value="ALL">阶段：全部</option>
                            <option value="System">System</option>
                            {activeTask.stages.map((st, idx) => (
                              <option key={st.id} value={`Stage${idx + 1}`}>
                                {st.stageLabel}
                              </option>
                            ))}
                          </select>

                          <select
                            value={logLevelFilter}
                            onChange={(e) => setLogLevelFilter(e.target.value)}
                            className="h-7 px-2 rounded-[6px] bg-slate-800 border border-slate-600 text-slate-200 text-[11px] font-semibold outline-none cursor-pointer"
                          >
                            <option value="ALL">级别：全部</option>
                            <option value="INFO">INFO</option>
                            <option value="PASS">PASS</option>
                            <option value="WARN">WARN</option>
                            <option value="ERR">ERR</option>
                          </select>

                          <div className="relative">
                            <Search className="w-3 h-3 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
                            <input
                              value={logSearch}
                              onChange={(e) => setLogSearch(e.target.value)}
                              placeholder="搜索日志内容..."
                              className="selectable-text h-7 w-[170px] pl-7 pr-2 rounded-[6px] bg-slate-900 border border-slate-600 text-[11px] text-slate-100 placeholder:text-slate-400 outline-none"
                            />
                          </div>
                        </div>

                        {/* Top-Right: Complete Log Export (NO copy button — user selects freely!) */}
                        <MemphisButton
                          variant="yellow"
                          size="xs"
                          onClick={() => {
                            const fullText = activeTask.logs
                              .map((l) => `[${l.ts}] [${l.stage}] [${l.level}] ${l.text}`)
                              .join('\n');
                            triggerDownload(
                              `${activeTask.repoName}-${activeTask.commitSha}-sandbox.log`,
                              fullText
                            );
                            onToast('已导出完整沙箱日志文件 (.log)');
                          }}
                        >
                          <Download className="w-3.5 h-3.5" />
                          <span>导出完整日志</span>
                        </MemphisButton>
                      </div>

                      {/* Continuous Selectable Monospace Log Stream */}
                      <div className="selectable-text flex-1 overflow-y-auto p-4 font-mono text-xs leading-6 text-slate-200 space-y-0.5">
                        {filteredLogs.map((line, idx) => {
                          const levelColor =
                            line.level === 'PASS'
                              ? 'text-[#4ADE80]'
                              : line.level === 'WARN'
                              ? 'text-[#FFCE5C]'
                              : line.level === 'ERR'
                              ? 'text-[#F87171]'
                              : 'text-[#86CCCA]';
                          return (
                            <div key={idx} className="whitespace-pre-wrap break-all">
                              <span className="text-slate-500">{line.ts} </span>
                              <span className="text-slate-400">[{line.stage}] </span>
                              <span className={cn('font-bold', levelColor)}>{line.level} </span>
                              <span>{line.text}</span>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  </div>
                )}
              </>
            )}
          </Panel>
        </PanelGroup>
      </div>
    </MemphisModal>
  );
};
