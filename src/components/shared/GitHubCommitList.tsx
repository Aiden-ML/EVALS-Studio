import React, { useMemo, useState } from 'react';
import { motion } from 'framer-motion';
import { Check, Code2, Copy, GitCommitHorizontal } from 'lucide-react';
import { AtomicCapability, CommitRecord } from '../../store/useEvalsStore';
import { cn, SPRING_DAMPED } from '../ui/MemphisPrimitives';

/** Crisp geometric icon for Atomic Capability cards matching Penpot */
export const CapabilityMiniIcon: React.FC<{
  kind: AtomicCapability['iconKind'];
  dotColor?: string;
}> = ({ kind, dotColor = '#0F172A' }) => {
  return (
    <div
      className="w-7 h-7 rounded-[7px] border-[1.5px] border-ink flex items-center justify-center shrink-0"
      style={{
        backgroundColor:
          dotColor === '#FF71CE'
            ? '#FCE7F3'
            : dotColor === '#86CCCA'
            ? '#CCFBF1'
            : '#FEF9C3',
      }}
    >
      {kind === 'dual' && (
        <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
          <circle cx="6" cy="8" r="3.5" stroke="#0F172A" strokeWidth="1.6" />
          <circle cx="10" cy="8" r="3.5" stroke="#0F172A" strokeWidth="1.6" />
        </svg>
      )}
      {kind === 'check' && (
        <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
          <path d="M3.5 8.5L6.5 11.5L12.5 4.5" stroke="#0F172A" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      )}
      {kind === 'code' && (
        <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
          <path d="M5.5 5L2.5 8L5.5 11M10.5 5L13.5 8L10.5 11" stroke="#0F172A" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      )}
      {kind === 'partition' && (
        <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
          <rect x="2.5" y="2.5" width="4.5" height="4.5" rx="1" stroke="#0F172A" strokeWidth="1.5" />
          <rect x="9" y="2.5" width="4.5" height="4.5" rx="1" stroke="#0F172A" strokeWidth="1.5" />
          <rect x="2.5" y="9" width="11" height="4.5" rx="1" stroke="#0F172A" strokeWidth="1.5" />
        </svg>
      )}
      {kind === 'boundary' && (
        <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
          <path d="M3 3v10M13 3v10M5.5 8h5" stroke="#0F172A" strokeWidth="1.7" strokeLinecap="round" />
        </svg>
      )}
      {kind === 'db' && (
        <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
          <ellipse cx="8" cy="4.2" rx="4.8" ry="2" stroke="#0F172A" strokeWidth="1.5" />
          <path d="M3.2 4.2v7.6c0 1.1 2.15 2 4.8 2s4.8-.9 4.8-2V4.2" stroke="#0F172A" strokeWidth="1.5" />
          <path d="M3.2 8c0 1.1 2.15 2 4.8 2s4.8-.9 4.8-2" stroke="#0F172A" strokeWidth="1.5" />
        </svg>
      )}
      {kind === 'rag' && (
        <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
          <path d="M8 2L9.6 6.4L14 8L9.6 9.6L8 14L6.4 9.6L2 8L6.4 6.4L8 2Z" stroke="#0F172A" strokeWidth="1.5" strokeLinejoin="round" />
        </svg>
      )}
      {kind === 'bars' && (
        <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
          <path d="M4 12V8M8 12V4M12 12V6.5" stroke="#0F172A" strokeWidth="2" strokeLinecap="round" />
        </svg>
      )}
    </div>
  );
};

/**
 * GitHub-Style Compact Timeline Commit List
 * Exact match to Penpot 02 / 弹窗 04 / 弹窗 06:
 * - Date header ("Commits on Nov 28, 2026") on continuous vertical spine
 * - Single clean bordered list container per date group with 1px row dividers (NO bulky per-commit cards!)
 * - Active selection highlighted cleanly in warm yellow-soft with left accent bar
 */
