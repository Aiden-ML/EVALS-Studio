import React, { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { PanelResizeHandle } from 'react-resizable-panels';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { Check, Copy, X } from 'lucide-react';
import { clsx } from 'clsx';
import { twMerge } from 'tailwind-merge';

export function cn(...inputs: (string | undefined | null | false)[]) {
  return twMerge(clsx(inputs));
}

/** Spring presets tuned for tactile physical damping */
export const SPRING_DAMPED = { type: 'spring' as const, stiffness: 500, damping: 30, mass: 0.65 };
export const SPRING_PUSH = { type: 'spring' as const, stiffness: 360, damping: 32, mass: 0.8 };
export const SPRING_MODAL = { type: 'spring' as const, stiffness: 430, damping: 30, mass: 0.75 };
export const SPRING_SLIDER = { type: 'spring' as const, stiffness: 480, damping: 32, mass: 0.7 };

/**
 * Tactile Memphis Keycap Button:
 * Hover lifts (-1, -1) expanding shadow; Press sinks (+2, +2) compressing shadow with spring damping!
 */
export const MemphisButton: React.FC<
  React.ButtonHTMLAttributes<HTMLButtonElement> & {
    variant?: 'pink' | 'yellow' | 'teal' | 'white' | 'subtle' | 'danger' | 'ghost';
    size?: 'xs' | 'sm' | 'md' | 'lg';
    pill?: boolean;
    shadow?: 'sm' | 'md' | 'none';
  }
> = ({
  variant = 'white',
  size = 'md',
  pill = true,
  shadow = 'sm',
  className,
  children,
  disabled,
  ...props
}) => {
  const variantStyles: Record<string, string> = {
    pink: 'bg-pink text-ink border-2 border-ink',
    yellow: 'bg-yellow text-ink border-2 border-ink',
    teal: 'bg-teal text-ink border-2 border-ink',
    white: 'bg-white text-ink border-2 border-ink hover:bg-subtle/60',
    subtle: 'bg-subtle text-ink border-[1.5px] border-ink hover:bg-white',
    danger: 'bg-[#DC2626] text-white border-2 border-ink',
    ghost: 'bg-transparent text-muted hover:text-ink hover:bg-subtle border border-transparent',
  };

  const sizeStyles: Record<string, string> = {
    xs: 'h-6 px-2.5 text-[11px] font-bold gap-1',
    sm: 'h-8 px-3.5 text-xs font-bold gap-1.5',
    md: 'h-9 px-4 text-xs font-bold gap-1.5',
    lg: 'h-11 px-6 text-sm font-black gap-2',
  };

  const restShadow =
    variant === 'ghost' || shadow === 'none'
      ? '0px 0px 0px #0F172A'
      : shadow === 'sm'
      ? '2px 2px 0px #0F172A'
      : '3px 3px 0px #0F172A';

  const hoverShadow =
    variant === 'ghost' || shadow === 'none'
      ? '0px 0px 0px #0F172A'
      : shadow === 'sm'
      ? '3px 3px 0px #0F172A'
      : '4px 4px 0px #0F172A';

  return (
    <motion.button
      type="button"
      disabled={disabled}
      initial={false}
      animate={{ x: 0, y: 0, boxShadow: restShadow }}
      whileHover={
        disabled || variant === 'ghost' || shadow === 'none'
          ? undefined
          : { x: -1, y: -1, boxShadow: hoverShadow }
      }
      whileTap={
        disabled
          ? undefined
          : variant === 'ghost' || shadow === 'none'
          ? { scale: 0.96 }
          : { x: 1.5, y: 1.5, boxShadow: '0.5px 0.5px 0px #0F172A' }
      }
      transition={SPRING_DAMPED}
      className={cn(
        'inline-flex items-center justify-center select-none shrink-0 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed',
        pill ? 'rounded-full' : 'rounded-[10px]',
        variantStyles[variant],
        sizeStyles[size],
        className
      )}
      {...(props as any)}
    >
      {children}
    </motion.button>
  );
};

/**
 * Tactile Toggle Switch with spring layout thumb + squish on press
 */
export const ToggleSwitch: React.FC<{
  checked: boolean;
  onChange: (next: boolean) => void;
  size?: 'sm' | 'md';
  title?: string;
}> = ({ checked, onChange, size = 'md', title }) => {
  const isSm = size === 'sm';
  return (
    <motion.button
      type="button"
      title={title}
      onClick={(e) => {
        e.stopPropagation();
        onChange(!checked);
      }}
      whileTap={{ scale: 0.92 }}
      className={cn(
        'relative inline-flex items-center border-[1.5px] border-ink rounded-full transition-colors duration-200 shrink-0 cursor-pointer',
        isSm ? 'w-[30px] h-[17px] px-[2px]' : 'w-[38px] h-[21px] px-[2.5px]',
        checked ? 'bg-teal justify-end' : 'bg-subtle justify-start'
      )}
    >
      <motion.span
        layout
        transition={{ type: 'spring', stiffness: 620, damping: 32 }}
        className={cn(
          'rounded-full border border-ink block',
          isSm ? 'w-[11px] h-[11px]' : 'w-[14px] h-[14px]',
          checked ? 'bg-ink' : 'bg-white'
        )}
      />
    </motion.button>
  );
};

/**
 * Spring Sliding Segmented Pill Control (uses shared layoutId so active pill glides smoothly!)
 */
export function SegmentedTabs<T extends string>({
  id,
  options,
  value,
  onChange,
  activeColor = 'yellow',
  size = 'md',
  className,
}: {
  id: string;
  options: { value: T; label: React.ReactNode; badge?: React.ReactNode }[];
  value: T;
  onChange: (val: T) => void;
  activeColor?: 'pink' | 'yellow' | 'teal' | 'ink';
  size?: 'sm' | 'md';
  className?: string;
}) {
  const activeBg: Record<string, string> = {
    pink: 'bg-pink text-ink border-[1.5px] border-ink',
    yellow: 'bg-yellow text-ink border-[1.5px] border-ink',
    teal: 'bg-teal text-ink border-[1.5px] border-ink',
    ink: 'bg-ink text-white border-[1.5px] border-ink',
  };

  return (
    <div
      className={cn(
        'inline-flex items-center bg-white border-2 border-ink rounded-full p-1 shadow-memphis-sm select-none',
        className
      )}
    >
      {options.map((opt) => {
        const active = opt.value === value;
        return (
          <button
            key={opt.value}
            type="button"
            onClick={() => onChange(opt.value)}
            className={cn(
              'relative z-10 inline-flex items-center justify-center gap-1.5 rounded-full font-bold transition-colors cursor-pointer',
              size === 'sm' ? 'px-3 py-1 text-[11px]' : 'px-4 py-1.5 text-xs',
              active
                ? activeColor === 'ink'
                  ? 'text-white'
                  : 'text-ink'
                : 'text-muted hover:text-ink'
            )}
          >
            {active && (
              <motion.span
                layoutId={`seg-pill-${id}`}
                transition={SPRING_SLIDER}
                className={cn('absolute inset-0 rounded-full -z-10', activeBg[activeColor])}
              />
            )}
            <span>{opt.label}</span>
            {opt.badge}
          </button>
        );
      })}
    </div>
  );
}

/**
 * PushCollapse: Smooth height 0 -> auto expansion that physically pushes sibling content down!
 */
export const PushCollapse: React.FC<{
  open: boolean;
  children: React.ReactNode;
  className?: string;
}> = ({ open, children, className }) => (
  <AnimatePresence initial={false}>
    {open && (
      <motion.div
        initial={{ height: 0, opacity: 0 }}
        animate={{ height: 'auto', opacity: 1 }}
        exit={{ height: 0, opacity: 0 }}
        transition={SPRING_PUSH}
        className={cn('overflow-hidden', className)}
      >
        {children}
      </motion.div>
    )}
  </AnimatePresence>
);

/**
 * Damped Spring Modal Shell with ESC key & backdrop click close
 */
export const MemphisModal: React.FC<{
  open: boolean;
  onClose: () => void;
  maxWidth?: string;
  heightClass?: string;
  children: React.ReactNode;
}> = ({ open, onClose, maxWidth = 'max-w-[1180px]', heightClass = 'h-[720px] max-h-[88vh]', children }) => {
  useEffect(() => {
    if (!open) return;
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [open, onClose]);

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          key="memphis-modal-root"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0, pointerEvents: 'none', transition: { duration: 0.14 } }}
          transition={{ duration: 0.16 }}
          className="fixed inset-0 z-50 flex items-center justify-center p-4"
        >
          <div
            onClick={onClose}
            className="fixed inset-0 bg-ink/25 backdrop-blur-[2px]"
          />
          <motion.div
            initial={{ opacity: 0, scale: 0.94, y: 16 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.96, y: 10, transition: { duration: 0.15 } }}
            transition={SPRING_MODAL}
            className={cn(
              'relative z-10 w-full bg-white border-2 border-ink rounded-[16px] shadow-memphis-lg overflow-hidden flex flex-col',
              maxWidth,
              heightClass
            )}
          >
            {children}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
};

