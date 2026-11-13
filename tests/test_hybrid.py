"""
Test retrieval hybrid BM25 + embedding, memakai embedder PALSU (tanpa model 1,2 GB).

Embedder palsu: setiap teks passage mendapat vektor one-hot sendiri, dan test menentukan
chunk mana yang "dipilih Gemma" untuk sebuah pertanyaan beserta kemiripannya (kosinus).
"""
import math

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.rag import fallback
from app.rag.chunks import build_chunks
from app.rag.embedding import EmbeddingStore, passage_text
from app.services import knowledge_base as kb
from app.services.answer import answer

DIM = 512


class FakeEmbedder:
    def __init__(self):
        self.slots: dict[str, int] = {}
        self.queries: dict[str, list[tuple[str, float]]] = {}   # pertanyaan -> [(chunk id, bobot)]
        self.passage_calls = 0
        self._text_of = {c.id: passage_text(c) for c in build_chunks(kb.KB)}

    def _slot(self, text: str) -> int:
        return self.slots.setdefault(text, len(self.slots) + 1)   # slot 0 = "di luar data"

    def embed_passages(self, texts):
        self.passage_calls += len(texts)
        out = np.zeros((len(texts), DIM), dtype=np.float32)
        for row, text in enumerate(texts):
            out[row, self._slot(text)] = 1.0
        return out

    def embed_query(self, text):
        vec = np.zeros(DIM, dtype=np.float32)
        for chunk_id, weight in self.queries.get(text, []):
            vec[self._slot(self._text_of[chunk_id])] = weight
        rest = 1.0 - float(np.sum(vec ** 2))
        vec[0] = math.sqrt(max(rest, 0.0))                      # sisa ke arah "di luar data"
        return vec


@pytest.fixture
def fake():
    return FakeEmbedder()


@pytest.fixture
def hybrid(fake, monkeypatch, tmp_path):
    """Aktifkan mode hybrid dengan embedder palsu"""
    store = EmbeddingStore(lambda: fake, tmp_path / "emb.npz")
    store.build_now()
    monkeypatch.setattr(fallback, "embedding_store", store)
    monkeypatch.setattr(settings, "retrieval_embedding_enabled", True)
    return fake


QUESTION = "boleh ngemil di dalam ruangan praktikum?"   # BM25 teratas: peraturan larangan


# --- keputusan hybrid ------------------------------------------------------------------------

def test_both_agree_and_similar_answers(hybrid):
    hybrid.queries[QUESTION] = [("peraturan:larangan-umum-etika", 0.8)]
    result = fallback.retrieve(QUESTION)
    assert (result.method, result.mode) == ("hybrid", "answer")
    assert result.references == ["peraturan:larangan-umum-etika"]
    assert result.confidence == pytest.approx(0.8)


def test_disagreement_becomes_suggestion(hybrid):
    hybrid.queries[QUESTION] = [("pakaian:wanita", 0.8)]          # Gemma memilih chunk lain
    result = fallback.retrieve(QUESTION)
    assert (result.method, result.mode) == ("hybrid", "suggest")
    assert {"peraturan:larangan-umum-etika", "pakaian:wanita"} <= set(result.references)


def test_agreement_but_not_clearly_ahead_becomes_suggestion(hybrid):
    # dua chunk sama mirip -> selisih 0 < RETRIEVAL_SIM_GAP
    hybrid.queries[QUESTION] = [("peraturan:larangan-umum-etika", 0.6), ("sanksi", 0.6)]
    assert fallback.retrieve(QUESTION).mode == "suggest"


def test_agreement_but_low_similarity_does_not_answer(hybrid):
    hybrid.queries[QUESTION] = [("peraturan:larangan-umum-etika", 0.3)]
    assert fallback.retrieve(QUESTION).mode != "answer"


def test_gemma_finds_what_bm25_cannot(hybrid):
    # kata yang tidak ada di kamus sinonim maupun data -> BM25 tidak menemukan apa pun
    question = "pengen bikin film pendek"
    hybrid.queries[question] = [("lab:multimedia", 0.7)]
    result = fallback.retrieve(question)
    assert (result.method, result.mode) == ("hybrid", "suggest")
    assert result.references[0] == "lab:multimedia"


def test_off_topic_falls_back(hybrid):
    hybrid.queries["siapa presiden indonesia"] = [("kontak", 0.3)]
    assert fallback.retrieve("siapa presiden indonesia").mode == "none"
    assert answer("siapa presiden indonesia").source == "fallback"