export const GitHubCommitList: React.FC<{
  commits: CommitRecord[];
  selectedSha?: string;
  onSelect?: (commit: CommitRecord) => void;
  compact?: boolean;
  showCodeIcon?: boolean;
}> = ({ commits, selectedSha, onSelect, compact = false, showCodeIcon = true }) => {
  const [copiedSha, setCopiedSha] = useState<string | null>(null);

  const grouped = useMemo(() => {
    const map = new Map<string, CommitRecord[]>();
    commits.forEach((c) => {
      const list = map.get(c.dateGroup) || [];
      list.push(c);
      map.set(c.dateGroup, list);
    });
    return Array.from(map.entries());
  }, [commits]);

  if (commits.length === 0) {
    return (
      <div className="py-10 text-center text-xs text-lightMuted border border-dashed border-borderLight rounded-[10px] bg-white">
        无匹配的提交记录
      </div>
    );
  }

  return (
    <div className="relative pl-5 space-y-4">
      {/* Vertical GitHub timeline spine */}
      <div className="absolute left-[9px] top-2 bottom-2 w-[1.5px] bg-borderLight" />

      {grouped.map(([dateLabel, items]) => (
        <div key={dateLabel} className="relative space-y-2">
          {/* Date Group Header */}
          <div className="flex items-center gap-2 -ml-5">
            <div className="w-5 h-5 rounded-full bg-canvas flex items-center justify-center z-10">
              <GitCommitHorizontal className="w-4 h-4 text-muted stroke-[2.2]" />
            </div>
            <span className="text-[11px] font-bold text-muted tracking-tight">{dateLabel}</span>
          </div>

          {/* Single Bordered Group Box with 1px dividers */}
          <div className="bg-white border-[1.5px] border-ink rounded-[10px] overflow-hidden divide-y divide-borderLight/80 shadow-memphis-sm">
            {items.map((c) => {
              const isSelected = selectedSha === c.sha;
              return (
                <motion.div
                  key={c.sha}
                  onClick={() => onSelect?.(c)}
                  whileTap={onSelect ? { scale: 0.995 } : undefined}
                  transition={SPRING_DAMPED}
                  className={cn(
                    'px-3 py-2.5 flex items-center justify-between gap-3 transition-colors',
                    onSelect ? 'cursor-pointer' : '',
                    isSelected
                      ? 'bg-yellow-soft/90 border-l-[4px] border-l-ink pl-2.5'
                      : 'hover:bg-subtle/60'
                  )}
                >
                  {/* Left: Message + Author meta */}
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <span
                        className={cn(
                          'font-bold text-ink truncate',
                          compact ? 'text-[11.5px]' : 'text-[12.5px]'
                        )}
                        title={c.message}
                      >
                        {c.message}
                      </span>
                    </div>
                    <div className="flex items-center gap-1.5 mt-1 text-[10.5px] text-lightMuted">
                      <span
                        className="w-3.5 h-3.5 rounded-full border border-ink inline-flex items-center justify-center text-[8px] font-black text-ink shrink-0"
                        style={{ backgroundColor: c.avatarBg }}
                      >
                        {c.author.slice(0, 1).toUpperCase()}
                      </span>
                      <span className="font-semibold text-muted">{c.author}</span>
                      <span>committed {c.timeAgo}</span>
                      <span className="px-1.5 py-0 rounded bg-subtle border border-borderLight text-[9.5px] font-mono text-muted">
                        {c.branch}
                      </span>
                    </div>
                  </div>

                  {/* Right: Verified/PASS badge + Monospace SHA + Copy + <> */}
                  <div className="flex items-center gap-1.5 shrink-0">
                    {c.badge && !compact && (
                      <span
                        className={cn(
                          'px-2 py-0.5 rounded-full text-[10px] font-bold border',
                          c.badge === 'Verified'
                            ? 'bg-[#DCFCE7] text-[#15803D] border-[#16A34A]'
                            : 'bg-teal-soft text-ink border-ink'
                        )}
                      >
                        {c.badge}
                      </span>
                    )}

                    <div className="inline-flex items-center rounded-[6px] border border-borderLight bg-canvas overflow-hidden">
                      <span
                        className={cn(
                          'px-2 py-1 font-mono text-[11px] font-bold',
                          isSelected ? 'bg-yellow text-ink' : 'text-ink'
                        )}
                      >
                        {c.sha}
                      </span>
                      <button
                        type="button"
                        title="复制 Commit SHA"
                        onClick={(e) => {
                          e.stopPropagation();
                          navigator.clipboard?.writeText(c.sha);
                          setCopiedSha(c.sha);
                          setTimeout(() => setCopiedSha(null), 1200);
                        }}
                        className="px-1.5 py-1 border-l border-borderLight text-muted hover:text-ink hover:bg-subtle transition-colors cursor-pointer"
                      >
                        {copiedSha === c.sha ? (
                          <Check className="w-3 h-3 text-[#16A34A]" />
                        ) : (
                          <Copy className="w-3 h-3" />
                        )}
                      </button>
                    </div>

                    {showCodeIcon && !compact && (
                      <span
                        title="定位该快照目录树"
                        className="p-1 rounded-[6px] border border-borderLight text-muted hover:text-ink hover:bg-subtle transition-colors"
                      >
                        <Code2 className="w-3.5 h-3.5" />
                      </span>
                    )}
                  </div>
                </motion.div>
              );
            })}
          </div>
        </div>
      ))}
    </div>
  );
};
