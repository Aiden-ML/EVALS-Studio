import React, { useMemo, useState } from 'react';
import { Panel, PanelGroup } from 'react-resizable-panels';
import {
  Check,
  Edit3,
  FolderGit2,
  FolderOpen,
  GitBranch,
  Globe,
  Plus,
  RefreshCw,
  Search,
  Trash2,
} from 'lucide-react';
import { RepoItem, useEvalsStore } from '../../store/useEvalsStore';
import { GitHubCommitList } from '../shared/GitHubCommitList';
import {
  cn,
  MemphisButton,
  MemphisModal,
  ModalCloseButton,
  PixelResizeHandle,
  PushCollapse,
} from '../ui/MemphisPrimitives';

/** Interactive SVG Git Branch Topology (Strictly shown ONLY in Repo Management per user spec!) */
const GitTopologyGraph: React.FC<{
  repo: RepoItem;
  activeBranch: string;
  onSelectBranch: (b: string) => void;
}> = ({ repo, activeBranch, onSelectBranch }) => {
  return (
    <div className="bg-white border-[1.5px] border-ink rounded-[12px] p-3.5 shadow-memphis-sm space-y-2.5">
      <div className="flex items-center justify-between">
        <span className="text-xs font-black text-ink flex items-center gap-1.5">
          <GitBranch className="w-3.5 h-3.5 text-ink" />
          Git 分支拓扑 ({repo.name})
        </span>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => onSelectBranch('ALL')}
            className={cn(
              'px-2 py-0.5 rounded-full text-[10px] font-bold border cursor-pointer',
              activeBranch === 'ALL'
                ? 'bg-ink text-white border-ink'
                : 'bg-subtle text-muted border-borderLight'
            )}
          >
            全部分支
          </button>
          {repo.branches.map((b) => (
            <button
              key={b}
              type="button"
              onClick={() => onSelectBranch(b)}
              className={cn(
                'px-2 py-0.5 rounded-full font-mono text-[10px] font-bold border cursor-pointer',
                activeBranch === b
                  ? 'bg-yellow text-ink border-ink'
                  : 'bg-white text-ink border-borderLight hover:bg-subtle'
              )}
            >
              {b}
            </button>
          ))}
        </div>
      </div>

      {/* Clean SVG Branch Lanes */}
      <svg viewBox="0 0 540 108" className="w-full h-[104px] block select-none">
        {/* Main lane (Teal) */}
        <line x1="36" y1="78" x2="500" y2="78" stroke="#0F172A" strokeWidth="2.5" />
        {/* Feature branch curve (Pink) */}
        <path
          d="M 120 78 C 155 78, 160 32, 195 32 L 455 32"
          fill="none"
          stroke="#FF71CE"
          strokeWidth="2.8"
        />
        {/* Fix branch merge curve (Purple) */}
        <path
          d="M 210 78 C 235 78, 245 55, 275 55 L 365 55 C 390 55, 398 78, 420 78"
          fill="none"
          stroke="#6A7BB4"
          strokeWidth="2.2"
          strokeDasharray="4 3"
        />

        {/* Main nodes */}
        <circle cx="65" cy="78" r="6" fill="#86CCCA" stroke="#0F172A" strokeWidth="2" />
        <circle cx="120" cy="78" r="6" fill="#86CCCA" stroke="#0F172A" strokeWidth="2" />
        <circle cx="210" cy="78" r="6" fill="#86CCCA" stroke="#0F172A" strokeWidth="2" />
        <circle cx="420" cy="78" r="6" fill="#86CCCA" stroke="#0F172A" strokeWidth="2" />
        <text x="36" y="99" fontSize="10" fontWeight="700" fill="#475569" fontFamily="monospace">
          main
        </text>
        <text x="404" y="99" fontSize="10" fontWeight="700" fill="#0F172A" fontFamily="monospace">
          #d12b18e
        </text>

        {/* Feature nodes */}
        <circle cx="250" cy="32" r="6" fill="#FF71CE" stroke="#0F172A" strokeWidth="2" />
        <circle cx="355" cy="32" r="6" fill="#FF71CE" stroke="#0F172A" strokeWidth="2" />
        <circle cx="455" cy="32" r="7.5" fill="#FFCE5C" stroke="#0F172A" strokeWidth="2.2" />
        <text x="190" y="18" fontSize="10" fontWeight="700" fill="#0F172A" fontFamily="monospace">
          {repo.branches[0] || 'feat/pay-v2'}
        </text>
        <text x="432" y="18" fontSize="10" fontWeight="900" fill="#0F172A" fontFamily="monospace">
          HEAD #f8c21e9
        </text>

        {/* Fix node */}
        <circle cx="318" cy="55" r="5.5" fill="#E0E7FF" stroke="#0F172A" strokeWidth="2" />
      </svg>
    </div>
  );
};

