"""
Fallback retrieval: dipakai saat matcher rule-based tidak mengenali pertanyaan.

Alur (lihat docs/plan-hybrid-rag.md, Fase 1 tanpa LLM):

    Mode hybrid (default): BM25 + sinonim DAN embedding Gemma, digabung dengan RRF
        BM25 & Gemma sepakat, mirip, jelas unggul -> "answer"
        cukup mirip (Gemma) atau BM25 yakin        -> "suggest"
        lainnya                                    -> "none"
    Mode BM25 (Gemma dimatikan / belum siap / gagal dimuat):
        yakin & jelas unggul -> "answer"  : jawab seperti rule-based untuk chunk itu
        cukup mirip          -> "suggest" : tawarkan 2-3 pertanyaan "Maksud Anda...?"
        lainnya              -> "none"    : jawaban "tidak paham" seperti biasa

Jawaban TIDAK dikarang: setiap chunk dipetakan ke pertanyaan yang dipahami rule-based
(mis. lab:multimedia -> "lab Multimedia"), lalu responder yang sudah ada menyusun jawabannya.
Pertanyaan yang sama dipakai sebagai isi tombol saran, sehingga klik saran selalu terjawab.
"""
from dataclasses import dataclass, field
from typing import Literal

from collections import defaultdict

from app.core.config import settings
from app.rag import bm25
from app.rag.chunks import Chunk
from app.rag.embedding import EmbeddingIndex, embedding_store

Mode = Literal["answer", "suggest", "none"]
Method = Literal["bm25", "hybrid"]

# Reciprocal Rank Fusion: skor = sum 1 / (RRF_K + peringkat) dari tiap metode
RRF_K = 60
RRF_DEPTH = 20
# Hasil BM25 yang skornya < 30% skor teratas dianggap tidak relevan untuk digabung
BM25_TAIL_RATIO = 0.3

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
    method: Method = "bm25"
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


def _suggestions(chunks: list[Chunk]) -> tuple[list[Suggestion], list[str]]:
    suggestions, refs, seen = [], [], set()
    for chunk in chunks:
        s = suggestion_for(chunk)
        if s and s.message not in seen:
            seen.add(s.message)
            suggestions.append(s)
            refs.append(chunk.id)
        if len(suggestions) == settings.retrieval_max_suggestions:
            break
    return suggestions, refs


def retrieve(question: str) -> RetrievalResult:
    """Cari chunk untuk pertanyaan yang tidak dikenali matcher, lalu putuskan mode jawaban"""
    emb_index = embedding_store.index() if settings.retrieval_embedding_enabled else None
    if emb_index is not None:
        return _retrieve_hybrid(question, emb_index)
    return _retrieve_bm25(question)


def _retrieve_hybrid(question: str, emb_index: EmbeddingIndex) -> RetrievalResult:
    """
    BM25 + Gemma. Dikalibrasi 13 Nov 2026 (docs/pengujian/06-hybrid-gemma.md):
    kesepakatan kedua metode adalah sinyal terkuat bahwa chunk teratas benar.
    """
    index = bm25.get_index()
    b_hits = index.search(question, k=RRF_DEPTH)
    g_hits = emb_index.search(embedding_store.embed_query(question), k=RRF_DEPTH)
    if not g_hits:
        return _retrieve_bm25(question)

    # Hanya hasil yang relevan bagi masing-masing metode yang ikut digabung. Tanpa ini, chunk
    # "lumayan" di ekor kedua daftar bisa mengumpulkan skor RRF dan mengalahkan chunk yang
    # jelas juara di salah satu metode.
    # BM25 hanya ikut jika kecocokannya bermakna (lolos syarat saran mode BM25)
    bm25_meaningful = bool(b_hits) and (
        index.best_matched_idf(question, b_hits[0].chunk.id) >= MIN_INFORMATIVE_IDF
        and index.confidence(question, b_hits[0].score) >= settings.retrieval_suggest_min
    )
    b_list = [h.chunk for h in b_hits if h.score >= BM25_TAIL_RATIO * b_hits[0].score] if bm25_meaningful else []
    g_list = [h.chunk for h in g_hits if h.similarity >= settings.retrieval_sim_floor]
    scores: dict[str, float] = defaultdict(float)
    by_id: dict[str, Chunk] = {}
    for ranking in (g_list, b_list):     # Gemma dulu: jika skor RRF seri, pilihan Gemma menang
        for rank, chunk in enumerate(ranking):
            scores[chunk.id] += 1 / (RRF_K + rank + 1)
            by_id.setdefault(chunk.id, chunk)
    if not scores:
        return RetrievalResult("none", g_hits[0].similarity, "hybrid")
    fused = [by_id[cid] for cid in sorted(scores, key=scores.get, reverse=True)]

    top = fused[0]
    sim = g_hits[0].similarity           # kemiripan tertinggi menurut Gemma
    agree = bool(b_hits) and b_hits[0].chunk.id == g_hits[0].chunk.id == top.id
    gap = g_hits[0].similarity - g_hits[1].similarity if len(g_hits) > 1 else 1.0

    mapped = chunk_query(top)
    if mapped and agree and sim >= settings.retrieval_sim_answer and gap >= settings.retrieval_sim_gap:
        category, query = mapped
        return RetrievalResult("answer", sim, "hybrid", category, query, references=[top.id])

    bm25_strong = bm25_meaningful and index.confidence(question, b_hits[0].score) >= settings.retrieval_answer_min
    if sim >= settings.retrieval_sim_suggest or bm25_strong:
        suggestions, refs = _suggestions(fused)
        if suggestions:
            return RetrievalResult("suggest", sim, "hybrid", references=refs, suggestions=suggestions)

    return RetrievalResult("none", sim, "hybrid")


def _retrieve_bm25(question: str) -> RetrievalResult:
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
        return RetrievalResult("answer", confidence, "bm25", category, query, references=[top.chunk.id])

    if confidence >= settings.retrieval_suggest_min:
        suggestions, refs = _suggestions([h.chunk for h in hits])
        if suggestions:
            return RetrievalResult("suggest", confidence, "bm25", references=refs, suggestions=suggestions)

    return RetrievalResult("none", confidence)
