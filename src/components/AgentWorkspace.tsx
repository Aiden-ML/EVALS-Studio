import React, { useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { ImperativePanelHandle, Panel, PanelGroup } from 'react-resizable-panels';
import {
  ArrowUp,
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  Cpu,
  FileCode2,
  FileSpreadsheet,
  FileText,
  FolderGit2,
  Image as ImageIcon,
  Layers,
  ListChecks,
  ListPlus,
  Mic,
  MoreHorizontal,
  Plus,
  ShieldCheck,
  Sparkles,
  Square,
  Trash2,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import {
  AttachmentItem,
  useEvalsStore,
} from '../store/useEvalsStore';
import {
  AngledPinIcon,
  ArchiveBoxIcon,
  NewChatBubbleIcon,
  PixelDragGrip,
  PixelSpinner,
  ProviderIcon,
  RenamePencilIcon,
} from './icons/BrandAndPixelIcons';
import {
  cn,
  MarkdownRenderer,
  MemphisButton,
  PixelResizeHandle,
  PushCollapse,
  SegmentedPixelProgress,
  SPRING_DAMPED,
  SPRING_MODAL,
} from './ui/MemphisPrimitives';

interface ContextMenuState {
  kind: 'conv' | 'repo';
  targetId: string;
  x: number;
  y: number;
}

const MAX_INITIAL_CONVS = 5;

export const AgentWorkspace: React.FC<{ onToast: (msg: string) => void }> = ({ onToast }) => {
  const sidebarCollapsed = useEvalsStore((s) => s.sidebarCollapsed);
  const openModal = useEvalsStore((s) => s.openModal);
  const repos = useEvalsStore((s) => s.repos);
  const reorderRepos = useEvalsStore((s) => s.reorderRepos);
  const togglePinRepo = useEvalsStore((s) => s.togglePinRepo);
  const archiveWholeRepo = useEvalsStore((s) => s.archiveWholeRepo);
  const requestDeleteRepo = useEvalsStore((s) => s.requestDeleteRepo);

  const conversations = useEvalsStore((s) => s.conversations);
  const activeConversationId = useEvalsStore((s) => s.activeConversationId);
  const selectConversation = useEvalsStore((s) => s.selectConversation);
  const createConversation = useEvalsStore((s) => s.createConversation);
  const togglePinConversation = useEvalsStore((s) => s.togglePinConversation);
  const renameConversation = useEvalsStore((s) => s.renameConversation);
  const archiveConversation = useEvalsStore((s) => s.archiveConversation);
  const deleteConversation = useEvalsStore((s) => s.deleteConversation);

  const toggleMessageThinking = useEvalsStore((s) => s.toggleMessageThinking);
  const toggleMessageStage = useEvalsStore((s) => s.toggleMessageStage);
  const sendAgentMessage = useEvalsStore((s) => s.sendAgentMessage);

  const agentRequireApproval = useEvalsStore((s) => s.agentRequireApproval);
  const toggleAgentRequireApproval = useEvalsStore((s) => s.toggleAgentRequireApproval);
  const agentRunsByConv = useEvalsStore((s) => s.agentRunsByConv);
  const activeAgentRunId = useEvalsStore((s) => s.activeAgentRunId);
  const activeAgentConvId = useEvalsStore((s) => s.activeAgentConvId);
  const agentSteeringQueue = useEvalsStore((s) => s.agentSteeringQueue);
  const pendingAgentApproval = useEvalsStore((s) => s.pendingAgentApproval);
  const enqueueAgentSteering = useEvalsStore((s) => s.enqueueAgentSteering);
  const withdrawAgentSteering = useEvalsStore((s) => s.withdrawAgentSteering);
  const resolveAgentApproval = useEvalsStore((s) => s.resolveAgentApproval);
  const cancelActiveAgentRun = useEvalsStore((s) => s.cancelActiveAgentRun);

  const selectedChatModel = useEvalsStore((s) => s.selectedChatModel);
  const setSelectedChatModel = useEvalsStore((s) => s.setSelectedChatModel);
  const models = useEvalsStore((s) => s.models);
  const skills = useEvalsStore((s) => s.skills);
  const evalTemplates = useEvalsStore((s) => s.evalTemplates);
  const tasks = useEvalsStore((s) => s.tasks);
  const selectTask = useEvalsStore((s) => s.selectTask);

  const sidebarPanelRef = useRef<ImperativePanelHandle>(null);
  const chatScrollRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const [inputValue, setInputValue] = useState('');
  const [attachmentsByRepo, setAttachmentsByRepo] = useState<Record<string, AttachmentItem[]>>({});
  const [slashOpen, setSlashOpen] = useState(false);
  const [slashTab, setSlashTab] = useState<'skill' | 'tpl'>('skill');
  const [modelPickerOpen, setModelPickerOpen] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [copiedMsgId, setCopiedMsgId] = useState<string | null>(null);
  const [approvalNote, setApprovalNote] = useState('');

  const handleCopyMsg = (msgId: string, text: string) => {
    navigator.clipboard?.writeText(text);
    setCopiedMsgId(msgId);
    setTimeout(() => {
      setCopiedMsgId((prev) => (prev === msgId ? null : prev));
    }, 1600);
  };

  const [contextMenu, setContextMenu] = useState<ContextMenuState | null>(null);
  const [renamingConvId, setRenamingConvId] = useState<string | null>(null);
  const [renameDraft, setRenameDraft] = useState('');

  // Project expand/collapse & "show more (>5 -> all)" state
  const [collapsedRepos, setCollapsedRepos] = useState<Record<string, boolean>>({});
  const [showAllConvsRepos, setShowAllConvsRepos] = useState<Record<string, boolean>>({});

  // Non-pinned project drag-reorder state
  const [dragRepoIdx, setDragRepoIdx] = useState<number | null>(null);
  const [dragOverRepoIdx, setDragOverRepoIdx] = useState<number | null>(null);

  const activeConv = conversations.find((c) => c.id === activeConversationId) || conversations[0];
  const activeRepo = repos.find((r) => r.id === activeConv?.repoId) || repos[0];
  const activeRepoKey = activeRepo?.id || repos[0]?.id || 'default';
  const attachments = attachmentsByRepo[activeRepoKey] || [];
  const setAttachments = (updater: AttachmentItem[] | ((prev: AttachmentItem[]) => AttachmentItem[])) => {
    setAttachmentsByRepo((map) => {
      const prev = map[activeRepoKey] || [];
      const next = typeof updater === 'function' ? updater(prev) : updater;
      return { ...map, [activeRepoKey]: next };
    });
  };
  const isCurrentConvStreaming = Boolean(activeConv?.messages.some((m) => m.isStreaming));
  const convRuntime = activeConv ? agentRunsByConv[activeConv.id] : undefined;
  const currentConvRunId =
    convRuntime?.runId ?? (activeAgentConvId === activeConv?.id ? activeAgentRunId : null);
  const currentConvApproval =
    convRuntime?.pendingApproval ?? (activeAgentConvId === activeConv?.id ? pendingAgentApproval : null);
  const canEnqueueSteering = Boolean(currentConvRunId);
  const visibleSteeringQueue = (
    convRuntime?.steeringQueue ?? (activeAgentConvId === activeConv?.id ? agentSteeringQueue : [])
  ).filter((q) => q.status !== 'cancelled');
  const enabledModels = models.filter((m) => m.enabled);
  const currentModelObj =
    models.find((m) => m.name === selectedChatModel) || enabledModels[0] || models[0];

  // Sync top-bar panel collapse button with ImperativePanelHandle
  useEffect(() => {
    const panel = sidebarPanelRef.current;
    if (!panel) return;
    if (sidebarCollapsed && !panel.isCollapsed()) {
      panel.collapse();
    } else if (!sidebarCollapsed && panel.isCollapsed()) {
      panel.expand();
    }
  }, [sidebarCollapsed]);

  const prevMsgCountRef = useRef<number>(activeConv?.messages.length || 0);

  // Auto-scroll smoothly only when new messages arrive or while streaming
  useEffect(() => {
    const el = chatScrollRef.current;
    if (!el || !activeConv) return;
    const isStreamingNow = activeConv.messages.some((m) => m.isStreaming);
    const countIncreased = activeConv.messages.length > prevMsgCountRef.current;
    prevMsgCountRef.current = activeConv.messages.length;

    if (isStreamingNow || countIncreased) {
      el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' });
    }
  }, [activeConv]);

  // Close floating popovers on outside click
  useEffect(() => {
    const closeAll = () => {
      setContextMenu(null);
      setModelPickerOpen(false);
    };
    window.addEventListener('click', closeAll);
    return () => window.removeEventListener('click', closeAll);
  }, []);

  const handleInputChange = (val: string) => {
    setInputValue(val);
    const trimmedEnd = val.slice(-1);
    if (trimmedEnd === '/') {
      setSlashTab('skill');
      setSlashOpen(true);
    } else if (trimmedEnd === '@') {
      setSlashTab('tpl');
      setSlashOpen(true);
    } else if (!val.includes('/') && !val.includes('@')) {
      setSlashOpen(false);
    }
  };

  const insertCommandToken = (prefix: '/' | '@', name: string) => {
    const cleaned = inputValue.replace(/[/@]$/, '');
    const next = `${cleaned}${prefix}${name} `;
    setInputValue(next);
    setSlashOpen(false);
    textareaRef.current?.focus();
  };

  const handleFilesSelected = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    const repoId = activeRepo?.id || repos[0]?.id || 'default';
    const uploaded: AttachmentItem[] = [];
    const failedNames: string[] = [];
    for (let idx = 0; idx < files.length; idx += 1) {
      const f = files[idx];
      try {
        const saved = await api.uploadAttachment(repoId, f);
        uploaded.push(saved);
      } catch (err) {
        const reason = err instanceof Error ? err.message : '上传失败';
        failedNames.push(`${f.name} (${reason})`);
      }
    }
    if (uploaded.length > 0) {
      setAttachmentsByRepo((map) => ({
        ...map,
        [repoId]: [...(map[repoId] || []), ...uploaded],
      }));
      onToast(`已上传并解析 ${uploaded.length} 个评测上下文文件`);
    }
    if (failedNames.length > 0) {
      onToast(`部分附件上传失败：${failedNames.join('；')}`);
    }
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  };

  const handleSend = () => {
    const trimmed = inputValue.trim();
    if (canEnqueueSteering) {
      if (!trimmed) return;
      void enqueueAgentSteering(trimmed).then((ok) => {
        if (ok) {
          onToast('已加入人机消息队列，将在 Agent 下一决策步实时注入');
        } else {
          onToast('当前会话已结束，无法入队');
        }
      });
      setInputValue('');
      setSlashOpen(false);
      return;
    }
    if (!trimmed && attachments.length === 0) return;
    sendAgentMessage(
      trimmed || '请结合所附文档对最新提交执行交叉评测并输出诊断报告。',
      attachments
    );
    setInputValue('');
    setAttachments([]);
    setSlashOpen(false);
  };

  const renderAttachmentIcon = (kind: AttachmentItem['kind']) => {
    if (kind === 'pdf') return <FileSpreadsheet className="w-3.5 h-3.5 text-[#DC2626]" />;
    if (kind === 'md') return <FileText className="w-3.5 h-3.5 text-purple" />;
    if (kind === 'image') return <ImageIcon className="w-3.5 h-3.5 text-teal" />;
    return <FileCode2 className="w-3.5 h-3.5 text-ink" />;
  };

  return (
    <div className="h-full w-full overflow-hidden relative">
      <PanelGroup direction="horizontal" autoSaveId="evals-agent-layout" className="h-full w-full">
        {/* ==================== LEFT SIDEBAR ==================== */}
        <Panel
          ref={sidebarPanelRef}
          defaultSize={19}
          minSize={15}
          maxSize={30}
          collapsible
          collapsedSize={0}
          className="bg-white flex flex-col h-full overflow-hidden"
        >
          <div className="flex flex-col h-full justify-between select-none">
            {/* Upper: Nav Items + 新建对话 Button + Project/Conversation Tree */}
            <div className="flex-1 overflow-y-auto px-3 pt-3.5 pb-2 space-y-4">
              {/* Functional Entries (NO container background behind counts!) */}
              <div className="space-y-1">
                <motion.button
                  type="button"
                  whileHover={{ x: 2 }}
                  whileTap={{ scale: 0.98 }}
                  onClick={() => openModal('templates', 'eval')}
                  className="w-full h-9 px-3 rounded-[9px] flex items-center justify-between text-xs font-bold text-ink hover:bg-subtle transition-colors cursor-pointer"
                >
                  <span className="flex items-center gap-2.5">
                    <Layers className="w-4 h-4 text-ink stroke-[2.1]" />
                    模板管理
                  </span>
                </motion.button>

                <motion.button
                  type="button"
                  whileHover={{ x: 2 }}
                  whileTap={{ scale: 0.98 }}
                  onClick={() => openModal('tasks')}
                  className="w-full h-9 px-3 rounded-[9px] flex items-center justify-between text-xs font-bold text-ink hover:bg-subtle transition-colors cursor-pointer"
                >
                  <span className="flex items-center gap-2.5">
                    <ListChecks className="w-4 h-4 text-ink stroke-[2.1]" />
                    任务记录
                  </span>
                  <span className="text-xs font-mono font-bold text-muted">
                    {tasks.length}
                  </span>
                </motion.button>

                <motion.button
                  type="button"
                  whileHover={{ x: 2 }}
                  whileTap={{ scale: 0.98 }}
                  onClick={() => openModal('repos')}
                  className="w-full h-9 px-3 rounded-[9px] flex items-center justify-between text-xs font-bold text-ink hover:bg-subtle transition-colors cursor-pointer"
                >
                  <span className="flex items-center gap-2.5">
                    <FolderGit2 className="w-4 h-4 text-ink stroke-[2.1]" />
                    仓库管理
                  </span>
                </motion.button>

                {/* Active Pink Keycap Button: 新建对话 + Standalone + on right (NO light background container!) */}
                <div className="pt-1.5">
                  <MemphisButton
                    variant="pink"
                    pill={false}
                    size="md"
                    onClick={() => {
                      const targetRepoId = activeRepo?.id || repos[0]?.id;
                      if (targetRepoId) {
                        setCollapsedRepos((prev) => ({ ...prev, [targetRepoId]: false }));
                        createConversation(targetRepoId);
                      }
                    }}
                    className="w-full justify-between px-3.5 rounded-[10px]"
                  >
                    <span className="font-black text-xs text-ink">新建对话</span>
                    <Plus className="w-4 h-4 text-ink stroke-[2.6]" />
                  </MemphisButton>
                </div>
              </div>

              {/* Project-Bound Conversations Tree */}
              <div className="space-y-2.5 pt-2 border-t border-borderLight">
                {repos.map((repo, rIdx) => {
                  const isPinned = Boolean(repo.pinned);
                  const isCollapsed = Boolean(collapsedRepos[repo.id]);
                  const showAll = Boolean(showAllConvsRepos[repo.id]);

                  const repoConvs = conversations
                    .filter((c) => c.repoId === repo.id)
                    .sort((a, b) => Number(Boolean(b.pinned)) - Number(Boolean(a.pinned)));

                  const visibleConvs = showAll
                    ? repoConvs
                    : repoConvs.slice(0, MAX_INITIAL_CONVS);
                  const hiddenCount = repoConvs.length - MAX_INITIAL_CONVS;

                  const canDropHere =
                    !isPinned &&
                    dragRepoIdx !== null &&
                    dragRepoIdx !== rIdx &&
                    !repos[dragRepoIdx]?.pinned;

                  return (
                    <motion.div
                      key={repo.id}
                      layout="position"
                      draggable={!isPinned}
                      onDragStart={(e) => {
                        if (isPinned) {
                          e.preventDefault();
                          return;
                        }
                        setDragRepoIdx(rIdx);
                      }}
                      onDragEnd={() => {
                        setDragRepoIdx(null);
                        setDragOverRepoIdx(null);
                      }}
                      onDragOver={(e) => {
                        if (!canDropHere) return;
                        e.preventDefault();
                        setDragOverRepoIdx(rIdx);
                      }}
                      onDragLeave={() => {
                        if (dragOverRepoIdx === rIdx) setDragOverRepoIdx(null);
                      }}
                      onDrop={(e) => {
                        e.preventDefault();
                        if (canDropHere && dragRepoIdx !== null) {
                          reorderRepos(dragRepoIdx, rIdx);
                          onToast(`已调整项目「${repo.name}」顺序`);
                        }
                        setDragRepoIdx(null);
                        setDragOverRepoIdx(null);
                      }}
                      className={cn(
                        'rounded-[10px] transition-colors',
                        dragOverRepoIdx === rIdx && canDropHere
                          ? 'bg-yellow-soft/70 ring-1 ring-ink'
                          : ''
                      )}
                    >
                      {/* Project Row Header: Click to Collapse/Expand + Right [NewChatBubble+ | ⋯] */}
                      <div
                        onClick={() =>
                          setCollapsedRepos((prev) => ({
                            ...prev,
                            [repo.id]: !isCollapsed,
                          }))
                        }
                        className="group h-8 px-1.5 rounded-[8px] hover:bg-subtle flex items-center justify-between gap-1 cursor-pointer"
                      >
                        <div className="flex items-center gap-1.5 min-w-0">
                          {isCollapsed ? (
                            <ChevronRight className="w-3.5 h-3.5 text-muted shrink-0" />
                          ) : (
                            <ChevronDown className="w-3.5 h-3.5 text-muted shrink-0" />
                          )}

                          {!isPinned && (
                            <span
                              title="拖拽调整未置顶项目顺序"
                              className="text-lightMuted group-hover:text-ink cursor-grab active:cursor-grabbing shrink-0"
                            >
                              <PixelDragGrip />
                            </span>
                          )}

                          <FolderGit2 className="w-3.5 h-3.5 text-ink shrink-0" />
                          <span className="text-xs font-black text-ink truncate">{repo.name}</span>
                          {isPinned && (
                            <span title="已置顶项目（位置锁定）" className="shrink-0">
                              <AngledPinIcon size={12} className="text-ink" />
                            </span>
                          )}
                        </div>

                        <div className="flex items-center gap-0.5 shrink-0">
                          <motion.button
                            type="button"
                            whileHover={{ scale: 1.12 }}
                            whileTap={{ scale: 0.88 }}
                            title={`在 ${repo.name} 下新建对话`}
                            onClick={(e) => {
                              e.stopPropagation();
                              setCollapsedRepos((prev) => ({ ...prev, [repo.id]: false }));
                              createConversation(repo.id);
                            }}
                            className="p-1 rounded-[6px] text-muted hover:text-ink hover:bg-white transition-colors cursor-pointer"
                          >
                            <NewChatBubbleIcon size={15} />
                          </motion.button>

                          <motion.button
                            type="button"
                            whileHover={{ scale: 1.12 }}
                            whileTap={{ scale: 0.88 }}
                            title="项目操作菜单"
                            onClick={(e) => {
                              e.stopPropagation();
                              const rect = e.currentTarget.getBoundingClientRect();
                              setContextMenu({
                                kind: 'repo',
                                targetId: repo.id,
                                x: Math.min(rect.left, window.innerWidth - 200),
                                y: rect.bottom + 6,
                              });
                            }}
                            className="p-1 rounded-[6px] text-muted hover:text-ink hover:bg-white transition-colors cursor-pointer"
                          >
                            <MoreHorizontal className="w-4 h-4" />
                          </motion.button>
                        </div>
                      </div>

                      {/* Collapsible Conversation List (Max 5 initially + One-click "展开更多") */}
                      <PushCollapse open={!isCollapsed}>
                        <div className="ml-3.5 pl-2.5 border-l-[1.5px] border-dashed border-slate-300 mt-1 space-y-1">
                          {repoConvs.length === 0 ? (
                            <div className="py-1.5 px-2 text-[11px] text-lightMuted">
                              暂无对话
                            </div>
                          ) : (
                            <>
                              {visibleConvs.map((conv) => {
                                const isActive = conv.id === activeConv?.id;
                                const isRenaming = renamingConvId === conv.id;
                                const convStreaming = conv.messages.some((m) => m.isStreaming);

                                return (
                                  <motion.div
                                    key={conv.id}
                                    layout="position"
                                    onClick={() => selectConversation(conv.id)}
                                    className={cn(
                                      'group h-8 px-2.5 rounded-[8px] flex items-center justify-between gap-1.5 text-xs transition-all cursor-pointer',
                                      isActive
                                        ? 'bg-pink-soft/85 border-[1.5px] border-ink font-bold text-ink shadow-memphis-press'
                                        : 'text-muted hover:text-ink hover:bg-subtle font-medium'
                                    )}
                                  >
                                    <div className="flex items-center gap-1.5 min-w-0 flex-1">
                                      {convStreaming && (
                                        <span className="w-2 h-2 rounded-full bg-pink border border-ink animate-ping shrink-0" />
                                      )}
                                      {conv.pinned && !isRenaming && (
                                        <AngledPinIcon size={12} className="text-ink shrink-0" />
                                      )}

                                      {isRenaming ? (
                                        <input
                                          autoFocus
                                          value={renameDraft}
                                          onClick={(e) => e.stopPropagation()}
                                          onChange={(e) => setRenameDraft(e.target.value)}
                                          onBlur={() => {
                                            if (renameDraft.trim()) {
                                              renameConversation(conv.id, renameDraft.trim());
                                            }
                                            setRenamingConvId(null);
                                          }}
                                          onKeyDown={(e) => {
                                            if (e.key === 'Enter') {
                                              if (renameDraft.trim()) {
                                                renameConversation(conv.id, renameDraft.trim());
                                              }
                                              setRenamingConvId(null);
                                            } else if (e.key === 'Escape') {
                                              setRenamingConvId(null);
                                            }
                                          }}
                                          className="w-full bg-white border border-ink rounded px-1.5 py-0.5 text-xs font-bold text-ink outline-none"
                                        />
                                      ) : (
                                        <span className="truncate">{conv.title}</span>
                                      )}
                                    </div>

                                    {!isRenaming && (
                                      <button
                                        type="button"
                                        title="对话操作菜单"
                                        onClick={(e) => {
                                          e.stopPropagation();
                                          const rect = e.currentTarget.getBoundingClientRect();
                                          setContextMenu({
                                            kind: 'conv',
                                            targetId: conv.id,
                                            x: Math.min(rect.left, window.innerWidth - 200),
                                            y: rect.bottom + 6,
                                          });
                                        }}
                                        className={cn(
                                          'p-0.5 rounded hover:bg-white/90 text-muted hover:text-ink transition-opacity cursor-pointer shrink-0',
                                          isActive
                                            ? 'opacity-100'
                                            : 'opacity-0 group-hover:opacity-100'
                                        )}
                                      >
                                        <MoreHorizontal className="w-3.5 h-3.5" />
                                      </button>
                                    )}
                                  </motion.div>
                                );
                              })}

                              {/* One-click "展开更多" expanding ALL remaining conversations at once! */}
                              {hiddenCount > 0 && !showAll && (
                                <motion.button
                                  type="button"
                                  whileHover={{ x: 2 }}
                                  whileTap={{ scale: 0.98 }}
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    setShowAllConvsRepos((prev) => ({
                                      ...prev,
                                      [repo.id]: true,
                                    }));
                                  }}
                                  className="w-full h-7 px-2.5 rounded-[7px] flex items-center gap-1 text-[11px] font-bold text-lightMuted hover:text-ink hover:bg-subtle/60 transition-colors cursor-pointer"
                                >
                                  <ChevronDown className="w-3 h-3" />
                                  <span>展开更多（还有 {hiddenCount} 条）</span>
                                </motion.button>
                              )}
                            </>
                          )}
                        </div>
                      </PushCollapse>
                    </motion.div>
                  );
                })}
              </div>
            </div>

            {/* Bottom Sidebar Actions: Clean borderless/containerless 模型 & 归档 */}
            <div className="px-4 py-3 flex items-center justify-between shrink-0">
              <motion.button
                type="button"
                whileHover={{ scale: 1.04 }}
                whileTap={{ scale: 0.94 }}
                onClick={() => openModal('models')}
                className="inline-flex items-center gap-1.5 text-xs font-bold text-muted hover:text-ink transition-colors cursor-pointer"
              >
                <Cpu className="w-4 h-4 stroke-[2]" />
                <span>模型</span>
              </motion.button>

              <motion.button
                type="button"
                whileHover={{ scale: 1.1 }}
                whileTap={{ scale: 0.92 }}
                title="归档管理"
                onClick={() => openModal('archive')}
                className="text-muted hover:text-ink transition-colors cursor-pointer"
              >
                <ArchiveBoxIcon size={17} />
              </motion.button>
            </div>
          </div>
        </Panel>

        <PixelResizeHandle direction="horizontal" />

        {/* ==================== MAIN CLEAN AGENT CHAT CANVAS (No secondary top bar, No dot-grid!) ==================== */}
        <Panel defaultSize={81} minSize={55} className="h-full flex flex-col bg-canvas relative">
          {/* Messages Stream Area */}
          <div
            ref={chatScrollRef}
            className="flex-1 overflow-y-auto px-6 py-7 space-y-6"
          >
            <div className="max-w-[840px] mx-auto space-y-6 pb-4">
              {activeConv?.messages.length === 0 && (
                <motion.div
                  initial={{ opacity: 0, y: 12 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={SPRING_MODAL}
                  className="bg-white border border-slate-200 rounded-[20px] p-7 text-center space-y-3 mt-12"
                >
                  <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-pink-soft/80 text-xs font-bold text-ink">
                    <Sparkles className="w-3.5 h-3.5" />
                    已绑定仓库 {activeRepo?.name}
                  </div>
                  <h3 className="text-base font-black text-ink">
                    输入评测需求、粘贴 Commit SHA，或输入 <code className="px-1.5 py-0.5 bg-subtle rounded border">/</code> 调用 Skill、<code className="px-1.5 py-0.5 bg-subtle rounded border">@</code> 引用评测模板
                  </h3>
                  <div className="flex flex-wrap items-center justify-center gap-2 pt-1">
                    {[
                      '复测最新提交 #f8c21e9 的并发扣款行锁死锁风险',
                      '使用 @feat/fix 提测模板 执行三层交叉验收',
                      '运行 /security-audit 扫描 SQL 注入与越权漏洞',
                    ].map((prompt) => (
                      <button
                        key={prompt}
                        type="button"
                        onClick={() => setInputValue(prompt)}
                        className="px-3 py-1.5 rounded-full bg-subtle hover:bg-slate-200/70 text-xs font-semibold text-ink transition-colors cursor-pointer"
                      >
                        {prompt}
                      </button>
                    ))}
                  </div>
                </motion.div>
              )}

              {activeConv?.messages.map((msg) => {
                const isCopied = copiedMsgId === msg.id;

                if (msg.role === 'user') {
                  return (
                    <motion.div
                      key={msg.id}
                      initial={{ opacity: 0, y: 10, scale: 0.985 }}
                      animate={{ opacity: 1, y: 0, scale: 1 }}
                      transition={SPRING_MODAL}
                      className="flex flex-col items-end"
                    >
                      <div className="max-w-[76%] bg-[#EBF0F5] rounded-[20px] rounded-tr-[6px] px-4 py-3 space-y-2">
                        {msg.attachments && msg.attachments.length > 0 && (
                          <div className="flex flex-wrap gap-2">
                            {msg.attachments.map((att) => (
                              <div
                                key={att.id}
                                className="inline-flex items-center gap-2 px-2.5 py-1.5 rounded-[10px] bg-white border border-slate-200/90 text-xs font-semibold text-ink"
                              >
                                {renderAttachmentIcon(att.kind)}
                                <span>{att.name}</span>
                                <span className="text-[10px] font-mono text-muted">{att.size}</span>
                              </div>
                            ))}
                          </div>
                        )}
                        <div className="selectable-text text-[13.5px] font-medium text-ink leading-relaxed">
                          {msg.content}
                        </div>
                      </div>

                      {/* Copy Action Below User Bubble */}
                      <div className="mt-1 pr-1 flex items-center">
                        <motion.button
                          type="button"
                          whileTap={{ scale: 0.92 }}
                          onClick={() => handleCopyMsg(msg.id, msg.content)}
                          title="复制消息内容"
                          className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-medium text-lightMuted hover:text-ink hover:bg-subtle/80 transition-colors cursor-pointer"
                        >
                          {isCopied ? (
                            <>
                              <Check className="w-3.5 h-3.5 text-[#16A34A]" />
                              <span className="text-[#16A34A]">已复制</span>
                            </>
                          ) : (
                            <>
                              <Copy className="w-3.5 h-3.5" />
                              <span>复制</span>
                            </>
                          )}
                        </motion.button>
                      </div>
                    </motion.div>
                  );
                }

                // Clean Agent Chat Bubble (No hard offset shadows, clean subtle bubble + Copy button underneath!)
                const copyPayload = [
                  msg.content,
                  msg.reportCard ? `\n[${msg.reportCard.verdict}] ${msg.reportCard.title}：${msg.reportCard.summary}` : '',
                ]
                  .filter(Boolean)
                  .join('\n');

                return (
                  <motion.div
                    key={msg.id}
                    initial={{ opacity: 0, y: 12 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={SPRING_MODAL}
                    className="flex flex-col items-start"
                  >
                    <div className="w-full bg-white border border-slate-200/90 rounded-[20px] rounded-tl-[6px] px-5 py-4 space-y-3.5">
                      {/* Agent Header */}
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-2.5">
                          <span className="px-2.5 py-0.5 rounded-full bg-pink-soft text-[11px] font-black text-ink">
                            EVALS Agent
                          </span>
                          <span className="text-xs font-medium text-muted">
                            {selectedChatModel} × DeepSeek-V4 Pro
                          </span>
                        </div>
                        {msg.isStreaming && (
                          <span className="inline-flex items-center gap-1.5 text-[11px] font-bold text-ink bg-yellow-soft px-2.5 py-0.5 rounded-full">
                            <PixelSpinner size={12} />
                            流式评测执行中...
                          </span>
                        )}
                      </div>

                      {/* 1. Collapsible Thinking Chain-of-Thought Block */}
                      {msg.thinking && (
                        <div className="rounded-[12px] bg-canvas border border-slate-200/80 overflow-hidden">
                          <button
                            type="button"
                            onClick={() => toggleMessageThinking(activeConv.id, msg.id)}
                            className="w-full px-3.5 py-2 flex items-center justify-between text-xs font-semibold text-muted hover:text-ink hover:bg-subtle/60 transition-colors cursor-pointer"
                          >
                            <span className="flex items-center gap-2">
                              {msg.isStreaming && !msg.thinkingDuration ? (
                                <PixelSpinner size={12} />
                              ) : msg.thinkingExpanded ? (
                                <ChevronDown className="w-3.5 h-3.5" />
                              ) : (
                                <ChevronRight className="w-3.5 h-3.5" />
                              )}
                              <span>
                                {msg.thinkingDuration
                                  ? `已深度思考 (${msg.thinkingDuration})`
                                  : '正在分析代码变更与编排沙箱策略...'}
                              </span>
                            </span>
                            <span className="text-[11px] text-lightMuted">
                              {msg.thinkingExpanded ? '收起思考' : '展开思考'}
                            </span>
                          </button>
                          <PushCollapse open={Boolean(msg.thinkingExpanded)}>
                            <div className="px-3.5 pb-3 pt-1 border-t border-dashed border-slate-200 selectable-text text-xs text-muted font-mono whitespace-pre-line leading-relaxed">
                              {msg.thinking}
                            </div>
                          </PushCollapse>
                        </div>
                      )}

                      {/* 2. Multi-Stage Pipeline Progress Block (Clean lightweight border, no hard shadow) */}
                      {msg.stages && msg.stages.length > 0 && (
                        <div className="rounded-[14px] bg-canvas border border-slate-200 p-3.5 space-y-2.5">
                          <div className="flex items-center justify-between text-xs">
                            <span className="font-bold text-ink">分层沙箱执行流水线</span>
                            <span className="text-[11px] text-lightMuted">
                              点击层级展开步骤明细
                            </span>
                          </div>

                          {msg.pixelStates && <SegmentedPixelProgress states={msg.pixelStates} />}

                          <div className="space-y-1.5 pt-0.5">
                            {msg.stages.map((st) => {
                              const dotBg =
                                st.status === 'done'
                                  ? 'bg-[#4ADE80]'
                                  : st.status === 'running'
                                  ? 'bg-yellow animate-pulse'
                                  : 'bg-slate-200';
                              return (
                                <div
                                  key={st.id}
                                  className="rounded-[10px] bg-white border border-slate-200/90 overflow-hidden"
                                >
                                  <button
                                    type="button"
                                    onClick={() => toggleMessageStage(activeConv.id, msg.id, st.id)}
                                    className="w-full px-3 py-2 flex items-center justify-between text-xs hover:bg-subtle/50 transition-colors cursor-pointer"
                                  >
                                    <div className="flex items-center gap-2 min-w-0">
                                      {st.expanded ? (
                                        <ChevronDown className="w-3.5 h-3.5 text-ink shrink-0" />
                                      ) : (
                                        <ChevronRight className="w-3.5 h-3.5 text-muted shrink-0" />
                                      )}
                                      <span
                                        className={cn(
                                          'w-2 h-2 rounded-full shrink-0',
                                          dotBg
                                        )}
                                      />
                                      <span className="font-mono font-semibold text-[11px] text-muted">
                                        {st.stageLabel}
                                      </span>
                                      <span className="font-bold text-ink truncate">{st.title}</span>
                                      <span className="px-2 py-0.5 rounded-full bg-subtle text-[10px] font-semibold text-muted">
                                        {st.modeTag}
                                      </span>
                                    </div>
                                    <span className="font-mono text-[11px] font-semibold text-muted shrink-0">
                                      {st.summaryText}
                                    </span>
                                  </button>

                                  <PushCollapse open={st.expanded}>
                                    <div className="ml-6 mr-3 mb-2.5 pl-3 border-l-[1.5px] border-dashed border-slate-300 space-y-1.5 pt-1">
                                      {st.items.map((it) => (
                                        <div
                                          key={it.id}
                                          className="flex items-center justify-between text-[11.5px] py-0.5"
                                        >
                                          <div className="flex items-center gap-2">
                                            <span
                                              className={cn(
                                                'w-2 h-2 rounded-full',
                                                it.status === 'done'
                                                  ? 'bg-[#4ADE80]'
                                                  : it.status === 'running'
                                                  ? 'bg-yellow animate-ping'
                                                  : 'bg-slate-200'
                                              )}
                                            />
                                            <span className="font-medium text-ink">{it.name}</span>
                                            <span className="text-[10.5px] text-lightMuted">
                                              [{it.mode}]
                                            </span>
                                          </div>
                                          <span className="font-mono text-[11px] text-muted">
                                            {it.status === 'running'
                                              ? '运行中...'
                                              : it.duration || '等待'}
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
                      )}

                      {/* 2.5 Inline Human-in-the-Loop Approval Gate Card */}
                      {msg.isStreaming && currentConvApproval && (
                          <div className="rounded-[12px] border-[1.5px] border-ink bg-yellow-soft/60 p-3.5 space-y-2.5">
                            <div className="flex items-start justify-between gap-3">
                              <div className="space-y-0.5 min-w-0">
                                <div className="flex items-center gap-1.5 text-xs font-black text-ink">
                                  <ShieldCheck className="w-4 h-4 text-ink shrink-0" />
                                  <span>人工审批门禁 · {currentConvApproval.title}</span>
                                </div>
                                <p className="text-[11.5px] text-muted">
                                  {currentConvApproval.summary}
                                </p>
                              </div>
                              <span className="px-2 py-0.5 rounded-full bg-yellow border border-ink text-[10px] font-bold text-ink shrink-0">
                                等待确认
                              </span>
                            </div>

                            {Array.isArray(currentConvApproval.payload?.layers) &&
                              currentConvApproval.payload.layers.length > 0 && (
                                <div className="flex flex-wrap items-center gap-1.5">
                                  {currentConvApproval.payload.layers.map((layer, lIdx) => (
                                    <span
                                      key={lIdx}
                                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-white border border-slate-300 text-[11px] font-mono text-ink"
                                    >
                                      <span className="text-[10px] font-bold text-muted">
                                        L{lIdx + 1}
                                      </span>
                                      {layer.join(' + ')}
                                    </span>
                                  ))}
                                </div>
                              )}

                            <div className="flex items-center gap-2">
                              <input
                                type="text"
                                value={approvalNote}
                                onChange={(e) => setApprovalNote(e.target.value)}
                                placeholder="可选：补充审批意见或驳回调度要求..."
                                className="selectable-text flex-1 h-8 px-2.5 rounded-[8px] bg-white border border-slate-300 text-xs text-ink placeholder:text-lightMuted outline-none focus:border-ink"
                              />
                              <button
                                type="button"
                                onClick={() => {
                                  const note = approvalNote.trim();
                                  setApprovalNote('');
                                  void resolveAgentApproval('approve', note);
                                  onToast('已批准执行评测流水线');
                                }}
                                className="h-8 px-3 rounded-[8px] bg-[#16A34A] hover:bg-[#15803D] text-white text-xs font-bold transition-colors cursor-pointer shrink-0"
                              >
                                批准执行
                              </button>
                              <button
                                type="button"
                                onClick={() => {
                                  const note = approvalNote.trim() || '请重新调整评测能力组合';
                                  setApprovalNote('');
                                  void resolveAgentApproval('reject', note);
                                  onToast('已驳回计划并通知 Agent 调整');
                                }}
                                className="h-8 px-3 rounded-[8px] bg-white hover:bg-red-50 border border-slate-300 hover:border-[#DC2626] text-[#DC2626] text-xs font-bold transition-colors cursor-pointer shrink-0"
                              >
                                驳回调整
                              </button>
                            </div>
                          </div>
                        )}

                      {/* 3. Live Streaming Markdown Content */}
                      {msg.content && (
                        <div className="relative">
                          <MarkdownRenderer content={msg.content} />
                          {msg.isStreaming && (
                            <span className="inline-block w-2 h-4 bg-[#2563EB] ml-1 align-middle animate-caret" />
                          )}
                        </div>
                      )}

                      {/* 4. Clean Enterprise Defect Diagnosis Card (No hard shadow) */}
                      {msg.reportCard && (
                        <motion.div
                          initial={{ opacity: 0, y: 6 }}
                          animate={{ opacity: 1, y: 0 }}
                          whileHover={{ scale: 1.005 }}
                          whileTap={{ scale: 0.995 }}
                          transition={SPRING_DAMPED}
                          onClick={() => {
                            if (msg.reportCard?.taskId) selectTask(msg.reportCard.taskId);
                            openModal('tasks');
                          }}
                          className="rounded-[12px] bg-canvas hover:bg-subtle/70 border border-slate-200 p-3.5 flex items-center justify-between gap-4 cursor-pointer transition-colors"
                        >
                          <div className="space-y-1 min-w-0">
                            <div className="flex items-center gap-2">
                              <FileText className="w-4 h-4 text-ink shrink-0" />
                              <span className="text-[13px] font-bold text-ink truncate">
                                {msg.reportCard.title}
                              </span>
                            </div>
                            <p className="text-xs text-muted line-clamp-2">{msg.reportCard.summary}</p>
                          </div>

                          <span
                            className={cn(
                              'px-3 py-1 rounded-full text-xs font-bold border shrink-0',
                              msg.reportCard.verdict.includes('BLOCK') ||
                                msg.reportCard.verdict.includes('ERROR')
                                ? 'bg-[#FEE2E2] text-[#DC2626] border-[#FCA5A5]'
                                : msg.reportCard.verdict.includes('SKIPPED') ||
                                    msg.reportCard.verdict.includes('WARN') ||
                                    msg.reportCard.verdict.includes('CANCELLED')
                                  ? 'bg-[#FEF3C7] text-[#B45309] border-[#FCD34D]'
                                  : 'bg-[#DCFCE7] text-[#15803D] border-[#86EFAC]'
                            )}
                          >
                            {msg.reportCard.verdict}
                          </span>
                        </motion.div>
                      )}
                    </div>

                    {/* Copy Action Below Agent Bubble */}
                    {!msg.isStreaming && (
                      <div className="mt-1 pl-1 flex items-center gap-2">
                        <motion.button
                          type="button"
                          whileTap={{ scale: 0.92 }}
                          onClick={() => handleCopyMsg(msg.id, copyPayload)}
                          title="复制回复内容"
                          className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-medium text-lightMuted hover:text-ink hover:bg-subtle/80 transition-colors cursor-pointer"
                        >
                          {isCopied ? (
                            <>
                              <Check className="w-3.5 h-3.5 text-[#16A34A]" />
                              <span className="text-[#16A34A]">已复制</span>
                            </>
                          ) : (
                            <>
                              <Copy className="w-3.5 h-3.5" />
                              <span>复制</span>
                            </>
                          )}
                        </motion.button>
                      </div>
                    )}
                  </motion.div>
                );
              })}
            </div>
          </div>

          {/* ==================== COMPOSER AREA + FLOATING SLASH/AT POPOVER ==================== */}
          <div className="px-6 pb-5 pt-2 shrink-0">
            <div className="max-w-[840px] mx-auto relative">
              {/* Floating `/ Skill | @ 模板` Command Popover */}
              <AnimatePresence>
                {slashOpen && (
                  <motion.div
                    initial={{ opacity: 0, y: 10, scale: 0.96 }}
                    animate={{ opacity: 1, y: 0, scale: 1 }}
                    exit={{ opacity: 0, y: 8, scale: 0.97 }}
                    transition={SPRING_MODAL}
                    className="absolute bottom-full mb-2.5 left-0 w-[380px] bg-white border-2 border-ink rounded-[14px] shadow-memphis-lg overflow-hidden z-30"
                  >
                    <div className="px-3 py-2 bg-canvas border-b border-borderLight flex items-center justify-between">
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => setSlashTab('skill')}
                          className={cn(
                            'px-2.5 py-1 rounded-full text-[11px] font-bold cursor-pointer transition-colors',
                            slashTab === 'skill'
                              ? 'bg-pink text-ink border border-ink'
                              : 'text-muted hover:text-ink'
                          )}
                        >
                          / 调用 Skill
                        </button>
                        <button
                          type="button"
                          onClick={() => setSlashTab('tpl')}
                          className={cn(
                            'px-2.5 py-1 rounded-full text-[11px] font-bold cursor-pointer transition-colors',
                            slashTab === 'tpl'
                              ? 'bg-yellow text-ink border border-ink'
                              : 'text-muted hover:text-ink'
                          )}
                        >
                          @ 引用模板
                        </button>
                      </div>
                      <button
                        type="button"
                        onClick={() => setSlashOpen(false)}
                        className="p-1 text-muted hover:text-ink cursor-pointer"
                      >
                        <X className="w-3.5 h-3.5" />
                      </button>
                    </div>

                    <div className="p-2 max-h-[210px] overflow-y-auto space-y-1">
                      {slashTab === 'skill'
                        ? skills.map((sk) => (
                            <button
                              key={sk.id}
                              type="button"
                              onClick={() => insertCommandToken('/', sk.name)}
                              className="w-full px-3 py-2 rounded-[9px] hover:bg-pink-soft/70 flex items-center justify-between text-left transition-colors cursor-pointer"
                            >
                              <span className="font-mono text-xs font-bold text-ink">
                                /{sk.name}
                              </span>
                              <span className="text-[11px] text-muted">{sk.desc}</span>
                            </button>
                          ))
                        : evalTemplates
                            .filter((t) => t.enabled)
                            .map((tpl) => (
                              <button
                                key={tpl.id}
                                type="button"
                                onClick={() => insertCommandToken('@', tpl.name)}
                                className="w-full px-3 py-2 rounded-[9px] hover:bg-yellow-soft/80 flex items-center justify-between text-left transition-colors cursor-pointer"
                              >
                                <span className="text-xs font-bold text-ink">@{tpl.name}</span>
                                <span className="text-[10.5px] font-mono text-muted">
                                  {tpl.hierarchyMode} · {tpl.evalMode}
                                </span>
                              </button>
                            ))}
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>

              {/* Live HITL Steering Queue Tray */}
              <AnimatePresence>
                {visibleSteeringQueue.length > 0 && (
                  <motion.div
                    initial={{ opacity: 0, y: 6 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: 4 }}
                    className="mb-2 rounded-[12px] bg-white border border-slate-200 px-3 py-2 space-y-1.5"
                  >
                    <div className="flex items-center justify-between text-[11px] font-bold text-muted">
                      <span className="inline-flex items-center gap-1.5 text-ink">
                        <ListPlus className="w-3.5 h-3.5 text-[#2563EB]" />
                        人机互动消息队列 ({visibleSteeringQueue.filter((q) => q.status === 'queued').length} 待注入 / {visibleSteeringQueue.length} 总计)
                      </span>
                      <span className="text-[10.5px] text-lightMuted">
                        Agent 将在下一工具或校验边界自动消费
                      </span>
                    </div>
                    <div className="space-y-1 max-h-[96px] overflow-y-auto">
                      {visibleSteeringQueue.map((item) => (
                        <div
                          key={item.id}
                          className="flex items-center justify-between gap-2 px-2.5 py-1 rounded-[8px] bg-canvas border border-slate-200 text-xs"
                        >
                          <div className="flex items-center gap-2 min-w-0">
                            <span
                              className={cn(
                                'px-1.5 py-0.5 rounded text-[10px] font-bold shrink-0',
                                item.status === 'consumed'
                                  ? 'bg-[#DCFCE7] text-[#15803D]'
                                  : 'bg-yellow-soft text-ink'
                              )}
                            >
                              {item.status === 'consumed' ? '已注入' : '排队中'}
                            </span>
                            <span className="text-ink truncate">{item.content}</span>
                          </div>
                          {item.status === 'queued' && (
                            <button
                              type="button"
                              onClick={() => void withdrawAgentSteering(item.id)}
                              title="撤回该条排队指令"
                              className="p-0.5 text-lightMuted hover:text-[#DC2626] cursor-pointer shrink-0"
                            >
                              <X className="w-3.5 h-3.5" />
                            </button>
                          )}
                        </div>
                      ))}
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>

              {/* Main Composer Box */}
              <div className="bg-white border border-slate-300 focus-within:border-slate-500 rounded-[20px] p-3.5 space-y-2 transition-colors">
                {/* Staged Attachments Tray */}
                <AnimatePresence>
                  {attachments.length > 0 && (
                    <motion.div
                      initial={{ height: 0, opacity: 0 }}
                      animate={{ height: 'auto', opacity: 1 }}
                      exit={{ height: 0, opacity: 0 }}
                      className="flex flex-wrap gap-2 overflow-hidden pb-1.5 border-b border-dashed border-borderLight"
                    >
                      {attachments.map((att) => (
                        <motion.div
                          key={att.id}
                          initial={{ scale: 0.85, opacity: 0 }}
                          animate={{ scale: 1, opacity: 1 }}
                          exit={{ scale: 0.85, opacity: 0 }}
                          transition={SPRING_DAMPED}
                          className="inline-flex items-center gap-2 px-2.5 py-1 rounded-[8px] bg-subtle border border-slate-200 text-xs font-semibold text-ink"
                        >
                          {renderAttachmentIcon(att.kind)}
                          <span className="max-w-[180px] truncate">{att.name}</span>
                          <span className="text-[10px] font-mono text-lightMuted">{att.size}</span>
                          <button
                            type="button"
                            onClick={() =>
                              setAttachments((prev) => prev.filter((x) => x.id !== att.id))
                            }
                            className="text-muted hover:text-[#DC2626] cursor-pointer"
                          >
                            <X className="w-3 h-3" />
                          </button>
                        </motion.div>
                      ))}
                    </motion.div>
                  )}
                </AnimatePresence>

                {/* Textarea */}
                <textarea
                  ref={textareaRef}
                  rows={2}
                  value={inputValue}
                  onChange={(e) => handleInputChange(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Escape' && slashOpen) {
                      e.preventDefault();
                      setSlashOpen(false);
                      return;
                    }
                    if (e.key === 'Enter' && !e.shiftKey) {
                      e.preventDefault();
                      handleSend();
                    }
                  }}
                  placeholder={
                    canEnqueueSteering
                      ? 'Agent 执行中：输入补充指令加入人机消息队列（Enter 入队，下一决策步注入）...'
                      : '描述评测目标，输入 / 调用 Skill，输入 @ 引用评测模板...'
                  }
                  className="selectable-text w-full resize-none bg-transparent text-[13.5px] text-ink placeholder:text-lightMuted outline-none leading-relaxed px-1"
                />

                {/* Bottom Toolbar: Borderless + & Borderless Model Selector on left; Mic & Send on right */}
                <div className="flex items-center justify-between pt-0.5">
                  <div className="flex items-center gap-1.5 relative">
                    <input
                      ref={fileInputRef}
                      type="file"
                      multiple
                      className="hidden"
                      onChange={(e) => handleFilesSelected(e.target.files)}
                    />
                    <motion.button
                      type="button"
                      whileHover={{ scale: 1.08 }}
                      whileTap={{ scale: 0.92 }}
                      onClick={() => fileInputRef.current?.click()}
                      title="上传附件文档"
                      className="w-8 h-8 rounded-[8px] flex items-center justify-center text-muted hover:text-ink hover:bg-subtle/70 transition-colors cursor-pointer"
                    >
                      <Plus className="w-[18px] h-[18px] stroke-[2.2]" />
                    </motion.button>

                    {/* Borderless Model Selector */}
                    <div className="relative">
                      <motion.button
                        type="button"
                        whileTap={{ scale: 0.97 }}
                        onClick={(e) => {
                          e.stopPropagation();
                          setModelPickerOpen((v) => !v);
                        }}
                        className="h-8 px-2.5 rounded-[8px] inline-flex items-center gap-1.5 text-xs font-bold text-ink hover:bg-subtle/70 transition-colors cursor-pointer"
                      >
                        <ProviderIcon provider={currentModelObj?.provider || 'claude'} size={15} />
                        <span>{selectedChatModel}</span>
                        <ChevronDown className="w-3.5 h-3.5 text-muted" />
                      </motion.button>

                      <AnimatePresence>
                        {modelPickerOpen && (
                          <motion.div
                            initial={{ opacity: 0, y: 8, scale: 0.95 }}
                            animate={{ opacity: 1, y: 0, scale: 1 }}
                            exit={{ opacity: 0, y: 6, scale: 0.96 }}
                            transition={SPRING_MODAL}
                            onClick={(e) => e.stopPropagation()}
                            className="absolute bottom-full mb-2 left-0 w-[240px] bg-white border-2 border-ink rounded-[12px] shadow-memphis-lg p-1.5 z-40 space-y-0.5"
                          >
                            <div className="px-2.5 py-1 text-[10px] font-bold text-lightMuted flex items-center justify-between">
                              <span>对话主模型</span>
                              <button
                                type="button"
                                onClick={() => {
                                  setModelPickerOpen(false);
                                  openModal('models');
                                }}
                                className="text-ink underline cursor-pointer"
                              >
                                管理模型
                              </button>
                            </div>
                            {enabledModels.map((m) => (
                              <button
                                key={m.id}
                                type="button"
                                onClick={() => {
                                  setSelectedChatModel(m.name);
                                  setModelPickerOpen(false);
                                }}
                                className={cn(
                                  'w-full px-2.5 py-1.5 rounded-[8px] flex items-center justify-between text-xs font-bold cursor-pointer transition-colors',
                                  m.name === selectedChatModel
                                    ? 'bg-yellow-soft border border-ink text-ink'
                                    : 'text-ink hover:bg-subtle'
                                )}
                              >
                                <span className="flex items-center gap-2 truncate">
                                  <ProviderIcon provider={m.provider} size={15} />
                                  <span className="truncate">{m.name}</span>
                                </span>
                                <span className="text-[10px] text-lightMuted">
                                  {m.providerLabel}
                                </span>
                              </button>
                            ))}
                          </motion.div>
                        )}
                      </AnimatePresence>
                    </div>

                    {/* Optional Human-in-the-Loop Approval Gate Toggle */}
                    <button
                      type="button"
                      onClick={() => {
                        toggleAgentRequireApproval();
                        onToast(
                          !agentRequireApproval
                            ? '已开启人工审批门禁：Agent 启动评测流水线前将暂停等待确认'
                            : '已切换为全自动执行模式'
                        );
                      }}
                      title="开启后，Agent 调用评测流水线前会暂停等待人工批准或驳回"
                      className={cn(
                        'h-7 px-2 rounded-[8px] inline-flex items-center gap-1 text-[11px] font-bold border transition-colors cursor-pointer',
                        agentRequireApproval
                          ? 'bg-yellow-soft border-ink text-ink'
                          : 'bg-transparent border-transparent text-muted hover:text-ink hover:bg-subtle/70'
                      )}
                    >
                      <ShieldCheck className="w-3.5 h-3.5" />
                      <span>人工审批</span>
                    </button>
                  </div>

                  {/* Right: Voice Mic + Optional Stop + Send/Enqueue Circle */}
                  <div className="flex items-center gap-1.5">
                    {isCurrentConvStreaming && (
                      <motion.button
                        type="button"
                        whileTap={{ scale: 0.92 }}
                        onClick={() => {
                          void cancelActiveAgentRun();
                          onToast('已发送中止指令');
                        }}
                        title="中止当前 Agent 执行"
                        className="h-8 px-2.5 rounded-full bg-ink text-white hover:bg-slate-800 inline-flex items-center gap-1 text-[11px] font-bold transition-colors cursor-pointer"
                      >
                        <Square className="w-3 h-3 fill-current" />
                        <span>中止</span>
                      </motion.button>
                    )}

                    <motion.button
                      type="button"
                      whileTap={{ scale: 0.9 }}
                      onClick={() => {
                        const SpeechRecognitionCtor =
                          (window as unknown as Record<string, unknown>).SpeechRecognition ||
                          (window as unknown as Record<string, unknown>).webkitSpeechRecognition;
                        if (!SpeechRecognitionCtor) {
                          onToast('当前浏览器不支持原生语音听写，请直接输入评测指令');
                          return;
                        }
                        setIsRecording((r) => !r);
                      }}
                      title="语音输入"
                      className={cn(
                        'w-8 h-8 rounded-full flex items-center justify-center transition-colors cursor-pointer',
                        isRecording
                          ? 'bg-pink text-ink animate-pulse'
                          : 'text-muted hover:text-ink hover:bg-subtle/70'
                      )}
                    >
                      <Mic className="w-4 h-4" />
                    </motion.button>

                    {(() => {
                      const canSend = inputValue.trim().length > 0 || attachments.length > 0;
                      return (
                        <motion.button
                          type="button"
                          disabled={!canSend}
                          onClick={handleSend}
                          animate={{
                            scale: canSend ? 1 : 0.96,
                            backgroundColor: canSend ? '#2563EB' : '#E2E8F0',
                          }}
                          whileHover={canSend ? { scale: 1.06 } : undefined}
                          whileTap={canSend ? { scale: 0.92 } : undefined}
                          transition={SPRING_DAMPED}
                          title={
                            canEnqueueSteering
                              ? '加入人机消息队列 (Enter)'
                              : '发送评测指令 (Enter)'
                          }
                          className={cn(
                            'w-8 h-8 rounded-full flex items-center justify-center transition-colors',
                            canSend
                              ? 'text-white cursor-pointer'
                              : 'text-slate-400 cursor-not-allowed'
                          )}
                        >
                          {canEnqueueSteering ? (
                            <ListPlus className="w-4 h-4 stroke-[2.4]" />
                          ) : (
                            <ArrowUp className="w-4 h-4 stroke-[2.6]" />
                          )}
                        </motion.button>
                      );
                    })()}
                  </div>
                </div>
              </div>
            </div>
          </div>
        </Panel>
      </PanelGroup>

      {/* ==================== SIDEBAR CONTEXT MENUS ==================== */}
      <AnimatePresence>
        {contextMenu && (
          <motion.div
            initial={{ opacity: 0, scale: 0.92, y: -4 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.94, y: -4 }}
            transition={{ type: 'spring', stiffness: 520, damping: 30 }}
            style={{ left: contextMenu.x, top: contextMenu.y }}
            onClick={(e) => e.stopPropagation()}
            className="fixed z-50 w-[184px] bg-white text-ink border-2 border-ink rounded-[14px] shadow-memphis-lg p-1.5 text-xs font-bold select-none"
          >
            {contextMenu.kind === 'conv' ? (
              <>
                {/* 对话菜单：置顶 / 重命名 / 归档 / 删除 */}
                <button
                  type="button"
                  onClick={() => {
                    togglePinConversation(contextMenu.targetId);
                    setContextMenu(null);
                  }}
                  className="w-full px-3 py-2 rounded-[8px] hover:bg-subtle flex items-center gap-2.5 cursor-pointer transition-colors"
                >
                  <AngledPinIcon size={15} />
                  <span>
                    {conversations.find((c) => c.id === contextMenu.targetId)?.pinned
                      ? '取消置顶'
                      : '置顶'}
                  </span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    const target = conversations.find((c) => c.id === contextMenu.targetId);
                    setRenameDraft(target?.title || '');
                    setRenamingConvId(contextMenu.targetId);
                    setContextMenu(null);
                  }}
                  className="w-full px-3 py-2 rounded-[8px] hover:bg-subtle flex items-center gap-2.5 cursor-pointer transition-colors"
                >
                  <RenamePencilIcon size={15} />
                  <span>重命名</span>
                </button>
                <div className="my-1 border-t border-borderLight" />
                <button
                  type="button"
                  onClick={() => {
                    archiveConversation(contextMenu.targetId);
                    onToast('对话已移入独立归档空间');
                    setContextMenu(null);
                  }}
                  className="w-full px-3 py-2 rounded-[8px] hover:bg-subtle flex items-center gap-2.5 cursor-pointer transition-colors"
                >
                  <ArchiveBoxIcon size={15} />
                  <span>归档</span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    deleteConversation(contextMenu.targetId);
                    onToast('已删除该对话记录');
                    setContextMenu(null);
                  }}
                  className="w-full px-3 py-2 rounded-[8px] hover:bg-[#FEE2E2]/60 text-[#DC2626] flex items-center gap-2.5 cursor-pointer transition-colors"
                >
                  <Trash2 className="w-[15px] h-[15px]" />
                  <span>删除</span>
                </button>
              </>
            ) : (
              <>
                {/* 项目菜单：置顶 / 归档 / 删除 */}
                <button
                  type="button"
                  onClick={() => {
                    togglePinRepo(contextMenu.targetId);
                    setContextMenu(null);
                  }}
                  className="w-full px-3 py-2 rounded-[8px] hover:bg-subtle flex items-center gap-2.5 cursor-pointer transition-colors"
                >
                  <AngledPinIcon size={15} />
                  <span>
                    {repos.find((r) => r.id === contextMenu.targetId)?.pinned
                      ? '取消置顶'
                      : '置顶'}
                  </span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    archiveWholeRepo(contextMenu.targetId);
                    onToast('项目及关联对话已整体归档');
                    setContextMenu(null);
                  }}
                  className="w-full px-3 py-2 rounded-[8px] hover:bg-subtle flex items-center gap-2.5 cursor-pointer transition-colors"
                >
                  <ArchiveBoxIcon size={15} />
                  <span>归档</span>
                </button>
                <div className="my-1 border-t border-borderLight" />
                <button
                  type="button"
                  onClick={() => {
                    requestDeleteRepo(contextMenu.targetId);
                    setContextMenu(null);
                  }}
                  className="w-full px-3 py-2 rounded-[8px] hover:bg-[#FEE2E2]/60 text-[#DC2626] flex items-center gap-2.5 cursor-pointer transition-colors"
                >
                  <Trash2 className="w-[15px] h-[15px]" />
                  <span>删除</span>
                </button>
              </>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};