/**
 * Modal Close X Button with damped keycap press
 */
export const ModalCloseButton: React.FC<{ onClick: () => void }> = ({ onClick }) => (
  <MemphisButton
    variant="white"
    pill={false}
    size="sm"
    onClick={onClick}
    className="w-8 h-8 p-0 rounded-[7px]"
    title="关闭 (ESC)"
  >
    <X className="w-4 h-4 stroke-[2.4]" />
  </MemphisButton>
);

/**
 * Resizable Pixel Splitter Handle (3 crisp pixel squares that highlight & expand on hover/drag!)
 */
export const PixelResizeHandle: React.FC<{
  direction?: 'horizontal' | 'vertical';
  onDoubleClick?: () => void;
}> = ({ direction = 'horizontal', onDoubleClick }) => {
  const isHoriz = direction === 'horizontal';
  return (
    <PanelResizeHandle
      onDoubleClick={onDoubleClick}
      className={cn(
        'group relative flex items-center justify-center bg-ink transition-colors hover:bg-pink data-[resize-handle-active]:bg-pink',
        isHoriz ? 'w-[2px] cursor-col-resize' : 'h-[2px] cursor-row-resize'
      )}
    >
      {/* Expanded invisible hit target */}
      <div className={cn('absolute z-20', isHoriz ? 'inset-y-0 -left-1.5 -right-1.5' : 'inset-x-0 -top-1.5 -bottom-1.5')} />
      {/* 3 crisp pixel squares grip */}
      <div
        className={cn(
          'z-10 flex gap-[4px] p-[2px] rounded-[3px] bg-white/90 border border-ink/20 group-hover:scale-110 group-hover:border-ink transition-transform',
          isHoriz ? 'flex-col' : 'flex-row'
        )}
      >
        <span className="w-[4px] h-[4px] bg-ink block group-hover:bg-pink transition-colors" />
        <span className="w-[4px] h-[4px] bg-ink block group-hover:bg-pink transition-colors" />
        <span className="w-[4px] h-[4px] bg-ink block group-hover:bg-pink transition-colors" />
      </div>
    </PanelResizeHandle>
  );
};

