import { useEffect, useRef, useState } from "preact/hooks";
import { BotIcon, CloseIcon, SendIcon, TrashIcon } from "./icons";
import { type Message, MessageBubble, TypingBubble } from "./MessageBubble";

export const QUICK_REPLIES: { label: string; message: string }[] = [
  { label: "Jadwal hari ini", message: "Jadwal praktikum hari ini" },
  { label: "Daftar lab", message: "Daftar lab" },
  { label: "Peraturan", message: "Apa saja peraturan lab?" },
  { label: "Aturan pakaian", message: "Aturan pakaian praktikum" },
  { label: "Modul", message: "Modul praktikum" },
  { label: "Asisten", message: "Berapa jumlah asisten?" },
  { label: "Kontak", message: "Kontak lab" },
];

const MAX_LENGTH = 500;

interface Props {
  messages: Message[];
  busy: boolean;
  onSend: (text: string) => void;
  onClear: () => void;
  onClose?: () => void; // hanya mode widget
}

export function ChatPanel({ messages, busy, onSend, onClear, onClose }: Props) {
  const [draft, setDraft] = useState("");
  const listRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  // Gulir ke pesan terbaru
  useEffect(() => {
    const el = listRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages.length, busy]);

  useEffect(() => {
    if (!busy) inputRef.current?.focus();
  }, [busy]);

  const submit = (e?: Event) => {
    e?.preventDefault();
    const text = draft.trim();
    if (!text || busy) return;
    setDraft("");
    onSend(text);
  };

  const remaining = MAX_LENGTH - draft.length;

  return (
    <section
      class="flex h-full flex-col overflow-hidden bg-iclabs-light text-iclabs-text night:bg-night-surface night:text-night-text"
      aria-label="Asisten ICLabs"
    >
      {/* Header */}
      <header class="bg-iclabs-gradient flex items-center gap-3 px-4 py-3 text-white">
        <span class="grid size-10 place-items-center rounded-full bg-white/15 ring-1 ring-white/25">
          <BotIcon class="size-5" />
        </span>
        <div class="min-w-0 flex-1">
          <h2 class="truncate text-base font-semibold leading-tight">Asisten ICLabs</h2>
          <p class="truncate text-xs text-blue-100">Laboratorium Komputer FIKOM UMI</p>
        </div>
        <button
          type="button"
          onClick={onClear}
          class="grid size-9 place-items-center rounded-full text-blue-100 transition hover:bg-white/15 hover:text-white focus-visible:outline-2 focus-visible:outline-white"
          title="Hapus riwayat percakapan"
          aria-label="Hapus riwayat percakapan"
        >
          <TrashIcon class="size-[1.15rem]" />
        </button>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            class="grid size-9 place-items-center rounded-full text-blue-100 transition hover:bg-white/15 hover:text-white focus-visible:outline-2 focus-visible:outline-white"
            aria-label="Tutup chat"
          >
            <CloseIcon class="size-5" />
          </button>
        )}
      </header>

      {/* Pesan */}
      <div ref={listRef} class="flex-1 space-y-4 overflow-y-auto px-4 py-5" aria-live="polite" aria-relevant="additions">
        {messages.length === 0 && <Welcome />}
        {messages.map((m, i) => (
          <MessageBubble
            key={m.id}
            message={m}
            // saran hanya aktif di pesan terakhir, agar riwayat lama tidak bisa diklik ulang
            onSuggest={i === messages.length - 1 ? onSend : undefined}
            disabled={busy}
          />
        ))}
        {busy && <TypingBubble />}
      </div>

      {/* Saran cepat */}
      <div
        class="flex gap-2 overflow-x-auto px-4 pb-2 [scrollbar-width:none] [mask-image:linear-gradient(to_right,black_88%,transparent)]"
        role="group"
        aria-label="Saran pertanyaan"
      >
        {QUICK_REPLIES.map((q) => (
          <button
            key={q.label}
            type="button"
            disabled={busy}
            onClick={() => onSend(q.message)}
            class="shrink-0 rounded-full border border-blue-200 bg-iclabs-soft px-3 py-1.5 text-xs font-medium text-iclabs-blue-dark transition hover:border-iclabs-blue hover:bg-blue-100 disabled:opacity-50 night:border-night-border night:bg-night-raised night:text-iclabs-sky night:hover:border-iclabs-sky"
          >
            {q.label}
          </button>
        ))}
      </div>

      {/* Input */}
      <form onSubmit={submit} class="border-t border-iclabs-border bg-white px-3 pb-2 pt-3 night:border-night-border night:bg-night-surface">
        <div class="flex items-center gap-2">
          <label class="sr-only" for="iclabs-chat-input">Tulis pertanyaan</label>
          <input
            ref={inputRef}
            id="iclabs-chat-input"
            type="text"
            autocomplete="off"
            maxLength={MAX_LENGTH}
            value={draft}
            onInput={(e) => setDraft((e.target as HTMLInputElement).value)}
            placeholder="Tanya jadwal, lab, aturan…"
            class="min-w-0 flex-1 rounded-full border border-iclabs-border bg-iclabs-light px-4 py-2.5 text-sm text-iclabs-text outline-none transition placeholder:text-slate-400 focus:border-iclabs-blue focus:ring-3 focus:ring-blue-100 night:border-night-border night:bg-night-raised night:text-night-text night:focus:ring-blue-900"
          />
          <button
            type="submit"
            disabled={busy || !draft.trim()}
            class="bg-iclabs-gradient grid size-11 shrink-0 place-items-center rounded-full text-white shadow-soft transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-40"
            aria-label="Kirim"
          >
            <SendIcon class="size-5" />
          </button>
        </div>
        <p class="mt-2 flex justify-between gap-2 px-1 text-[0.68rem] text-slate-400 night:text-night-muted">
          <span>Pertanyaan disimpan tanpa identitas untuk meningkatkan layanan chatbot.</span>
          {remaining <= 100 && <span class={remaining <= 20 ? "text-red-500" : ""}>{remaining}</span>}
        </p>
      </form>
    </section>
  );
}

function Welcome() {
  return (
    <div class="mx-auto max-w-sm py-6 text-center">
      <span class="bg-iclabs-gradient mx-auto mb-3 grid size-14 place-items-center rounded-2xl text-white shadow-panel">
        <BotIcon class="size-7" />
      </span>
      <h3 class="text-lg font-semibold text-iclabs-navy night:text-night-text">Halo! 👋</h3>
      <p class="mt-1 text-sm text-iclabs-muted night:text-night-muted">
        Saya asisten virtual ICLabs FIKOM UMI. Tanyakan jadwal praktikum, spesifikasi lab, peraturan,
        modul, atau asisten lab. Pilih salah satu topik di bawah untuk memulai.
      </p>
    </div>
  );
}
