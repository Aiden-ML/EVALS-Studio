import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  ChevronDown,
  ChevronRight,
  FolderGit2,
  MessageSquare,
  RotateCcw,
  Search,
  Trash2,
} from 'lucide-react';
import { useEvalsStore } from '../../store/useEvalsStore';
import { ArchiveBoxIcon, PixelSearchIcon } from '../icons/BrandAndPixelIcons';
import {
  MemphisButton,
  MemphisModal,
  ModalCloseButton,
  PushCollapse,
  SegmentedTabs,
} from '../ui/MemphisPrimitives';

/**
 * 弹窗 05-A: 归档管理
 * - 独立搜索（严格不与活跃搜索互通！）
 * - 项目卡片头 + 左侧竖向虚线展开无边框对话行（拒绝沉重卡中卡！）
 */
export const ArchiveModal: React.FC<{ onToast: (msg: string) => void }> = ({ onToast }) => {
  const activeModal = useEvalsStore((s) => s.activeModal);
  const closeModal = useEvalsStore((s) => s.closeModal);
  const archivedGroups = useEvalsStore((s) => s.archivedGroups);
  const toggleArchiveGroupExpand = useEvalsStore((s) => s.toggleArchiveGroupExpand);
  const restoreArchivedRepo = useEvalsStore((s) => s.restoreArchivedRepo);
  const deleteArchivedRepo = useEvalsStore((s) => s.deleteArchivedRepo);
  const restoreArchivedChat = useEvalsStore((s) => s.restoreArchivedChat);
  const deleteArchivedChat = useEvalsStore((s) => s.deleteArchivedChat);

  const open = activeModal === 'archive';
  const [archiveQuery, setArchiveQuery] = useState('');

  const filteredGroups = useMemo(() => {
    if (!archiveQuery.trim()) return archivedGroups;
    const q = archiveQuery.toLowerCase();
    return archivedGroups
      .map((g) => ({
        ...g,
        conversations: g.conversations.filter(
          (c) =>
            c.title.toLowerCase().includes(q) || g.repoName.toLowerCase().includes(q)
        ),
      }))
      .filter(
        (g) => g.repoName.toLowerCase().includes(q) || g.conversations.length > 0
      );
  }, [archivedGroups, archiveQuery]);

  return (
    <MemphisModal open={open} onClose={closeModal} maxWidth="max-w-[760px]" heightClass="h-[620px] max-h-[86vh]">
      <div className="h-[56px] px-5 bg-white border-b-2 border-ink flex items-center justify-between shrink-0">
        <div className="flex items-center gap-2.5">
          <ArchiveBoxIcon size={18} />
          <span className="text-base font-black text-ink">归档管理</span>
          <span className="px-2.5 py-0.5 rounded-full bg-subtle border border-borderLight text-[10.5px] font-bold text-muted">
            独立归档空间 · 不与全局活跃搜索互通
          </span>
        </div>
        <ModalCloseButton onClick={closeModal} />
      </div>

      {/* Independent Archive Search Bar */}
      <div className="px-5 py-3 bg-canvas border-b border-borderLight shrink-0">
        <div className="relative">
          <Search className="w-3.5 h-3.5 text-lightMuted absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            value={archiveQuery}
            onChange={(e) => setArchiveQuery(e.target.value)}
            placeholder="仅在归档项目与归档对话内检索..."
            className="selectable-text w-full h-9 pl-9 pr-3 rounded-full bg-white border-[1.5px] border-ink text-xs text-ink outline-none"
          />
        </div>
      </div>

      {/* Project Header Cards + Vertical-Dashed Borderless Chat Rows */}
      <div className="flex-1 overflow-y-auto p-5 space-y-3 bg-pixel-grid">
        {filteredGroups.length === 0 ? (
          <div className="py-16 text-center text-xs text-lightMuted bg-white border border-dashed border-borderLight rounded-[12px]">
            暂无匹配的归档记录
          </div>
        ) : (
          filteredGroups.map((grp) => (
            <div key={grp.repoId} className="space-y-1.5">
              {/* Project Header Card */}
              <div className="px-4 py-2.5 rounded-[12px] bg-white border-2 border-ink shadow-memphis-sm flex items-center justify-between gap-3">
                <button
                  type="button"
                  onClick={() => toggleArchiveGroupExpand(grp.repoId)}
                  className="flex items-center gap-2 text-left cursor-pointer"
                >
                  {grp.expanded ? (
                    <ChevronDown className="w-4 h-4 text-ink" />
                  ) : (
                    <ChevronRight className="w-4 h-4 text-muted" />
                  )}
                  <FolderGit2 className="w-4 h-4 text-ink" />
                  <span className="text-xs font-black text-ink">{grp.repoName}</span>
                  <span className="px-2 py-0.5 rounded-full bg-subtle border border-borderLight text-[10px] font-bold text-muted">
                    {grp.wholeRepoArchived ? '整仓归档' : '仅部分对话归档'} · {grp.conversations.length}
                  </span>
                </button>

                <div className="flex items-center gap-1.5">
                  <MemphisButton
                    variant="teal"
                    size="xs"
                    onClick={() => {
                      restoreArchivedRepo(grp.repoId);
                      onToast(`已恢复项目「${grp.repoName}」下的全部归档对话`);
                    }}
                  >
                    <RotateCcw className="w-3 h-3" /> 整组恢复
                  </MemphisButton>
                  <MemphisButton
                    variant="white"
                    size="xs"
                    onClick={() => {
                      deleteArchivedRepo(grp.repoId);
                      onToast(`已彻底清理「${grp.repoName}」归档组`);
                    }}
                    className="text-[#DC2626]"
                  >
                    <Trash2 className="w-3 h-3" />
                  </MemphisButton>
                </div>
              </div>

              {/* Vertical-Dashed Borderless Chat Rows */}
              <PushCollapse open={grp.expanded}>
                <div className="ml-5 pl-4 border-l-[1.5px] border-dashed border-slate-400 space-y-1 py-1">
                  {grp.conversations.map((c) => (
                    <div
                      key={c.id}
                      className="px-3 py-2 rounded-[8px] hover:bg-white/90 flex items-center justify-between gap-3 transition-colors"
                    >
                      <div className="flex items-center gap-2 min-w-0">
                        <MessageSquare className="w-3.5 h-3.5 text-muted shrink-0" />
                        <span className="text-xs font-semibold text-ink truncate">{c.title}</span>
                        <span className="text-[10.5px] font-mono text-lightMuted">
                          归档于 {c.archivedDate}
                        </span>
                      </div>

                      <div className="flex items-center gap-2 text-[11px] font-bold shrink-0">
                        <button
                          type="button"
                          onClick={() => {
                            restoreArchivedChat(grp.repoId, c.id);
                            onToast(`已将对话「${c.title}」恢复至侧栏`);
                          }}
                          className="text-ink hover:underline cursor-pointer"
                        >
                          恢复
                        </button>
                        <button
                          type="button"
                          onClick={() => deleteArchivedChat(grp.repoId, c.id)}
                          className="text-[#DC2626] hover:underline cursor-pointer"
                        >
                          删除
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </PushCollapse>
            </div>
          ))
        )}
      </div>
    </MemphisModal>
  );
};

/**
 * 弹窗 05-B: 全局搜索浮窗 (⌘K) — 仅搜索活跃仓库、对话与消息内容，严格排除已归档内容！
 */
export const GlobalSearchModal: React.FC = () => {
  const activeModal = useEvalsStore((s) => s.activeModal);
  const closeModal = useEvalsStore((s) => s.closeModal);
  const openModal = useEvalsStore((s) => s.openModal);
  const repos = useEvalsStore((s) => s.repos);
  const conversations = useEvalsStore((s) => s.conversations);
  const selectConversation = useEvalsStore((s) => s.selectConversation);
  const setMode = useEvalsStore((s) => s.setMode);

  const open = activeModal === 'search';
  const [scope, setScope] = useState<'ALL' | 'REPO' | 'CONV' | 'MSG'>('ALL');
  const [q, setQ] = useState('');

  const results = useMemo(() => {
    const kw = q.trim().toLowerCase();
    const list: {
      id: string;
      kind: '仓库' | '对话' | '消息内容';
      title: string;
      sub: string;
      onPick: () => void;
    }[] = [];

    if (scope === 'ALL' || scope === 'REPO') {
      repos.forEach((r) => {
        if (!kw || r.name.toLowerCase().includes(kw) || r.address.toLowerCase().includes(kw)) {
          list.push({
            id: `r-${r.id}`,
            kind: '仓库',
            title: r.name,
            sub: `${r.type} · ${r.address}`,
            onPick: () => openModal('repos'),
          });
        }
      });
    }

    if (scope === 'ALL' || scope === 'CONV') {
      conversations.forEach((c) => {
        if (!kw || c.title.toLowerCase().includes(kw)) {
          const rp = repos.find((r) => r.id === c.repoId);
          list.push({
            id: `c-${c.id}`,
            kind: '对话',
            title: c.title,
            sub: `${rp?.name || 'project'} · 更新于 ${c.updatedAt}`,
            onPick: () => {
              setMode('agent');
              selectConversation(c.id);
              closeModal();
            },
          });
        }
      });
    }

    if (scope === 'ALL' || scope === 'MSG') {
      conversations.forEach((c) => {
        c.messages.forEach((m) => {
          if (kw && m.content.toLowerCase().includes(kw)) {
            list.push({
              id: `m-${m.id}`,
              kind: '消息内容',
              title: c.title,
              sub: m.content.slice(0, 72) + '...',
              onPick: () => {
                setMode('agent');
                selectConversation(c.id);
                closeModal();
              },
            });
          }
        });
      });
    }

    return list;
  }, [q, scope, repos, conversations, openModal, setMode, selectConversation, closeModal]);

  return (
    <MemphisModal open={open} onClose={closeModal} maxWidth="max-w-[660px]" heightClass="h-[500px] max-h-[82vh]">
      <div className="p-4 border-b-2 border-ink bg-white flex items-center gap-3 shrink-0">
        <PixelSearchIcon size={20} />
        <input
          autoFocus
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="搜索活跃仓库、评测对话标题或消息正文 (不包含归档内容)..."
          className="selectable-text flex-1 text-sm font-bold text-ink placeholder:text-lightMuted outline-none"
        />
        <ModalCloseButton onClick={closeModal} />
      </div>

      <div className="px-4 py-2 bg-canvas border-b border-borderLight flex items-center justify-between shrink-0">
        <SegmentedTabs
          id="global-search-scope"
          size="sm"
          activeColor="pink"
          value={scope}
          onChange={setScope}
          options={[
            { value: 'ALL', label: '全部' },
            { value: 'REPO', label: '仓库' },
            { value: 'CONV', label: '对话' },
            { value: 'MSG', label: '消息内容' },
          ]}
        />
        <span className="text-[11px] font-mono text-lightMuted">ESC 关闭</span>
      </div>

      <div className="flex-1 overflow-y-auto p-3 space-y-1.5 bg-white">
        {results.length === 0 ? (
          <div className="py-12 text-center text-xs text-lightMuted">无匹配的活跃记录</div>
        ) : (
          results.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={item.onPick}
              className="w-full px-3.5 py-2.5 rounded-[10px] hover:bg-yellow-soft/75 border border-transparent hover:border-ink flex items-center justify-between gap-3 text-left transition-colors cursor-pointer"
            >
              <div className="min-w-0">
                <div className="text-xs font-black text-ink truncate">{item.title}</div>
                <div className="text-[11px] text-muted truncate mt-0.5">{item.sub}</div>
              </div>
              <span className="px-2 py-0.5 rounded-full bg-subtle border border-borderLight text-[10px] font-bold text-ink shrink-0">
                {item.kind}
              </span>
            </button>
          ))
        )}
      </div>
    </MemphisModal>
  );
};

/**
 * 弹窗 05-C: 删除项目二次确认弹窗（双向同步解绑警告）
 */
export const DeleteRepoConfirmModal: React.FC<{ onToast: (msg: string) => void }> = ({
  onToast,
}) => {
  const activeModal = useEvalsStore((s) => s.activeModal);
  const pendingDeleteRepoId = useEvalsStore((s) => s.pendingDeleteRepoId);
  const repos = useEvalsStore((s) => s.repos);
  const confirmDeleteRepo = useEvalsStore((s) => s.confirmDeleteRepo);
  const closeModal = useEvalsStore((s) => s.closeModal);

  const open = activeModal === 'deleteRepoConfirm' && Boolean(pendingDeleteRepoId);
  const targetRepo = repos.find((r) => r.id === pendingDeleteRepoId);

  return (
    <MemphisModal open={open} onClose={closeModal} maxWidth="max-w-[460px]" heightClass="h-auto">
      <div className="p-6 space-y-4 bg-white">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-[10px] bg-[#FEE2E2] border-2 border-ink flex items-center justify-center text-[#DC2626] shrink-0">
            <AlertTriangle className="w-5 h-5" />
          </div>
          <div>
            <h3 className="text-base font-black text-ink">
              确认移除项目「{targetRepo?.name}」？
            </h3>
            <p className="text-xs text-muted mt-0.5">侧栏项目分组与仓库管理双向同步</p>
          </div>
        </div>

        <div className="rounded-[10px] bg-[#FEF2F2] border border-[#FECACA] p-3.5 text-xs text-[#991B1B] leading-relaxed space-y-1">
          <p className="font-bold">此操作将同步移除：</p>
          <p>1. 仓库管理中的「{targetRepo?.name}」绑定记录；</p>
          <p>2. 左侧边栏该项目下的活跃对话列表。</p>
          <p className="text-[#15803D] font-semibold pt-1">
            ✓ 本地磁盘源代码与已落盘的 Markdown 评测报告文件不受影响。
          </p>
        </div>

        <div className="flex justify-end gap-2.5 pt-2">
          <MemphisButton variant="white" size="md" onClick={closeModal}>
            取消
          </MemphisButton>
          <MemphisButton
            variant="danger"
            size="md"
            onClick={() => {
              confirmDeleteRepo();
              onToast(`已同步解绑并移除项目「${targetRepo?.name}」`);
            }}
          >
            确认同步删除
          </MemphisButton>
        </div>
      </div>
    </MemphisModal>
  );
};