/**
 * Read-Only Segmented Pixel Progress Bar
 * Supports 'status3' (Green = done, Yellow = running, White = pending — exact match to 弹窗 03!)
 * or 'agent' (Teal + Pink blocks — exact match to Agent Stage card!)
 */
export const SegmentedPixelProgress: React.FC<{
  states: ('done' | 'running' | 'pending' | 'pink')[];
  className?: string;
}> = ({ states, className }) => {
  const colorMap: Record<string, string> = {
    done: 'bg-[#4ADE80]',
    running: 'bg-yellow animate-pixel-pulse',
    pink: 'bg-pink',
    pending: 'bg-white',
  };

  return (
    <div
      className={cn(
        'w-full h-[22px] bg-canvas border-2 border-ink rounded-[6px] p-[3px] flex items-center gap-[5px]',
        className
      )}
    >
      {states.map((st, idx) => (
        <motion.div
          key={idx}
          initial={{ scale: 0.9, opacity: 0.7 }}
          animate={{ scale: 1, opacity: 1 }}
          transition={{ type: 'spring', stiffness: 450, damping: 26 }}
          className={cn(
            'h-full flex-1 rounded-[3px] border-[1.5px] border-ink transition-colors duration-300',
            colorMap[st]
          )}
        />
      ))}
    </div>
  );
};

/**
 * Rich GFM Markdown Renderer with dark SQL/code blocks, copy button, and {{ variable }} chip rendering!
 */
