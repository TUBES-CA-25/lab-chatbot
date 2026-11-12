/**
 * Klien API chatbot (backend FastAPI, lihat README bagian API).
 */

export type Category =
  | "jadwal" | "laboratorium" | "aturan" | "kontak" | "pimpinan" | "dokumen" | "asisten" | "greeting" | null;

/** rule = rule-based, retrieval = dari pencarian data, suggest = saran, fallback = tidak paham */
export type Source = "rule" | "retrieval" | "suggest" | "fallback";

export interface Suggestion {
  label: string;
  message: string;
}

export interface ChatReply {
  response: string;
  category: Category;
  session_id: string;
  source?: Source;
  references?: string[];
  suggestions?: Suggestion[];
}

export interface HistoryItem {
  user: string;
  bot: string;
  category: Category;
  timestamp: string;
}

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

// Kunci sama dengan tampilan lama (view/), agar riwayat pengguna tidak hilang saat migrasi
const SESSION_KEY = "iclabs_session_id";

function readSession(): string | null {
  try {
    return localStorage.getItem(SESSION_KEY);
  } catch {
    return null; // mode privat / storage diblokir
  }
}

function saveSession(id: string): void {
  try {
    localStorage.setItem(SESSION_KEY, id);
  } catch {
    /* riwayat hanya bertahan selama halaman terbuka */
  }
}

export class ChatApi {
  private sessionId: string | null = readSession();

  constructor(private readonly base: string) {}

  get hasSession(): boolean {
    return this.sessionId !== null;
  }

  private headers(extra: Record<string, string> = {}): Record<string, string> {
    return this.sessionId ? { ...extra, "X-Session-ID": this.sessionId } : extra;
  }

  private url(path: string): string {
    return new URL(path, this.base).toString();
  }

  async send(message: string): Promise<ChatReply> {
    let res: Response;
    try {
      res = await fetch(this.url("chat"), {
        method: "POST",
        headers: this.headers({ "Content-Type": "application/json" }),
        body: JSON.stringify({ message }),
      });
    } catch {
      throw new ApiError("Tidak dapat terhubung ke server. Periksa koneksi internet Anda.", 0);
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok || typeof data.response !== "string") {
      throw new ApiError(data.error || `Terjadi kesalahan (kode ${res.status}).`, res.status);
    }
    if (data.session_id) {
      this.sessionId = data.session_id;
      saveSession(data.session_id);
    }
    return data as ChatReply;
  }

  async history(): Promise<HistoryItem[]> {
    if (!this.sessionId) return [];
    try {
      const res = await fetch(this.url("history"), { headers: this.headers() });
      if (!res.ok) return [];
      const data = await res.json();
      return Array.isArray(data.history) ? data.history : [];
    } catch {
      return [];
    }
  }

  async clear(): Promise<void> {
    if (!this.sessionId) return;
    await fetch(this.url("history"), { method: "DELETE", headers: this.headers() }).catch(() => undefined);
  }
}
