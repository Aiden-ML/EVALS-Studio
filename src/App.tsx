import React, { useCallback, useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { CheckCircle2 } from 'lucide-react';
import { AgentWorkspace } from './components/AgentWorkspace';
import { AutonomousWorkspace } from './components/AutonomousWorkspace';
import { TopBar } from './components/TopBar';
import { ModelsModal } from './components/modals/ModelsModal';
import { CommitPickerModal, ReposModal } from './components/modals/ReposModal';
import { TasksModal } from './components/modals/TasksModal';
import { TemplatesModal } from './components/modals/TemplatesModal';
import {
  ArchiveModal,
  DeleteRepoConfirmModal,
  GlobalSearchModal,
} from './components/modals/UtilityModals';
import { SPRING_MODAL, SPRING_PUSH } from './components/ui/MemphisPrimitives';
import { useEvalsStore } from './store/useEvalsStore';

export const App: React.FC = () => {
  const mode = useEvalsStore((s) => s.mode);
  const hydrateFromBackend = useEvalsStore((s) => s.hydrateFromBackend);
  const [toastMsg, setToastMsg] = useState<string | null>(null);

  useEffect(() => {
    void hydrateFromBackend();
  }, [hydrateFromBackend]);

  const showToast = useCallback((msg: string) => {
    setToastMsg(msg);
    setTimeout(() => {
      setToastMsg((prev) => (prev === msg ? null : prev));
    }, 2400);
  }, []);

  return (
    <div className="h-screen w-screen flex flex-col bg-canvas text-ink overflow-hidden font-sans">
      {/* Unified Dual-Track Top Bar */}
      <TopBar />

      {/* Concurrent Dual-Track Workspace Stage (Both stay mounted so streaming & canvas state never reset!) */}
      <main className="flex-1 relative overflow-hidden">
        <motion.div
          initial={false}
          animate={{
            opacity: mode === 'agent' ? 1 : 0,
            x: mode === 'agent' ? 0 : -28,
            scale: mode === 'agent' ? 1 : 0.992,
          }}
          transition={SPRING_PUSH}
          className={
            mode === 'agent'
              ? 'absolute inset-0 z-10 pointer-events-auto'
              : 'absolute inset-0 z-0 pointer-events-none'
          }
        >
          <AgentWorkspace onToast={showToast} />
        </motion.div>

        <motion.div
          initial={false}
          animate={{
            opacity: mode === 'autonomous' ? 1 : 0,
            x: mode === 'autonomous' ? 0 : 28,
            scale: mode === 'autonomous' ? 1 : 0.992,
          }}
          transition={SPRING_PUSH}
          className={
            mode === 'autonomous'
              ? 'absolute inset-0 z-10 pointer-events-auto'
              : 'absolute inset-0 z-0 pointer-events-none'
          }
        >
          <AutonomousWorkspace onToast={showToast} />
        </motion.div>
      </main>

      {/* All Spring-Damped Modals */}
      <TemplatesModal onToast={showToast} />
      <TasksModal onToast={showToast} />
      <ReposModal onToast={showToast} />
      <CommitPickerModal onToast={showToast} />
      <ModelsModal onToast={showToast} />
      <ArchiveModal onToast={showToast} />
      <GlobalSearchModal />
      <DeleteRepoConfirmModal onToast={showToast} />

      {/* Tactile Memphis Toast Notification */}
      <AnimatePresence>
        {toastMsg && (
          <motion.div
            initial={{ opacity: 0, y: 20, scale: 0.92 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 12, scale: 0.95 }}
            transition={SPRING_MODAL}
            className="fixed bottom-5 right-6 z-[70] px-4 py-2.5 rounded-full bg-ink text-white border-2 border-ink shadow-memphis flex items-center gap-2 text-xs font-bold pointer-events-none"
          >
            <CheckCircle2 className="w-4 h-4 text-[#4ADE80] shrink-0" />
            <span>{toastMsg}</span>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};

export default App;
