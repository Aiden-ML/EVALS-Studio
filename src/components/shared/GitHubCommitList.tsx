import React, { useMemo, useState } from 'react';
import { motion } from 'framer-motion';
import { Check, Code2, Copy, GitCommitHorizontal } from 'lucide-react';
import { CommitRecord } from '../../store/useEvalsStore';
import { cn, SPRING_DAMPED } from '../ui/MemphisPrimitives';

/**
 * Compact GitHub-style commit timeline list grouped by date.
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
