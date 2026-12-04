import React, { useEffect } from 'react';
import { motion } from 'framer-motion';
import { PanelLeft } from 'lucide-react';
import { useEvalsStore } from '../store/useEvalsStore';
import { PixelLogo, PixelSearchIcon } from './icons/BrandAndPixelIcons';
import { MemphisButton, SPRING_SLIDER } from './ui/MemphisPrimitives';

export const TopBar: React.FC = () => {
  const mode = useEvalsStore((s) => s.mode);
  const setMode = useEvalsStore((s) => s.setMode);
  const openModal = useEvalsStore((s) => s.openModal);
  const toggleSidebar = useEvalsStore((s) => s.toggleSidebar);
  const tasks = useEvalsStore((s) => s.tasks);
  const conversations = useEvalsStore((s) => s.conversations);

  const runningCount = tasks.filter((t) => t.status === '运行中').length;
  const agentIsStreaming = conversations.some((c) => c.messages.some((m) => m.isStreaming));

  // Global ⌘K / Ctrl+K shortcut for floating search modal
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        openModal('search');
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [openModal]);

  return (
    <header className="h-[64px] w-full bg-white border-b-2 border-ink px-5 flex items-center justify-between relative z-30 shrink-0">
      {/* Left: Pixel Logo + Brand + Standalone Pixel Magnifying Glass (exact Penpot top bar!) */}
      <div className="flex items-center gap-3">
        <motion.div
          whileHover={{ rotate: [-2, 2, 0] }}
          transition={{ duration: 0.3 }}
          className="flex items-center gap-2.5 cursor-pointer"
          onClick={() => setMode(mode === 'agent' ? 'autonomous' : 'agent')}
        >
          <PixelLogo accent={mode === 'agent' ? 'pink' : 'yellow'} />
          <span className="text-[19px] font-black tracking-tight text-ink">EVALS</span>
        </motion.div>

        <motion.button
          type="button"
          onClick={() => openModal('search')}
          whileHover={{ scale: 1.12 }}
          whileTap={{ scale: 0.9 }}
          title="全局搜索仓库、对话与消息内容 (⌘K)"
          className="ml-5 p-1.5 rounded-[8px] hover:bg-subtle transition-colors cursor-pointer flex items-center gap-1.5 group"
        >
          <PixelSearchIcon size={22} />
          <span className="text-[10px] font-mono font-bold text-lightMuted opacity-0 group-hover:opacity-100 transition-opacity">
            ⌘K
          </span>
        </motion.button>
      </div>

      {/* Center: Smooth Dual-Track Sliding Switch [ Agent | 自主 ] */}
      <div className="absolute left-1/2 -translate-x-1/2">
        <div className="w-[184px] h-[40px] bg-white border-2 border-ink rounded-full p-[4px] shadow-memphis flex items-center relative">
          <button
            type="button"
            onClick={() => setMode('agent')}
            className="relative z-10 flex-1 h-full rounded-full text-[13px] font-bold flex items-center justify-center gap-1.5 cursor-pointer transition-colors"
          >
            {mode === 'agent' && (
              <motion.div
                layoutId="topDualTrackSlider"
                transition={SPRING_SLIDER}
                className="absolute inset-0 bg-pink border-[1.5px] border-ink rounded-full -z-10"
              />
            )}
            <span className={mode === 'agent' ? 'text-ink' : 'text-muted hover:text-ink'}>
              Agent
            </span>
            {mode !== 'agent' && agentIsStreaming && (
              <span
                title="Agent 正在后台流式执行任务"
                className="w-2 h-2 rounded-full bg-pink border border-ink animate-ping"
              />
            )}
          </button>

          <button
            type="button"
            onClick={() => setMode('autonomous')}
            className="relative z-10 flex-1 h-full rounded-full text-[13px] font-bold flex items-center justify-center gap-1.5 cursor-pointer transition-colors"
          >
            {mode === 'autonomous' && (
              <motion.div
                layoutId="topDualTrackSlider"
                transition={SPRING_SLIDER}
                className="absolute inset-0 bg-yellow border-[1.5px] border-ink rounded-full -z-10"
              />
            )}
            <span className={mode === 'autonomous' ? 'text-ink' : 'text-muted hover:text-ink'}>
              自主
            </span>
          </button>
        </div>
      </div>

      {/* Right: Running Tasks Pill + Minimal Panel Toggle Icon */}
      <div className="flex items-center gap-4">
        <MemphisButton
          variant="yellow"
          size="sm"
          onClick={() => openModal('tasks')}
          className="h-[32px] px-3.5"
        >
          <span className="w-2 h-2 rounded-full bg-ink animate-pulse" />
          <span>运行中 {runningCount}</span>
        </MemphisButton>

        <motion.button
          type="button"
          onClick={toggleSidebar}
          whileHover={{ scale: 1.1 }}
          whileTap={{ scale: 0.9 }}
          title="收起 / 展开左侧边栏"
          className="p-1.5 rounded-[7px] text-ink hover:bg-subtle transition-colors cursor-pointer"
        >
          <PanelLeft className="w-[18px] h-[18px] stroke-[2]" />
        </motion.button>
      </div>
    </header>
  );
};
