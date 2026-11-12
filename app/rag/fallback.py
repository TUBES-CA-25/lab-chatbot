"""
Fallback retrieval: dipakai saat matcher rule-based tidak mengenali pertanyaan.

Alur (lihat docs/plan-hybrid-rag.md, Fase 1 tanpa LLM):

    BM25 + sinonim -> chunk teratas + skor keyakinan (0..1)
        yakin & jelas unggul -> "answer"  : jawab seperti rule-based untuk chunk itu
        cukup mirip          -> "suggest" : tawarkan 2-3 pertanyaan "Maksud Anda...?"
        lainnya              -> "none"    : jawaban "tidak paham" seperti biasa

Jawaban TIDAK dikarang: setiap chunk dipetakan ke pertanyaan yang dipahami rule-based
(mis. lab:multimedia -> "lab Multimedia"), lalu responder yang sudah ada menyusun jawabannya.
Pertanyaan yang sama dipakai sebagai isi tombol saran, sehingga klik saran selalu terjawab.
"""
from dataclasses import dataclass, field
from typing import Literal

from app.core.config import settings
from app.rag import bm25
from app.rag.chunks import Chunk

Mode = Literal["answer", "suggest", "none"]

# Minimal satu kata yang cocok harus cukup khas (muncul di < ~35% chunk)
MIN_INFORMATIVE_IDF = 1.0

ANSWER_PREFIX = "Mungkin ini yang Anda cari:\n\n"
SUGGEST_TEXT = "Maaf, saya belum yakin maksud pertanyaan Anda. Mungkin maksud Anda salah satu ini:"

# section chunk -> kategori rule-based
SECTION_CATEGORY = {
    "jadwal": "jadwal",
    "laboratorium": "laboratorium",
    "asisten": "asisten",
    "peraturan": "aturan",
    "sanksi": "aturan",
    "pakaian": "aturan",
    "kontak": "kontak",
    "pimpinan": "pimpinan",
    "dokumen": "dokumen",
}


@dataclass(frozen=True)
class Suggestion:
    label: str     # teks tombol
    message: str   # pertanyaan yang dikirim saat tombol diklik


@dataclass
class RetrievalResult:
    mode: Mode
    confidence: float = 0.0
    category: str | None = None
    query: str | None = None                      # pertanyaan rule-based pengganti (mode answer)
    references: list[str] = field(default_factory=list)
    suggestions: list[Suggestion] = field(default_factory=list)


def chunk_query(chunk: Chunk) -> tuple[str, str] | None:
    """Chunk -> (kategori, pertanyaan yang dipahami rule-based). None jika tidak bisa dipetakan."""
    category = SECTION_CATEGORY.get(chunk.section)
    if category is None:
        return None
    if chunk.section == "jadwal":
        # judul: "Jadwal praktikum hari Senin di lab Multimedia"
        rest = chunk.title.removeprefix("Jadwal praktikum hari ")
        hari, _, lab = rest.partition(" di lab ")
        query = f"jadwal hari {hari} lab {lab}" if lab else chunk.title
    elif chunk.section == "laboratorium":
        # judul: "Laboratorium Multimedia" / "Ruang riset Research Room 1"
        nama = chunk.title.removeprefix("Laboratorium ").removeprefix("Ruang riset ")
        query = f"lab {nama}"
    elif chunk.section == "sanksi":
        query = "sanksi pelanggaran lab"
    elif chunk.section == "pakaian":
        query = f"aturan pakaian {chunk.id.partition(':')[2]}"
    elif chunk.section == "kontak":
        query = "kontak lab"
    elif chunk.section == "pimpinan":
        query = "pimpinan lab"
    else:
        # asisten: "Asisten Nama", peraturan: "Peraturan: Judul", dokumen: "Modul praktikum"
        query = chunk.title
    return category, query


def suggestion_for(chunk: Chunk) -> Suggestion | None:
    mapped = chunk_query(chunk)
    return Suggestion(label=chunk.title, message=mapped[1]) if mapped else None


def retrieve(question: str) -> RetrievalResult:
    """Cari chunk untuk pertanyaan yang tidak dikenali matcher, lalu putuskan mode jawaban"""
    index = bm25.get_index()
    hits = index.search(question, k=max(settings.retrieval_max_suggestions, 2))
    if not hits:
        return RetrievalResult("none")

    top = hits[0]
    if index.best_matched_idf(question, top.chunk.id) < MIN_INFORMATIVE_IDF:
        # hanya cocok lewat kata umum ("lab", "jadwal", "asisten") -> jangan menebak
        return RetrievalResult("none")
    confidence = index.confidence(question, top.score)
    second = hits[1].score if len(hits) > 1 else 0.0
    margin = (top.score - second) / top.score if top.score else 0.0

    mapped = chunk_query(top.chunk)
    if (mapped and confidence >= settings.retrieval_answer_min
            and margin >= settings.retrieval_answer_margin):
        category, query = mapped
        return RetrievalResult("answer", confidence, category, query, references=[top.chunk.id])

    if confidence >= settings.retrieval_suggest_min:
        suggestions, seen = [], set()
        for hit in hits:
            s = suggestion_for(hit.chunk)
            if s and s.message not in seen:
                seen.add(s.message)
                suggestions.append(s)
            if len(suggestions) == settings.retrieval_max_suggestions:
                break
        if suggestions:
            return RetrievalResult("suggest", confidence,
                                   references=[h.chunk.id for h in hits[:len(suggestions)]],
                                   suggestions=suggestions)

    return RetrievalResult("none", confidence)
