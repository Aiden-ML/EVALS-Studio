import React from 'react';

export type ProviderId =
  | 'deepseek'
  | 'zai'
  | 'kimi'
  | 'minimax'
  | 'mimo'
  | 'gemini'
  | 'claude'
  | 'openai'
  | 'custom';

/** Exact 3x3 mosaic Pixel Logo from Penpot */
export const PixelLogo: React.FC<{ accent?: 'pink' | 'yellow' }> = ({ accent = 'pink' }) => (
  <div
    className="w-8 h-8 rounded-[6px] border-2 border-ink flex items-center justify-center relative shrink-0 transition-colors duration-300 shadow-memphis-sm"
    style={{ backgroundColor: accent === 'pink' ? '#FF71CE' : '#FFCE5C' }}
  >
    <svg width="20" height="20" viewBox="0 0 20 20" className="block">
      <rect x="2" y="2" width="3.5" height="3.5" fill="#0F172A" />
      <rect x="8.25" y="2" width="3.5" height="3.5" fill="#FFFFFF" />
      <rect x="14.5" y="2" width="3.5" height="3.5" fill="#0F172A" />
      <rect x="5.2" y="8.25" width="3.5" height="3.5" fill="#0F172A" />
      <rect x="11.3" y="8.25" width="3.5" height="3.5" fill="#0F172A" />
      <rect x="2" y="14.5" width="3.5" height="3.5" fill="#0F172A" />
      <rect x="8.25" y="14.5" width="3.5" height="3.5" fill="#FFFFFF" />
      <rect x="14.5" y="14.5" width="3.5" height="3.5" fill="#0F172A" />
    </svg>
  </div>
);

/** Exact 12x12 Pixel Magnifying Glass with lens glint from Penpot */
export const PixelSearchIcon: React.FC<{ size?: number; className?: string }> = ({
  size = 22,
  className = '',
}) => (
  <svg
    width={size}
    height={size}
    viewBox="0 0 12 12"
    className={className}
    shapeRendering="crispEdges"
  >
    <path
      fill="#0F172A"
      d="M3 0h4v1H3z M2 1h1v1H2z M7 1h1v1H7z M1 2h1v4H1z M8 2h1v4H8z M2 6h1v1H2z M7 6h1v1H7z M3 7h6v1H3z M7 8h3v1H7z M8 9h3v1H8z M9 10h3v1H9z M10 11h2v1H10z"
    />
    <path fill="#94A3B8" d="M3 2h2v1H3z M3 3h1v1H3z" />
  </svg>
);

/** 6-dot Pixel Drag Grip */
export const PixelDragGrip: React.FC<{ className?: string }> = ({ className = '' }) => (
  <svg width="14" height="14" viewBox="0 0 16 16" className={className}>
    <rect x="4" y="2" width="2.2" height="2.2" fill="currentColor" />
    <rect x="9.5" y="2" width="2.2" height="2.2" fill="currentColor" />
    <rect x="4" y="6.8" width="2.2" height="2.2" fill="currentColor" />
    <rect x="9.5" y="6.8" width="2.2" height="2.2" fill="currentColor" />
    <rect x="4" y="11.6" width="2.2" height="2.2" fill="currentColor" />
    <rect x="9.5" y="11.6" width="2.2" height="2.2" fill="currentColor" />
  </svg>
);

/** New Chat Speech Bubble + Plus Icon (exact match to Penpot sidebar) */
export const NewChatBubbleIcon: React.FC<{ size?: number; className?: string }> = ({
  size = 16,
  className = '',
}) => (
  <svg width={size} height={size} viewBox="0 0 24 24" className={className}>
    <path
      d="M12 3.5c-5 0-8.5 3.2-8.5 7.5 0 2.1.9 4 2.4 5.3l-1.1 3.7 3.7-1.4c1.1.4 2.3.6 3.5.6 5 0 8.5-3.2 8.5-7.5S17 3.5 12 3.5z"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinejoin="round"
    />
    <path d="M12 8v6M9 11h6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
  </svg>
);

/** Angled Pushpin Icon (exact match to Penpot 弹窗 09) */
export const AngledPinIcon: React.FC<{ size?: number; className?: string }> = ({
  size = 16,
  className = '',
}) => (
  <svg width={size} height={size} viewBox="0 0 24 24" className={className}>
    <path
      d="M14.5 3.5l6 6-1.5 1.5-2.2-.8-4.5 4.5.8 2.8-1.5 1.5-3.8-3.8-4.3 4.3-1-1 4.3-4.3-3.8-3.8 1.5-1.5 2.8.8 4.5-4.5-.8-2.2L14.5 3.5z"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
      strokeLinejoin="round"
    />
  </svg>
);

