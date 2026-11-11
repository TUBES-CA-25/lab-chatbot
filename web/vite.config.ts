/**
 * Build menghasilkan dua file di web/dist/:
 *   - iclabs-chatbot.js : Web Component <iclabs-chatbot> (CSS sudah di dalamnya)
 *   - index.html        : halaman penuh untuk https://iclabs.fikom.umi.ac.id/chatbot/
 *
 * FastAPI menyajikan web/dist di "/" dan "/static/".
 * Mode dev: `npm run dev` + backend di :8000 (request /api diteruskan lewat proxy).
 */
import preact from "@preact/preset-vite";
import tailwindcss from "@tailwindcss/vite";
import { defineConfig, type Plugin } from "vite";

const PAGE_HTML = `<!doctype html>
<html lang="id">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <meta name="description" content="Asisten virtual Laboratorium ICLabs FIKOM UMI" />
    <title>Asisten ICLabs</title>
    <link rel="preconnect" href="https://fonts.googleapis.com" />
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet" />
    <script>
      // Ikuti tema website ICLabs (kunci localStorage yang sama: "theme" = day/night)
      try {
        var t = localStorage.getItem("theme");
        if (t === "night" || (!t && matchMedia("(prefers-color-scheme: dark)").matches)) {
          document.documentElement.classList.add("night-mode");
        }
      } catch (e) {}
    </script>
    <style>
      html, body { margin: 0; height: 100%; background: #f8fbff; }
      html.night-mode, html.night-mode body { background: #0b0f19; }
    </style>
  </head>
  <body>
    <iclabs-chatbot mode="page"></iclabs-chatbot>
    <script src="static/iclabs-chatbot.js" defer></script>
  </body>
</html>
`;

/** Tulis index.html halaman penuh ke dist (mode library tidak membuat HTML) */
function pageHtml(): Plugin {
  return {
    name: "iclabs-page-html",
    apply: "build",
    generateBundle() {
      this.emitFile({ type: "asset", fileName: "index.html", source: PAGE_HTML });
    },
  };
}

export default defineConfig({
  plugins: [preact(), tailwindcss(), pageHtml()],
  server: {
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
    lib: {
      entry: "src/element.tsx",
      name: "IclabsChatbot",
      formats: ["iife"],
      fileName: () => "iclabs-chatbot.js",
    },
  },
});
