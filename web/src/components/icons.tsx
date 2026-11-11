/** Ikon SVG inline (gaya garis seperti Remix Icon yang dipakai website ICLabs) */
type IconProps = { class?: string };

const base = (cls?: string) => `inline-block shrink-0 ${cls ?? "size-5"}`;

export const ChatIcon = ({ class: c }: IconProps) => (
  <svg class={base(c)} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true">
    <path stroke-linecap="round" stroke-linejoin="round"
      d="M7.5 8.25h9m-9 3H12m-9.75 1.51c0 1.6 1.123 2.994 2.707 3.227 1.087.16 2.185.283 3.293.369V21l4.076-4.076a1.526 1.526 0 0 1 1.037-.443 48.282 48.282 0 0 0 5.68-.494c1.584-.233 2.707-1.626 2.707-3.228V6.741c0-1.602-1.123-2.995-2.707-3.228A48.394 48.394 0 0 0 12 3c-2.392 0-4.744.175-7.043.513C3.373 3.746 2.25 5.14 2.25 6.741v6.018Z" />
  </svg>
);

export const BotIcon = ({ class: c }: IconProps) => (
  <svg class={base(c)} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true">
    <rect x="4" y="7" width="16" height="12" rx="4" />
    <path stroke-linecap="round" d="M12 3v4M9 12.5h.01M15 12.5h.01M9.5 16h5" />
  </svg>
);

export const SendIcon = ({ class: c }: IconProps) => (
  <svg class={base(c)} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
    <path d="M3.478 2.404a.75.75 0 0 0-.926.941l2.432 7.905H13.5a.75.75 0 0 1 0 1.5H4.984l-2.432 7.905a.75.75 0 0 0 .926.94 60.519 60.519 0 0 0 18.445-8.986.75.75 0 0 0 0-1.218A60.517 60.517 0 0 0 3.478 2.404Z" />
  </svg>
);

export const CloseIcon = ({ class: c }: IconProps) => (
  <svg class={base(c)} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
    <path stroke-linecap="round" d="M6 6l12 12M18 6 6 18" />
  </svg>
);

export const TrashIcon = ({ class: c }: IconProps) => (
  <svg class={base(c)} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true">
    <path stroke-linecap="round" stroke-linejoin="round"
      d="M4 7h16M10 11v6M14 11v6M5 7l1 12a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2l1-12M9 7V4h6v3" />
  </svg>
);
