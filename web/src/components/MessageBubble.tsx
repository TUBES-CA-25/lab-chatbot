import type { Suggestion } from "../lib/api";
import { linkify } from "../lib/linkify";
import { BotIcon } from "./icons";

export type Role = "user" | "bot" | "error";

export interface Message {
  id: number;
  role: Role;
  text: string;
  time: Date;
  suggestions?: Suggestion[]; // tombol "Maksud Anda...?" (jawaban source=suggest)
}

const timeFmt = new Intl.DateTimeFormat("id-ID", { hour: "2-digit", minute: "2-digit" });

interface BubbleProps {
  message: Message;
  onSuggest?: (text: string) => void;
  disabled?: boolean;
}

export function MessageBubble({ message, onSuggest, disabled }: BubbleProps) {
  const { role, text, time, suggestions } = message;
  const showSuggestions = !!onSuggest && !!suggestions?.length;
  const isUser = role === "user";

  const bubble = {
    user: "bg-iclabs-gradient text-white rounded-2xl rounded-br-md shadow-soft",
    bot: "bg-white text-iclabs-text border border-iclabs-border rounded-2xl rounded-bl-md shadow-soft " +
      "night:bg-night-raised night:text-night-text night:border-night-border",
    error: "bg-red-50 text-red-700 border border-red-200 rounded-2xl rounded-bl-md " +
      "night:bg-red-950/40 night:text-red-200 night:border-red-900",
  }[role];

  return (
    <div class={`flex items-end gap-2 ${isUser ? "justify-end" : "justify-start"}`}>
      {!isUser && (
        <span
          class="mb-5 grid size-7 shrink-0 place-items-center rounded-full bg-iclabs-soft text-iclabs-blue night:bg-night-raised night:text-iclabs-sky"
          aria-hidden="true"
        >
          <BotIcon class="size-4" />
        </span>
      )}
      <div class={`flex max-w-[85%] flex-col ${isUser ? "items-end" : "items-start"}`}>
        <div class={`whitespace-pre-line break-words px-3.5 py-2.5 text-[0.92rem] leading-relaxed ${bubble}`}>
          {/* Teks pengguna ditampilkan apa adanya; link hanya dibuat untuk jawaban bot */}
          {/* Jika ada tombol saran, daftar "• saran" di teks tidak perlu diulang */}
          {isUser ? text : linkify(showSuggestions ? stripSuggestionList(text, suggestions!) : text)}
        </div>
        {showSuggestions && (
          <div class="mt-2 flex flex-col items-start gap-1.5" role="group" aria-label="Saran pertanyaan">
            {suggestions!.map((s) => (
              <button
                key={s.message}
                type="button"
                disabled={disabled}
                onClick={() => onSuggest!(s.message)}
                class="max-w-full rounded-xl border border-blue-200 bg-iclabs-soft px-3 py-1.5 text-left text-xs font-medium text-iclabs-blue-dark transition hover:border-iclabs-blue hover:bg-blue-100 disabled:opacity-50 night:border-night-border night:bg-night-raised night:text-iclabs-sky night:hover:border-iclabs-sky"
              >
                {s.label}
              </button>
            ))}
          </div>
        )}
        <time class="mt-1 px-1 text-[0.7rem] text-slate-400 night:text-night-muted" dateTime={time.toISOString()}>
          {timeFmt.format(time)}
        </time>
      </div>
    </div>
  );
}

/** Buang baris "• label" yang sudah ditampilkan sebagai tombol */
function stripSuggestionList(text: string, suggestions: Suggestion[]): string {
  const labels = new Set(suggestions.map((s) => `• ${s.label}`));
  return text
    .split("\n")
    .filter((line) => !labels.has(line.trim()))
    .join("\n")
    .trim();
}

export function TypingBubble() {
  return (
    <div class="flex items-end gap-2" role="status" aria-label="Asisten sedang mengetik">
      <span class="grid size-7 shrink-0 place-items-center rounded-full bg-iclabs-soft text-iclabs-blue night:bg-night-raised night:text-iclabs-sky">
        <BotIcon class="size-4" />
      </span>
      <div class="flex gap-1 rounded-2xl rounded-bl-md border border-iclabs-border bg-white px-4 py-3.5 night:border-night-border night:bg-night-raised">
        {[0, 1, 2].map((i) => (
          <span
            key={i}
            class="animate-typing size-1.5 rounded-full bg-iclabs-sky"
            style={{ animationDelay: `${i * 0.15}s` }}
          />
        ))}
      </div>
    </div>
  );
}
