import { linkify } from "../lib/linkify";
import { BotIcon } from "./icons";

export type Role = "user" | "bot" | "error";

export interface Message {
  id: number;
  role: Role;
  text: string;
  time: Date;
}

const timeFmt = new Intl.DateTimeFormat("id-ID", { hour: "2-digit", minute: "2-digit" });

export function MessageBubble({ message }: { message: Message }) {
  const { role, text, time } = message;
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
          {isUser ? text : linkify(text)}
        </div>
        <time class="mt-1 px-1 text-[0.7rem] text-slate-400 night:text-night-muted" dateTime={time.toISOString()}>
          {timeFmt.format(time)}
        </time>
      </div>
    </div>
  );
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
