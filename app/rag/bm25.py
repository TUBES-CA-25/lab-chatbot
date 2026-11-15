"""
Retriever BM25 (Okapi BM25) tanpa dependency.

skor(dokumen, query) = sum_{kata di query} IDF(kata) * TF*(k1+1) / (TF + k1*(1 - b + b*panjang/rata2_panjang))

- IDF  : kata yang jarang (mis. nama asisten, "microcontroller") bernilai lebih tinggi
- k1   : titik jenuh frekuensi kata (kata muncul 10x tidak 10x lebih penting)
- b    : normalisasi panjang dokumen (dokumen panjang tidak otomatis menang)
"""
import math
from collections import Counter
from dataclasses import dataclass
from typing import Callable
from threading import Lock

from app.rag.chunks import Chunk, build_chunks
from app.rag.synonyms import expand
from app.rag.text import analyze


@dataclass
class Hit:
    chunk: Chunk
    score: float


class BM25Index:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75,
                 analyzer: Callable[[str], list[str]] = analyze):
        self.chunks = chunks
        self.k1, self.b = k1, b
        self._analyzer = analyzer   # bisa diganti untuk eksperimen (mis. stemmer Sastrawi)
        # judul ikut diindeks (dua kali) agar kata di judul sedikit lebih berbobot
        self._tf = [Counter(analyzer(f"{c.title} {c.title} {c.text}")) for c in chunks]
        self._pos = {c.id: i for i, c in enumerate(chunks)}
        self._len = [sum(tf.values()) for tf in self._tf]
        self._avg = (sum(self._len) / len(self._len)) if self._len else 0.0
        df = Counter(term for tf in self._tf for term in tf)
        n = len(chunks)
        self._idf = {t: math.log((n - f + 0.5) / (f + 0.5) + 1.0) for t, f in df.items()}
        # kata yang tidak ada di data dianggap paling langka (lihat confidence)
        self._max_idf = max(self._idf.values(), default=0.0)

    def score(self, query_terms: dict[str, float], i: int) -> float:
        """query_terms: {term: bobot}; bobot 1.0 untuk kata user, lebih kecil untuk sinonim"""
        tf, length = self._tf[i], self._len[i]
        s = 0.0
        for term, weight in query_terms.items():
            f = tf.get(term)
            if not f:
                continue
            norm = self.k1 * (1 - self.b + self.b * length / self._avg) if self._avg else self.k1
            s += weight * self._idf.get(term, 0.0) * f * (self.k1 + 1) / (f + norm)
        return s

    def query_terms(self, query: str, synonyms: bool = True) -> dict[str, float]:
        """synonyms=True: query diperluas dengan kamus sinonim (app/rag/synonyms.py)"""
        if synonyms:
            return expand(query, self._analyzer)
        terms: dict[str, float] = {}
        for t in self._analyzer(query):
            terms[t] = terms.get(t, 0.0) + 1.0
        return terms

    def confidence(self, query: str, score: float, synonyms: bool = True) -> float:
        """
        Skor BM25 dinormalisasi ke 0..1: seberapa besar bagian query yang cocok.

        Pembaginya adalah skor tertinggi yang mungkin untuk query ini (setiap kata cocok
        dengan frekuensi tak hingga). Kata yang tidak ada di data sama sekali dihitung
        dengan IDF tertinggi, sehingga pertanyaan di luar topik ("resep kue lab")
        mendapat keyakinan rendah walau satu katanya cocok.
        """
        ceiling = sum(w * self._idf.get(t, self._max_idf) * (self.k1 + 1)
                      for t, w in self.query_terms(query, synonyms).items())
        return min(score / ceiling, 1.0) if ceiling > 0 else 0.0

    def best_matched_idf(self, query: str, chunk_id: str, synonyms: bool = True) -> float:
        """
        IDF tertinggi dari kata query yang benar-benar ada di chunk ini.
        Rendah (< 1) berarti chunk hanya cocok lewat kata umum seperti "lab" atau "jadwal".
        """
        i = self._pos.get(chunk_id)
        if i is None:
            return 0.0
        tf = self._tf[i]
        return max((self._idf.get(t, 0.0) for t in self.query_terms(query, synonyms) if t in tf), default=0.0)

    def search(self, query: str, k: int = 5, sections: set[str] | None = None,
               synonyms: bool = True) -> list[Hit]:
        terms = self.query_terms(query, synonyms)
        if not terms:
            return []
        hits = [
            Hit(c, self.score(terms, i))
            for i, c in enumerate(self.chunks)
            if sections is None or c.section in sections
        ]
        hits = [h for h in hits if h.score > 0]
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:k]


# --- Indeks bersama, dibangun ulang otomatis setiap knowledge base dimuat ulang ----------
_cache: dict = {"version": None, "index": None}
_cache_lock = Lock()


def get_index() -> BM25Index:
    from app.services import knowledge_base as kb  # import lokal: hindari impor melingkar

    with _cache_lock:
        if _cache["version"] != kb.VERSION or _cache["index"] is None:
            _cache["index"] = BM25Index(build_chunks(kb.KB))
            _cache["version"] = kb.VERSION
        return _cache["index"]


def search(query: str, k: int = 5, sections: set[str] | None = None,
           synonyms: bool = True) -> list[Hit]:
    return get_index().search(query, k=k, sections=sections, synonyms=synonyms)
