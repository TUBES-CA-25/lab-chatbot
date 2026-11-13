"""
Retriever embedding (google/embeddinggemma-300m via fastembed/ONNX, CPU) untuk mode hybrid.

Rancangan agar aman di server bersama:
- Model dimuat di THREAD LATAR BELAKANG. Selama belum siap (atau gagal dimuat, atau fastembed
  tidak terpasang), retrieval memakai BM25 saja; chat tidak pernah menunggu model.
- Embedding chunk di-cache per ISI teks (hash), di memori dan di disk. Sync tiap jam hanya
  meng-embed chunk yang berubah, bukan seluruh ~100 chunk (~40-60 detik CPU).
- Setiap knowledge base dimuat ulang (kb.VERSION berubah), indeks dibangun ulang di latar
  belakang dari cache.

Status bisa dilihat di /api/health -> retrieval.
"""
import hashlib
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Protocol

import numpy as np

from app.core.logger import logger
from app.rag.chunks import Chunk, build_chunks


class Embedder(Protocol):
    def embed_passages(self, texts: list[str]) -> np.ndarray: ...
    def embed_query(self, text: str) -> np.ndarray: ...


class FastEmbedder:
    """Pembungkus fastembed. Import di dalam agar aplikasi tetap jalan tanpa fastembed."""

    def __init__(self, model_name: str, cache_dir: Path):
        from fastembed import TextEmbedding

        cache_dir.mkdir(parents=True, exist_ok=True)
        self._model = TextEmbedding(model_name=model_name, cache_dir=str(cache_dir))

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        return np.array(list(self._model.passage_embed(texts)), dtype=np.float32)

    def embed_query(self, text: str) -> np.ndarray:
        return np.array(list(self._model.query_embed([text]))[0], dtype=np.float32)


def passage_text(chunk: Chunk) -> str:
    return f"{chunk.title}. {chunk.text}"


def _key(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def _normalize(m: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(m, axis=-1, keepdims=True)
    return m / np.where(norms == 0, 1, norms)


@dataclass(frozen=True)
class EmbeddingHit:
    chunk: Chunk
    similarity: float   # kosinus, -1..1 (relevan biasanya > 0,4)


@dataclass(frozen=True)
class EmbeddingIndex:
    """Snapshot indeks untuk satu versi knowledge base"""
    version: int
    chunks: tuple[Chunk, ...]
    matrix: np.ndarray   # (jumlah chunk, dimensi), sudah dinormalisasi

    def search(self, query_vec: np.ndarray, k: int) -> list[EmbeddingHit]:
        sims = self.matrix @ _normalize(query_vec)
        order = np.argsort(-sims)[:k]
        return [EmbeddingHit(self.chunks[i], float(sims[i])) for i in order]


class EmbeddingStore:
    """Mengelola model, cache embedding, dan pembangunan indeks di latar belakang"""

    def __init__(self, embedder_factory: Callable[[], Embedder], cache_file: Path | None = None):
        self._factory = embedder_factory
        self._cache_file = cache_file
        self._embedder: Embedder | None = None
        self._cache: dict[str, np.ndarray] = {}
        self._index: EmbeddingIndex | None = None
        self._lock = threading.Lock()          # akses model & cache
        self._worker: threading.Thread | None = None
        self.state = "idle"                    # idle | loading | ready | failed
        self.error: str | None = None

    # --- status -----------------------------------------------------------------------------

    def status(self) -> dict:
        idx = self._index
        return {"state": self.state, "chunks": len(idx.chunks) if idx else 0,
                "cached_embeddings": len(self._cache), "error": self.error}

    # --- pembangunan indeks ---------------------------------------------------------------------

    def start(self) -> None:
        """Muat model + bangun indeks di latar belakang (tidak memblokir)"""
        if self.state == "failed":
            return
        if self._worker and self._worker.is_alive():
            return
        self._worker = threading.Thread(target=self._build, name="embedding-index", daemon=True)
        self._worker.start()

    def build_now(self) -> None:
        """Versi sinkron dari start(), untuk test dan skrip"""
        self._build()

    def _build(self) -> None:
        from app.services import knowledge_base as kb

        try:
            if self._embedder is None:
                self.state = "loading"
                self._load_cache()
                self._embedder = self._factory()
                logger.info("Model embedding dimuat")
            version = kb.VERSION
            chunks = build_chunks(kb.KB)
            texts = [passage_text(c) for c in chunks]
            with self._lock:
                missing = [t for t in texts if _key(t) not in self._cache]
                if missing:
                    vectors = _normalize(self._embedder.embed_passages(missing))
                    for text, vec in zip(missing, vectors):
                        self._cache[_key(text)] = vec
                    self._save_cache({_key(t) for t in texts})
                matrix = np.stack([self._cache[_key(t)] for t in texts]) if texts else np.zeros((0, 1))
            self._index = EmbeddingIndex(version, tuple(chunks), matrix)
            self.state = "ready"
            logger.info(f"Indeks embedding siap: {len(chunks)} chunk, {len(missing)} di-embed ulang")
        except Exception as e:  # model gagal diunduh/dimuat, memori kurang, dst.
            self.state = "failed"
            self.error = f"{type(e).__name__}: {e}"
            logger.error(f"Embedding tidak tersedia, retrieval memakai BM25 saja: {self.error}")

    def index(self) -> EmbeddingIndex | None:
        """
        Indeks untuk knowledge base saat ini, atau None (pakai BM25 saja).
        Jika knowledge base sudah berubah, pembangunan ulang dipicu di latar belakang.
        """
        from app.services import knowledge_base as kb

        idx = self._index
        if idx is not None and idx.version == kb.VERSION:
            return idx
        if self.state in ("ready", "idle"):
            self.start()
        return None

    def embed_query(self, text: str) -> np.ndarray:
        with self._lock:
            return self._embedder.embed_query(text)

    # --- cache di disk --------------------------------------------------------------------------

    def _load_cache(self) -> None:
        if not self._cache_file or not self._cache_file.is_file():
            return
        try:
            data = np.load(self._cache_file)
            self._cache = {k: v for k, v in zip(data["keys"].tolist(), data["vectors"])}
            logger.info(f"Cache embedding dimuat: {len(self._cache)} vektor")
        except Exception as e:
            logger.warning(f"Cache embedding rusak, dibuat ulang: {e}")
            self._cache = {}

    def _save_cache(self, keep: set[str]) -> None:
        # simpan hanya vektor chunk yang masih dipakai, agar cache tidak membengkak
        self._cache = {k: v for k, v in self._cache.items() if k in keep}
        if not self._cache_file:
            return
        try:
            self._cache_file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._cache_file.with_suffix(".tmp.npz")
            keys = list(self._cache)
            np.savez(tmp, keys=np.array(keys), vectors=np.stack([self._cache[k] for k in keys]))
            tmp.replace(self._cache_file)
        except Exception as e:
            logger.warning(f"Gagal menyimpan cache embedding: {e}")


def _default_store() -> EmbeddingStore:
    from app.core.config import settings

    slug = settings.embedding_model.replace("/", "--")
    cache_dir = settings.embedding_cache_path
    return EmbeddingStore(lambda: FastEmbedder(settings.embedding_model, cache_dir),
                          cache_dir / f"embeddings-{slug}.npz")


embedding_store = _default_store()