def test_router_uses_hybrid_answer(hybrid):
    hybrid.queries[QUESTION] = [("peraturan:larangan-umum-etika", 0.8)]
    a = answer(QUESTION)
    assert a.source == "retrieval" and a.references == ["peraturan:larangan-umum-etika"]


# --- pengelolaan indeks & cache --------------------------------------------------------------

def test_reload_with_same_data_embeds_nothing(fake, tmp_path):
    store = EmbeddingStore(lambda: fake, tmp_path / "emb.npz")
    store.build_now()
    first = fake.passage_calls
    assert first == len(build_chunks(kb.KB))
    kb.load_knowledge_base()                       # seperti sync: VERSION naik, isi sama
    assert store.index() is None                   # indeks lama tidak dipakai untuk versi baru
    store.build_now()
    assert fake.passage_calls == first             # semua dari cache
    assert store.index() is not None


def test_changed_chunk_is_reembedded_only(fake, tmp_path, monkeypatch):
    store = EmbeddingStore(lambda: fake, tmp_path / "emb.npz")
    store.build_now()
    before = fake.passage_calls
    kontak = [dict(k) for k in kb.KB["kontak"]]
    kontak[0]["nilai"] = "alamat-baru@example.test"
    monkeypatch.setitem(kb.KB, "kontak", kontak)
    monkeypatch.setattr(kb, "VERSION", kb.VERSION + 1)
    store.build_now()
    assert fake.passage_calls == before + 1       # hanya chunk kontak


def test_disk_cache_survives_restart(fake, tmp_path):
    EmbeddingStore(lambda: fake, tmp_path / "emb.npz").build_now()
    calls = fake.passage_calls
    restarted = EmbeddingStore(lambda: fake, tmp_path / "emb.npz")
    restarted.build_now()
    assert fake.passage_calls == calls            # tidak ada embedding ulang
    assert restarted.status()["cached_embeddings"] == len(build_chunks(kb.KB))


def test_model_failure_falls_back_to_bm25(monkeypatch, tmp_path):
    def broken():
        raise MemoryError("RAM tidak cukup")
    store = EmbeddingStore(broken, tmp_path / "emb.npz")
    store.build_now()
    assert store.state == "failed" and "MemoryError" in store.error
    assert store.index() is None
    monkeypatch.setattr(fallback, "embedding_store", store)
    monkeypatch.setattr(settings, "retrieval_embedding_enabled", True)
    result = fallback.retrieve(QUESTION)
    assert (result.method, result.mode) == ("bm25", "answer")


def test_not_ready_yet_uses_bm25(monkeypatch, tmp_path, fake):
    store = EmbeddingStore(lambda: fake, tmp_path / "emb.npz")   # belum dibangun
    monkeypatch.setattr(store, "start", lambda: None)            # jangan bangun di latar belakang
    monkeypatch.setattr(fallback, "embedding_store", store)
    monkeypatch.setattr(settings, "retrieval_embedding_enabled", True)
    assert fallback.retrieve(QUESTION).method == "bm25"


def test_corrupt_disk_cache_is_rebuilt(fake, tmp_path):
    (tmp_path / "emb.npz").write_bytes(b"bukan npz")
    store = EmbeddingStore(lambda: fake, tmp_path / "emb.npz")
    store.build_now()
    assert store.state == "ready"


# --- /api/health -----------------------------------------------------------------------------

def test_health_reports_retrieval_method(monkeypatch, fake, tmp_path):
    # Aplikasi dinyalakan SAAT mode hybrid mati (conftest), agar lifespan tidak memuat model
    # asli 1,2 GB; baru setelah itu mode hybrid diaktifkan dengan embedder palsu.
    with TestClient(app) as client:
        assert client.get("/api/health").json()["retrieval"]["method"] == "bm25"
        store = EmbeddingStore(lambda: fake, tmp_path / "emb.npz")
        store.build_now()
        monkeypatch.setattr("app.api.routes.health.embedding_store", store)
        monkeypatch.setattr(settings, "retrieval_embedding_enabled", True)
        retrieval = client.get("/api/health").json()["retrieval"]
        assert retrieval["method"] == "hybrid" and retrieval["embedding"]["state"] == "ready"


def test_app_startup_does_not_load_model_in_tests():
    # pengaman: test tidak boleh pernah memicu unduhan model sungguhan
    from app.rag.embedding import embedding_store
    with TestClient(app):
        pass
    assert embedding_store.state == "idle"
