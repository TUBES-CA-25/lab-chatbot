/**
 * <iclabs-chatbot> — Web Component chatbot ICLabs.
 *
 * Pemakaian:
 *   <iclabs-chatbot mode="page"></iclabs-chatbot>     halaman penuh (/chatbot/)
 *   <iclabs-chatbot mode="widget"></iclabs-chatbot>   tombol melayang di website ICLabs
 *   <script src="https://iclabs.fikom.umi.ac.id/chatbot/static/iclabs-chatbot.js" defer></script>
 *
 * Atribut:
 *   mode      "page" | "widget" (default "widget")
 *   api-base  URL API, default ditebak dari lokasi file script: .../chatbot/static/x.js -> .../chatbot/api/
 *   open      (mode widget) panel langsung terbuka saat halaman dimuat
 */
import { render } from "preact";
import { App, type Mode } from "./components/App";
import css from "./styles.css?inline";

// Harus dibaca saat script dieksekusi (null untuk module script di mode dev)
const scriptSrc = (document.currentScript as HTMLScriptElement | null)?.src;

function defaultApiBase(): string {
  // .../chatbot/static/iclabs-chatbot.js -> .../chatbot/api/
  if (scriptSrc) return new URL("../api/", scriptSrc).toString();
  return new URL("/api/", location.href).toString(); // mode dev (Vite proxy)
}

/**
 * @property milik Tailwind v4 tidak berlaku jika didefinisikan di dalam Shadow DOM,
 * jadi aturan itu dipasang sekali di <head> dokumen (aman: hanya mendaftarkan variabel CSS).
 */
function hoistAtProperties(): string {
  const atProps = css.match(/@property\s+--[\w-]+\s*\{[^}]*\}/g) ?? [];
  if (atProps.length && !document.getElementById("iclabs-chatbot-properties")) {
    const style = document.createElement("style");
    style.id = "iclabs-chatbot-properties";
    style.textContent = atProps.join("\n");
    document.head.appendChild(style);
  }
  return css;
}

class IclabsChatbot extends HTMLElement {
  static observedAttributes = ["mode", "api-base", "open"];
  private root?: ShadowRoot;

  connectedCallback() {
    if (!this.root) {
      this.root = this.attachShadow({ mode: "open" });
      const style = document.createElement("style");
      style.textContent = hoistAtProperties();
      this.root.appendChild(style);
    }
    this.renderApp();
  }

  attributeChangedCallback() {
    if (this.root) this.renderApp();
  }

  disconnectedCallback() {
    if (this.root) render(null, this.root);
  }

  private renderApp() {
    const mode: Mode = this.getAttribute("mode") === "page" ? "page" : "widget";
    const apiBase = this.getAttribute("api-base") || defaultApiBase();
    const base = apiBase.endsWith("/") ? apiBase : `${apiBase}/`;
    render(<App mode={mode} apiBase={base} startOpen={this.hasAttribute("open")} />, this.root!);
  }
}

if (!customElements.get("iclabs-chatbot")) {
  customElements.define("iclabs-chatbot", IclabsChatbot);
}