export const ReposModal: React.FC<{ onToast: (msg: string) => void }> = ({ onToast }) => {
  const activeModal = useEvalsStore((s) => s.activeModal);
  const closeModal = useEvalsStore((s) => s.closeModal);
  const repos = useEvalsStore((s) => s.repos);
  const addRepo = useEvalsStore((s) => s.addRepo);
  const syncRepo = useEvalsStore((s) => s.syncRepo);
  const updateRepoAddress = useEvalsStore((s) => s.updateRepoAddress);
  const updateRepoReportDir = useEvalsStore((s) => s.updateRepoReportDir);
  const requestDeleteRepo = useEvalsStore((s) => s.requestDeleteRepo);
  const defaultReportDir = useEvalsStore((s) => s.defaultReportDir);
  const setDefaultReportDir = useEvalsStore((s) => s.setDefaultReportDir);

  const open = activeModal === 'repos';

  const [selectedRepoId, setSelectedRepoId] = useState(repos[0]?.id || '');
  const [searchQuery, setSearchQuery] = useState('');
  const [branchFilter, setBranchFilter] = useState('ALL');

  const [addingOpen, setAddingOpen] = useState(false);
  const [newName, setNewName] = useState('');
  const [newType, setNewType] = useState<'Local Git' | 'GitHub Remote'>('Local Git');
  const [newAddr, setNewAddr] = useState('');

  const [editingAddrId, setEditingAddrId] = useState<string | null>(null);
  const [addrDraft, setAddrDraft] = useState('');
  const [syncingRepoId, setSyncingRepoId] = useState<string | null>(null);
  const [bindingRepo, setBindingRepo] = useState(false);

  const activeRepo = repos.find((r) => r.id === selectedRepoId) || repos[0];

  const filteredRepos = useMemo(
    () =>
      repos.filter(
        (r) =>
          r.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
          r.address.toLowerCase().includes(searchQuery.toLowerCase())
      ),
    [repos, searchQuery]
  );

  const visibleCommits = useMemo(() => {
    if (!activeRepo) return [];
    if (branchFilter === 'ALL') return activeRepo.commits;
    return activeRepo.commits.filter((c) => c.branch === branchFilter);
  }, [activeRepo, branchFilter]);

  return (
    <MemphisModal open={open} onClose={closeModal} maxWidth="max-w-[1220px]" heightClass="h-[740px] max-h-[90vh]">
      {/* Header */}
      <div className="h-[58px] px-5 bg-white border-b-2 border-ink flex items-center justify-between shrink-0">
        <div className="flex items-center gap-3">
          <span className="text-base font-black text-ink">仓库管理</span>
          <span className="text-xs font-semibold text-lightMuted">
            绑定本地 Git 目录或 GitHub 远端 · 配置报告落盘目录
          </span>
        </div>
        <ModalCloseButton onClick={closeModal} />
      </div>

      {/* Top Controls + Default Report Save Path */}
      <div className="px-5 py-3 bg-canvas border-b border-borderLight flex flex-wrap items-center justify-between gap-3 shrink-0">
        <div className="flex items-center gap-2.5">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-lightMuted absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="搜索已绑定仓库..."
              className="selectable-text h-8 w-[220px] pl-8 pr-3 rounded-full bg-white border-[1.5px] border-ink text-xs text-ink outline-none"
            />
          </div>
          <MemphisButton
            variant="pink"
            size="sm"
            onClick={() => setAddingOpen((v) => !v)}
          >
            <Plus className="w-3.5 h-3.5" />
            <span>绑定仓库</span>
          </MemphisButton>
        </div>

        <div className="flex items-center gap-2 text-xs">
          <FolderOpen className="w-4 h-4 text-purple" />
          <span className="font-bold text-muted">全局默认报告保存目录：</span>
          <input
            value={defaultReportDir}
            onChange={(e) => setDefaultReportDir(e.target.value)}
            className="selectable-text h-8 w-[260px] px-2.5 rounded-[8px] bg-white border-[1.5px] border-ink font-mono text-[11px] font-bold text-ink outline-none"
          />
        </div>
      </div>

      {/* Collapsible Add Repo Drawer */}
      <PushCollapse open={addingOpen}>
        <div className="px-5 py-3 bg-yellow-soft/65 border-b-2 border-ink flex flex-wrap items-center gap-2.5">
          <input
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder="项目名称 (如 payment-core)"
            className="selectable-text h-8 w-[180px] px-3 rounded-[8px] bg-white border-[1.5px] border-ink text-xs font-bold text-ink outline-none"
          />
          <select
            value={newType}
            onChange={(e) => setNewType(e.target.value as 'Local Git' | 'GitHub Remote')}
            className="h-8 px-2.5 rounded-[8px] bg-white border-[1.5px] border-ink text-xs font-bold text-ink outline-none"
          >
            <option value="Local Git">Local Git</option>
            <option value="GitHub Remote">GitHub Remote</option>
          </select>
          <input
            value={newAddr}
            onChange={(e) => setNewAddr(e.target.value)}
            placeholder={
              newType === 'Local Git'
                ? '本地仓库路径，如 D:\\code\\payment-core'
                : 'github.com/org/repo'
            }
            className="selectable-text flex-1 min-w-[220px] h-8 px-3 rounded-[8px] bg-white border-[1.5px] border-ink font-mono text-xs text-ink outline-none"
          />
          <MemphisButton
            variant="teal"
            size="sm"
            onClick={async () => {
              if (!newName.trim() || !newAddr.trim() || bindingRepo) return;
              setBindingRepo(true);
              const targetName = newName.trim();
              try {
                const res = await addRepo(targetName, newType, newAddr.trim());
                if (res.repo) setSelectedRepoId(res.repo.id);
                setNewName('');
                setNewAddr('');
                setAddingOpen(false);
                if (res.warning) {
                  onToast(`已绑定「${targetName}」(${res.warning})`);
                } else {
                  const cnt = res.repo?.commits.length ?? 0;
                  onToast(`已绑定「${targetName}」，读取 ${cnt} 条真实提交记录`);
                }
              } finally {
                setBindingRepo(false);
              }
            }}
          >
            {bindingRepo ? '读取 Git 中...' : '确认绑定'}
          </MemphisButton>
        </div>
      </PushCollapse>

      {/* Main Split: Left Repo Cards | Right Topology + GitHub Commits */}
      <div className="flex-1 overflow-hidden">
        <PanelGroup direction="horizontal" autoSaveId="evals-repos-h" className="h-full">
          <Panel defaultSize={44} minSize={32} className="bg-white h-full overflow-y-auto p-4 space-y-3">
            {filteredRepos.map((repo) => {
              const isSelected = repo.id === activeRepo?.id;
              const isEditingAddr = editingAddrId === repo.id;
              return (
                <div
                  key={repo.id}
                  onClick={() => {
                    setSelectedRepoId(repo.id);
                    setBranchFilter('ALL');
                  }}
                  className={cn(
                    'rounded-[14px] p-4 border-2 transition-all cursor-pointer space-y-2.5',
                    isSelected
                      ? 'bg-yellow-soft/45 border-ink shadow-memphis-sm'
                      : 'bg-white border-borderLight hover:border-ink'
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      {repo.type === 'Local Git' ? (
                        <FolderGit2 className="w-4 h-4 text-ink" />
                      ) : (
                        <Globe className="w-4 h-4 text-purple" />
                      )}
                      <span className="text-sm font-black text-ink">{repo.name}</span>
                      <span
                        className={cn(
                          'px-2 py-0.5 rounded-full text-[10px] font-bold border border-ink',
                          repo.type === 'Local Git' ? 'bg-teal-soft' : 'bg-purple-soft'
                        )}
                      >
                        {repo.type}
                      </span>
                    </div>

                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        title="同步最新 Git 分支与提交记录"
                        onClick={async (e) => {
                          e.stopPropagation();
                          setSyncingRepoId(repo.id);
                          try {
                            const res = await syncRepo(repo.id);
                            if (res.warning) {
                              onToast(`同步提示：${res.warning}`);
                            } else {
                              onToast(`已同步「${repo.name}」：${res.repo?.branches.length ?? 0} 个分支，${res.repo?.commits.length ?? 0} 条提交`);
                            }
                          } catch (err) {
                            onToast(`同步失败：${err instanceof Error ? err.message : '后端未连接'}`);
                          } finally {
                            setSyncingRepoId(null);
                          }
                        }}
                        className="p-1.5 rounded-[7px] hover:bg-subtle text-muted hover:text-ink cursor-pointer"
                      >
                        <RefreshCw
                          className={cn(
                            'w-3.5 h-3.5',
                            syncingRepoId === repo.id && 'animate-spin'
                          )}
                        />
                      </button>
                      <button
                        type="button"
                        title="修改仓库地址（保留全部历史评测对话）"
                        onClick={(e) => {
                          e.stopPropagation();
                          setEditingAddrId(repo.id);
                          setAddrDraft(repo.address);
                        }}
                        className="p-1.5 rounded-[7px] hover:bg-subtle text-muted hover:text-ink cursor-pointer"
                      >
                        <Edit3 className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        title="删除绑定仓库"
                        onClick={(e) => {
                          e.stopPropagation();
                          requestDeleteRepo(repo.id);
                        }}
                        className="p-1.5 rounded-[7px] hover:bg-red-50 text-[#DC2626] cursor-pointer"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>

                  {/* Repo Address (Editable preserving chats) */}
                  {isEditingAddr ? (
                    <div
                      onClick={(e) => e.stopPropagation()}
                      className="flex items-center gap-1.5"
                    >
                      <input
                        autoFocus
                        value={addrDraft}
                        onChange={(e) => setAddrDraft(e.target.value)}
                        className="selectable-text flex-1 h-7 px-2.5 rounded bg-white border border-ink font-mono text-xs text-ink outline-none"
                      />
                      <MemphisButton
                        variant="teal"
                        size="xs"
                        onClick={async () => {
                          const res = await updateRepoAddress(repo.id, addrDraft);
                          setEditingAddrId(null);
                          onToast(
                            res.warning
                              ? `地址已更新（提示：${res.warning}）`
                              : '已更新仓库地址并重新拉取 Git 提交（历史对话已保留）'
                          );
                        }}
                      >
                        <Check className="w-3 h-3" /> 保存
                      </MemphisButton>
                    </div>
                  ) : (
                    <div className="text-xs font-mono text-muted truncate">{repo.address}</div>
                  )}

                  {/* Per-Project Report Dir Override */}
                  <div
                    onClick={(e) => e.stopPropagation()}
                    className="pt-2 border-t border-dashed border-borderLight flex items-center gap-2 text-[11px]"
                  >
                    <span className="text-lightMuted shrink-0">专属报告目录：</span>
                    <input
                      value={repo.customReportDir || ''}
                      onChange={(e) => updateRepoReportDir(repo.id, e.target.value)}
                      placeholder={`默认继承 (${defaultReportDir})`}
                      className="selectable-text flex-1 h-7 px-2 rounded bg-canvas border border-borderLight font-mono text-[10.5px] text-ink outline-none focus:border-ink"
                    />
                  </div>
                </div>
              );
            })}
          </Panel>

          <PixelResizeHandle direction="horizontal" />

          {/* Right Vertical Split: Git Branch Topology + GitHub Commit Timeline */}
          <Panel defaultSize={56} minSize={38} className="h-full bg-pixel-grid">
            {activeRepo && (
              <PanelGroup direction="vertical" autoSaveId="evals-repos-right-v" className="h-full">
                <Panel defaultSize={38} minSize={26} className="p-4 overflow-y-auto">
                  <GitTopologyGraph
                    repo={activeRepo}
                    activeBranch={branchFilter}
                    onSelectBranch={setBranchFilter}
                  />
                </Panel>

                <PixelResizeHandle direction="vertical" />

                <Panel defaultSize={62} minSize={35} className="p-4 overflow-y-auto bg-canvas/75">
                  <GitHubCommitList commits={visibleCommits} />
                </Panel>
              </PanelGroup>
            )}
          </Panel>
        </PanelGroup>
      </div>
    </MemphisModal>
  );
};

/** 弹窗 06 - 自主评测独立提交记录选择弹窗 (GitHub 紧凑时间轴风) */
export const CommitPickerModal: React.FC<{ onToast: (msg: string) => void }> = ({ onToast }) => {
  const activeModal = useEvalsStore((s) => s.activeModal);
  const closeModal = useEvalsStore((s) => s.closeModal);
  const repos = useEvalsStore((s) => s.repos);
  const autoRunConfig = useEvalsStore((s) => s.autoRunConfig);
  const updateAutoRunConfig = useEvalsStore((s) => s.updateAutoRunConfig);

  const open = activeModal === 'commits';
  const repo = repos.find((r) => r.id === autoRunConfig.repoId) || repos[0];
  const [query, setQuery] = useState('');
  const [branch, setBranch] = useState('ALL');

  const filtered = useMemo(() => {
    const list = repo?.commits || [];
    return list.filter((c) => {
      if (branch !== 'ALL' && c.branch !== branch) return false;
      if (
        query.trim() &&
        !c.sha.toLowerCase().includes(query.toLowerCase()) &&
        !c.message.toLowerCase().includes(query.toLowerCase())
      ) {
        return false;
      }
      return true;
    });
  }, [repo, branch, query]);

  return (
    <MemphisModal open={open} onClose={closeModal} maxWidth="max-w-[920px]" heightClass="h-[660px] max-h-[88vh]">
      <div className="h-[56px] px-5 bg-white border-b-2 border-ink flex items-center justify-between shrink-0">
        <div className="flex items-center gap-2.5">
          <span className="text-base font-black text-ink">选择评测提交快照</span>
          <span className="px-2.5 py-0.5 rounded-full bg-subtle border border-ink font-mono text-xs font-bold">
            {repo?.name}
          </span>
        </div>
        <ModalCloseButton onClick={closeModal} />
      </div>

      <div className="px-5 py-2.5 bg-canvas border-b border-borderLight flex items-center gap-2.5 shrink-0">
        <select
          value={branch}
          onChange={(e) => setBranch(e.target.value)}
          className="h-8 px-3 rounded-[8px] bg-white border-[1.5px] border-ink font-mono text-xs font-bold text-ink outline-none cursor-pointer"
        >
          <option value="ALL">全部分支</option>
          {(repo?.branches || []).map((b) => (
            <option key={b} value={b}>
              {b}
            </option>
          ))}
        </select>

        <div className="flex-1 relative">
          <Search className="w-3.5 h-3.5 text-lightMuted absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="输入 Commit SHA 或提交说明筛选..."
            className="selectable-text w-full h-8 pl-8 pr-3 rounded-[8px] bg-white border-[1.5px] border-ink text-xs text-ink outline-none"
          />
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-5 bg-pixel-grid">
        <GitHubCommitList
          commits={filtered}
          selectedSha={autoRunConfig.commitSha}
          onSelect={(c) => {
            updateAutoRunConfig({ commitSha: c.sha, branch: c.branch });
            onToast(`已选定提交快照 #${c.sha}`);
            closeModal();
          }}
        />
      </div>
    </MemphisModal>
  );
};