/** Pencil with Baseline Icon (exact match to Penpot 弹窗 09) */
export const RenamePencilIcon: React.FC<{ size?: number; className?: string }> = ({
  size = 16,
  className = '',
}) => (
  <svg width={size} height={size} viewBox="0 0 24 24" className={className}>
    <path
      d="M16.5 3.5l4 4L9.5 18.5H5.5v-4L16.5 3.5zM4.5 20.5h15"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
  </svg>
);

/** Archive Box Icon */
export const ArchiveBoxIcon: React.FC<{ size?: number; className?: string }> = ({
  size = 16,
  className = '',
}) => (
  <svg width={size} height={size} viewBox="0 0 24 24" className={className}>
    <rect
      x="3"
      y="4"
      width="18"
      height="4.5"
      rx="1.5"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
    />
    <path
      d="M4.8 8.5h14.4v10a2 2 0 0 1-2 2H6.8a2 2 0 0 1-2-2v-10zM9.5 13h5"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
      strokeLinecap="round"
    />
  </svg>
);

/** Authentic 8 Preset Providers + Custom SVG Icons refined in Penpot */
export const ProviderIcon: React.FC<{ provider: ProviderId; size?: number }> = ({
  provider,
  size = 18,
}) => {
  switch (provider) {
    case 'deepseek':
      return (
        <svg width={size} height={size} viewBox="0 0 24 24" className="shrink-0">
          <path
            fill="#4D6BFE"
            d="M22.7 7.6c-.4-.7-1.5-.9-2.8-.2-.5.3-.9.6-1.3.9-.2-1.2-.8-2.6-1.8-3.4-.5-.4-1.1-.2-1.2.4-.1 1 .1 2.4.7 3.6-.5.5-1.1.8-1.8.8-1.1 0-1.9-.9-2.9-1.9C9.8 6 7.4 5 5.1 5.8 2.2 6.8.7 10.1 1.5 13.7c.8 3.6 4.1 6.3 8.1 6.7 2.2.2 4.2-.2 5.7-1.1.9.7 2.3 1.1 3.7.7.6-.2.7-.9.2-1.2-.7-.4-1.3-.9-1.6-1.5 1.7-1.4 2.8-3.5 3-5.8 1.2-.6 2.5-2.3 2.1-3.9zM6.1 10.6c2-.4 4.1.6 5.6 2.5 1.1 1.4 2 2.9 3.2 4-1.2.7-2.7 1-4.3.7-2.9-.5-5-2.6-5.5-5.3-.2-1 .2-1.7 1-1.9z"
          />
          <circle cx="15.8" cy="12.6" r="1.15" fill="#FFFFFF" />
        </svg>
      );
    case 'zai':
      return (
        <svg width={size} height={size} viewBox="0 0 24 24" className="shrink-0">
          <path fill="#0F172A" d="M5.2 4H13.0L11.1 7.5H3.3L5.2 4Z" />
          <path fill="#0F172A" d="M15.6 4H21.2L9.4 20H3.8L15.6 4Z" />
          <path fill="#0F172A" d="M12.9 16.5H20.7L18.8 20H11.0L12.9 16.5Z" />
        </svg>
      );
    case 'mimo':
      return (
        <svg width={size} height={size} viewBox="0 0 24 24" className="shrink-0">
          <rect x="1.5" y="1.5" width="21" height="21" rx="6" fill="#FF6900" />
          <path
            fill="#FFFFFF"
            d="M5 7.4H11.5C13.0 7.4 13.8 8.2 13.8 9.7V16.6H11.6V10.0C11.6 9.5 11.3 9.3 10.8 9.3H7.2V16.6H5V7.4Z"
          />
          <rect x="8.3" y="10.8" width="2.2" height="5.8" fill="#FFFFFF" />
          <rect x="16.8" y="7.4" width="2.2" height="9.2" fill="#FFFFFF" />
        </svg>
      );
    case 'openai':
      return (
        <svg width={size} height={size} viewBox="0 0 24 24" className="shrink-0">
          <path
            fill="#0F172A"
            d="M22.282 9.821a5.985 5.985 0 0 0-.516-4.91 6.046 6.046 0 0 0-6.51-2.9A6.065 6.065 0 0 0 4.981 4.18a5.985 5.985 0 0 0-3.998 2.9 6.046 6.046 0 0 0 .743 7.097 5.98 5.98 0 0 0 .51 4.911 6.051 6.051 0 0 0 6.515 2.9A5.985 5.985 0 0 0 13.26 24a6.056 6.056 0 0 0 5.772-4.206 5.99 5.99 0 0 0 3.997-2.9 6.056 6.056 0 0 0-.747-7.073zM13.26 22.43a4.476 4.476 0 0 1-2.876-1.04l.141-.081 4.779-2.758a.795.795 0 0 0 .392-.681v-6.737l2.02 1.168a.071.071 0 0 1 .038.052v5.583a4.504 4.504 0 0 1-4.494 4.494zM3.6 18.304a4.47 4.47 0 0 1-.535-3.014l.142.085 4.783 2.759a.771.771 0 0 0 .78 0l5.843-3.369v2.332a.08.08 0 0 1-.033.062L9.74 19.95a4.5 4.5 0 0 1-6.14-1.646zM2.34 7.896a4.485 4.485 0 0 1 2.366-1.973V11.6a.766.766 0 0 0 .388.676l5.815 3.355-2.02 1.168a.076.076 0 0 1-.071 0l-4.83-2.786A4.504 4.504 0 0 1 2.34 7.872zm16.597 3.855l-5.833-3.387L15.119 7.2a.076.076 0 0 1 .071 0l4.83 2.791a4.494 4.494 0 0 1-.676 8.105v-5.678a.79.79 0 0 0-.407-.667zm2.01-3.023l-.141-.085-4.774-2.782a.776.776 0 0 0-.785 0L9.409 9.23V6.897a.066.066 0 0 1 .028-.061l4.83-2.787a4.5 4.5 0 0 1 6.68 4.66zm-12.64 4.135l-2.02-1.164a.08.08 0 0 1-.038-.057V6.075a4.5 4.5 0 0 1 7.375-3.453l-.142.08L8.704 5.46a.795.795 0 0 0-.393.681zm1.097-2.365l2.602-1.5 2.607 1.5v2.999l-2.597 1.5-2.607-1.5Z"
          />
        </svg>
      );
    case 'kimi':
      return (
        <svg width={size} height={size} viewBox="0 0 16 16" className="shrink-0">
          <rect x="1.5" y="1.5" width="13" height="13" rx="3.2" fill="#0F172A" />
          <path
            d="M5 4.3v7.4M11 4.3L6.4 8l4.8 3.7"
            fill="none"
            stroke="#FFFFFF"
            strokeWidth="1.8"
            strokeLinecap="square"
          />
        </svg>
      );
    case 'minimax':
      return (
        <svg width={size} height={size} viewBox="0 0 16 16" className="shrink-0">
          <path
            d="M2.2 9.5v-3M5.1 12.2V3.8M8 13.8V2.2M10.9 11.6V4.4M13.8 9.5v-3"
            stroke="#E11D48"
            strokeWidth="1.9"
            strokeLinecap="round"
          />
        </svg>
      );
    case 'gemini':
      return (
        <svg width={size} height={size} viewBox="0 0 16 16" className="shrink-0">
          <path
            d="M8 1C8.45 5.2 10.8 7.55 15 8 10.8 8.45 8.45 10.8 8 15 7.55 10.8 5.2 8.45 1 8 5.2 7.55 7.55 5.2 8 1z"
            fill="#4F46E5"
          />
        </svg>
      );
    case 'claude':
      return (
        <svg width={size} height={size} viewBox="0 0 16 16" className="shrink-0">
          <path
            d="M8 1.6v12.8M1.6 8h12.8M3.4 3.4l9.2 9.2M12.6 3.4l-9.2 9.2"
            stroke="#D97706"
            strokeWidth="1.9"
            strokeLinecap="round"
          />
          <circle cx="8" cy="8" r="1.9" fill="#D97706" />
        </svg>
      );
    default:
      return (
        <svg width={size} height={size} viewBox="0 0 16 16" className="shrink-0">
          <path
            d="M8 1.8L9.9 6.1 14.2 8 9.9 9.9 8 14.2 6.1 9.9 1.8 8 6.1 6.1 8 1.8z"
            fill="none"
            stroke="#0F172A"
            strokeWidth="1.6"
          />
        </svg>
      );
  }
};

/** Pixel Chasing 2x2 Matrix Spinner for loading / thinking states */
export const PixelSpinner: React.FC<{ size?: number }> = ({ size = 14 }) => (
  <span
    className="inline-grid grid-cols-2 gap-[2px] shrink-0"
    style={{ width: size, height: size }}
  >
    <span className="bg-ink rounded-[1px] animate-pulse" style={{ animationDelay: '0ms' }} />
    <span className="bg-pink rounded-[1px] animate-pulse" style={{ animationDelay: '150ms' }} />
    <span className="bg-teal rounded-[1px] animate-pulse" style={{ animationDelay: '450ms' }} />
    <span className="bg-yellow rounded-[1px] animate-pulse" style={{ animationDelay: '300ms' }} />
  </span>
);
