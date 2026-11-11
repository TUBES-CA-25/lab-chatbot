import type { ComponentChildren } from "preact";

const URL_PATTERN = /(https?:\/\/[^\s<>"']+)/g;
const TRAILING_PUNCT = /[.,;:!?)\]]+$/;

/**
 * Ubah URL http(s) di teks jawaban menjadi link yang bisa diklik.
 * Aman: teks lain dirender sebagai teks (Preact meng-escape otomatis), dan hanya
 * skema http/https yang dijadikan <a>, jadi "javascript:" dan sejenisnya tidak mungkin lolos.
 */
export function linkify(text: string): ComponentChildren[] {
  const parts: ComponentChildren[] = [];
  let last = 0;
  for (const match of text.matchAll(URL_PATTERN)) {
    const start = match.index ?? 0;
    let url = match[0];
    const trailing = url.match(TRAILING_PUNCT)?.[0] ?? "";
    url = url.slice(0, url.length - trailing.length);

    if (start > last) parts.push(text.slice(last, start));
    parts.push(
      <a
        href={url}
        target="_blank"
        rel="noopener noreferrer"
        class="break-all font-medium text-iclabs-blue underline decoration-iclabs-blue/40 underline-offset-2 hover:decoration-iclabs-blue night:text-iclabs-sky night:decoration-iclabs-sky/40"
      >
        {shortLabel(url)}
      </a>,
    );
    if (trailing) parts.push(trailing);
    last = start + match[0].length;
  }
  if (last < text.length) parts.push(text.slice(last));
  return parts;
}

/** Tampilkan URL lebih ringkas: "iclabs.fikom.umi.ac.id/…/berkas" */
function shortLabel(url: string): string {
  try {
    const u = new URL(url);
    const segs = u.pathname.split("/").filter(Boolean);
    const tail = segs.length > 2 ? `/…/${segs.slice(-2).join("/")}` : u.pathname;
    return `${u.host}${tail === "/" ? "" : tail}`;
  } catch {
    return url;
  }
}