export const MarkdownRenderer: React.FC<{
  content: string;
  highlightVariables?: boolean;
  className?: string;
}> = ({ content, highlightVariables = false, className }) => {
  const [copiedCode, setCopiedCode] = useState<string | null>(null);

  const renderWithVars = (children: React.ReactNode): React.ReactNode => {
    if (!highlightVariables) return children;
    return React.Children.map(children, (child) => {
      if (typeof child !== 'string') return child;
      const parts = child.split(/(\{\{\s*[\w_]+\s*\}\})/g);
      return parts.map((part, i) =>
        /^\{\{\s*[\w_]+\s*\}\}$/.test(part) ? (
          <span
            key={i}
            className="inline-flex items-center px-2 py-0.5 mx-0.5 rounded-full text-[11px] font-mono font-bold bg-purple-soft text-ink border border-ink align-middle"
          >
            {part}
          </span>
        ) : (
          part
        )
      );
    });
  };

  return (
    <div className={cn('selectable-text text-ink leading-relaxed space-y-3', className)}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          h1: ({ children }) => (
            <h1 className="text-xl font-black tracking-tight text-ink mb-2">
              {renderWithVars(children)}
            </h1>
          ),
          h2: ({ children }) => (
            <h2 className="text-[15px] font-black text-ink mt-4 mb-1.5 flex items-center gap-2">
              {renderWithVars(children)}
            </h2>
          ),
          h3: ({ children }) => (
            <h3 className="text-sm font-bold text-ink mt-3 mb-1">{renderWithVars(children)}</h3>
          ),
          p: ({ children }) => (
            <p className="text-[13px] text-ink/90 leading-relaxed">{renderWithVars(children)}</p>
          ),
          blockquote: ({ children }) => (
            <blockquote className="bg-canvas border border-borderLight border-l-4 border-l-purple rounded-[8px] px-3.5 py-2.5 text-xs text-muted my-2">
              {renderWithVars(children)}
            </blockquote>
          ),
          ul: ({ children }) => <ul className="list-disc pl-5 space-y-1 text-[13px]">{children}</ul>,
          ol: ({ children }) => <ol className="list-decimal pl-5 space-y-1 text-[13px]">{children}</ol>,
          li: ({ children }) => <li className="text-ink/90">{renderWithVars(children)}</li>,
          table: ({ children }) => (
            <div className="overflow-x-auto rounded-[8px] border border-borderLight my-2">
              <table className="w-full text-left border-collapse text-xs">{children}</table>
            </div>
          ),
          thead: ({ children }) => <thead className="bg-subtle text-muted font-bold">{children}</thead>,
          th: ({ children }) => <th className="px-3 py-2 border-b border-borderLight">{children}</th>,
          td: ({ children }) => (
            <td className="px-3 py-2 border-b border-borderLight/60 text-ink">
              {renderWithVars(children)}
            </td>
          ),
          code: ({ className: codeClass, children }) => {
            const raw = String(children).replace(/\n$/, '');
            const isBlock = Boolean(codeClass) || raw.includes('\n');
            const lang = (codeClass || '').replace('language-', '').toUpperCase() || 'CODE';
            if (!isBlock) {
              return (
                <code className="px-1.5 py-0.5 rounded bg-subtle border border-borderLight font-mono text-[11px] font-semibold text-ink">
                  {children}
                </code>
              );
            }
            return (
              <div className="relative group rounded-[12px] bg-[#0F172A] text-[#E2E8F0] p-3.5 my-2 font-mono text-xs overflow-x-auto">
                <div className="flex items-center justify-between mb-1.5 text-[10px] text-teal font-bold">
                  <span>{lang}</span>
                  <button
                    type="button"
                    onClick={() => {
                      navigator.clipboard?.writeText(raw);
                      setCopiedCode(raw);
                      setTimeout(() => setCopiedCode(null), 1500);
                    }}
                    className="inline-flex items-center gap-1 text-slate-400 hover:text-white transition-colors cursor-pointer"
                  >
                    {copiedCode === raw ? (
                      <>
                        <Check className="w-3 h-3 text-[#4ADE80]" /> 已复制
                      </>
                    ) : (
                      <>
                        <Copy className="w-3 h-3" /> 复制
                      </>
                    )}
                  </button>
                </div>
                <pre className="leading-relaxed whitespace-pre-wrap">{raw}</pre>
              </div>
            );
          },
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
};
