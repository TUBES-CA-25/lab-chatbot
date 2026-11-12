import { useCallback, useEffect, useMemo, useRef, useState } from "preact/hooks";
import { ApiError, ChatApi } from "../lib/api";
import { useIclabsNight } from "../lib/theme";
import { ChatPanel } from "./ChatPanel";
import { ChatIcon, CloseIcon } from "./icons";
import type { Message, Role } from "./MessageBubble";

export type Mode = "page" | "widget";

let nextId = 1;
const msg = (role: Role, text: string, time = new Date(), suggestions?: Message["suggestions"]): Message => ({
  id: nextId++, role, text, time, suggestions,
});

export function App({ mode, apiBase, startOpen = false }: { mode: Mode; apiBase: string; startOpen?: boolean }) {
  const api = useMemo(() => new ChatApi(apiBase), [apiBase]);
  const night = useIclabsNight();
  const [messages, setMessages] = useState<Message[]>([]);
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState(mode === "page" || startOpen);
  const historyLoaded = useRef(false);

  // Muat riwayat saat panel pertama kali dibuka
  useEffect(() => {
    if (!open || historyLoaded.current) return;
    historyLoaded.current = true;
    api.history().then((items) => {
      if (!items.length) return;
      setMessages((current) => [
        ...items.flatMap((h) => {
          const t = new Date(h.timestamp);
          return [msg("user", h.user, t), msg("bot", h.bot, t)];
        }),
        ...current,
      ]);
    });
  }, [open, api]);

  const send = useCallback(async (text: string) => {
    setMessages((m) => [...m, msg("user", text)]);
    setBusy(true);
    try {
      const reply = await api.send(text);
      setMessages((m) => [...m, msg("bot", reply.response, new Date(), reply.suggestions)]);
    } catch (e) {
      const text = e instanceof ApiError ? e.message : "Maaf, terjadi kesalahan. Silakan coba lagi.";
      setMessages((m) => [...m, msg("error", text)]);
    } finally {
      setBusy(false);
    }
  }, [api]);

  const clear = useCallback(async () => {
    if (!confirm("Hapus semua riwayat percakapan?")) return;
    await api.clear();
    setMessages([]);
  }, [api]);

  // Esc menutup widget
  useEffect(() => {
    if (mode !== "widget" || !open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [mode, open]);

  const panel = (
    <ChatPanel
      messages={messages}
      busy={busy}
      onSend={send}
      onClear={clear}
      onClose={mode === "widget" ? () => setOpen(false) : undefined}
    />
  );

  if (mode === "page") {
    return (
      <div class={`${night ? "night" : ""} flex h-full justify-center font-sans sm:p-6`}>
        <div class="h-full w-full max-w-3xl overflow-hidden sm:rounded-card sm:border sm:border-iclabs-border sm:shadow-panel night:sm:border-night-border">
          {panel}
        </div>
      </div>
    );
  }

  // Mode widget: tombol melayang + panel di pojok kanan bawah (layar penuh di HP)
  return (
    <div class={`${night ? "night" : ""} font-sans`}>
      {open && (
        <div
          class="animate-panel-in fixed inset-0 z-[2147483000] overflow-hidden sm:inset-auto sm:bottom-24 sm:right-6 sm:h-[min(640px,calc(100vh-8rem))] sm:w-[400px] sm:rounded-card sm:border sm:border-iclabs-border sm:shadow-panel night:sm:border-night-border"
          role="dialog"
          aria-modal="false"
          aria-label="Chat Asisten ICLabs"
        >
          {panel}
        </div>
      )}
      <button
        type="button"
        onClick={() => setOpen(!open)}
        class={`bg-iclabs-gradient fixed bottom-6 right-6 z-[2147483001] grid size-14 place-items-center rounded-full text-white shadow-panel transition hover:scale-105 focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-iclabs-sky ${open ? "max-sm:hidden" : ""}`}
        aria-label={open ? "Tutup chat Asisten ICLabs" : "Buka chat Asisten ICLabs"}
        aria-expanded={open}
      >
        {open ? <CloseIcon class="size-6" /> : <ChatIcon class="size-7" />}
      </button>
    </div>
  );
}
