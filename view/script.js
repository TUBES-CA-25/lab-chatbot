// Alamat backend. "api" (relatif, tanpa "/" di depan) mengikuti lokasi halaman,
// sehingga tetap benar saat di-deploy di sub-path, mis. https://iclabs.fikom.umi.ac.id/chatbot/
// -> https://iclabs.fikom.umi.ac.id/chatbot/api/chat. Jika frontend dipisah nanti,
// ganti dengan URL lengkap, mis. "https://iclabs.fikom.umi.ac.id/chatbot/api".
const API_BASE = "api";

// Session id diberikan server di response /chat, disimpan di browser,
// lalu dikirim lagi lewat header X-Session-ID agar riwayat tersambung.
const SESSION_KEY = "iclabs_session_id";

function getSessionId() {
  try {
    return localStorage.getItem(SESSION_KEY);
  } catch {
    return null;
  }
}

function saveSessionId(id) {
  try {
    if (id) localStorage.setItem(SESSION_KEY, id);
  } catch {
    /* localStorage tidak tersedia (mode privat) -> riwayat hanya bertahan selama halaman terbuka */
  }
}

function apiHeaders(extra = {}) {
  const id = getSessionId();
  return id ? { ...extra, "X-Session-ID": id } : extra;
}

const chatbox = document.getElementById("chatbox");
const input = document.getElementById("userInput");
const sendBtn = document.getElementById("sendBtn");
const clearBtn = document.getElementById("clearBtn");
const quickReplyButtons = document.querySelectorAll(".quick-reply");

const WELCOME_TEXT = "Tanya apa saja tentang lab, atau pilih salah satu topik di bawah.";

function formatTime(date = new Date()) {
  return date.toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit" });
}

function showWelcome() {
  chatbox.innerHTML = "";
  const p = document.createElement("p");
  p.id = "welcome";
  p.className = "text-center text-gray-500";
  p.textContent = WELCOME_TEXT;
  chatbox.appendChild(p);
}

function addMessage(text, sender, time = new Date()) {
  document.getElementById("welcome")?.remove();

  const styles = {
    user: "ml-auto bg-blue-500 text-white",
    bot: "mr-auto bg-gray-200",
    error: "mr-auto bg-red-100 text-red-700",
  };

  const wrapper = document.createElement("div");
  wrapper.className = "flex flex-col mb-3";

  const bubble = document.createElement("div");
  bubble.className = `message p-3 rounded-lg ${styles[sender] || styles.bot}`;
  // textContent (bukan innerHTML) agar teks tidak pernah dieksekusi sebagai HTML (anti-XSS)
  bubble.textContent = text;

  const ts = document.createElement("div");
  ts.className = `timestamp ${sender === "user" ? "text-right" : ""}`;
  ts.textContent = formatTime(time);

  wrapper.append(bubble, ts);
  chatbox.appendChild(wrapper);
  chatbox.scrollTop = chatbox.scrollHeight;
}

function setTyping(isTyping) {
  document.getElementById("typing-indicator")?.remove();
  if (!isTyping) return;
  const div = document.createElement("div");
  div.id = "typing-indicator";
  div.className = "typing-indicator";
  div.innerHTML = '<div class="typing-dot"></div>'.repeat(3);
  chatbox.appendChild(div);
  chatbox.scrollTop = chatbox.scrollHeight;
}

function setBusy(busy) {
  sendBtn.disabled = busy;
  quickReplyButtons.forEach((b) => (b.disabled = busy));
}

async function sendMessage(text) {
  const msg = (text ?? input.value).trim();
  if (!msg || sendBtn.disabled) return;

  addMessage(msg, "user");
  input.value = "";
  setBusy(true);
  setTyping(true);

  try {
    const res = await fetch(`${API_BASE}/chat`, {
      method: "POST",
      headers: apiHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ message: msg }),
    });
    const data = await res.json().catch(() => ({}));

    setTyping(false);
    if (res.ok && data.response) {
      saveSessionId(data.session_id);
      addMessage(data.response, "bot");
    } else {
      addMessage(data.error || `Terjadi kesalahan (kode ${res.status}).`, "error");
    }
  } catch (error) {
    setTyping(false);
    addMessage("Maaf, terjadi kesalahan koneksi. Silakan coba lagi.", "error");
    console.error("Error:", error);
  } finally {
    setBusy(false);
    input.focus();
  }
}

async function loadHistory() {
  try {
    if (!getSessionId()) return;
    const res = await fetch(`${API_BASE}/history`, { headers: apiHeaders() });
    if (!res.ok) return;
    const { history = [] } = await res.json();
    for (const item of history) {
      const time = item.timestamp ? new Date(item.timestamp) : new Date();
      addMessage(item.user, "user", time);
      addMessage(item.bot, "bot", time);
    }
  } catch (error) {
    console.error("Gagal memuat riwayat:", error);
  }
}

async function clearHistory() {
  if (!confirm("Hapus semua riwayat percakapan?")) return;
  try {
    await fetch(`${API_BASE}/history`, { method: "DELETE", headers: apiHeaders() });
    showWelcome();
  } catch (error) {
    console.error("Error clearing history:", error);
  }
}

sendBtn.addEventListener("click", () => sendMessage());
clearBtn.addEventListener("click", clearHistory);
input.addEventListener("keydown", (e) => {
  if (e.key === "Enter") sendMessage();
});
quickReplyButtons.forEach((btn) =>
  btn.addEventListener("click", () => sendMessage(btn.dataset.msg))
);

showWelcome();
loadHistory();
input.focus();
