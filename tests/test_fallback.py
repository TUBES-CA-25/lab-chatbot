"""
Test Fase 1 hybrid tanpa LLM: router rule-based -> retrieval (jawab / saran / fallback).
Data fixture memakai nama samaran.
"""
import pytest

from app.core.config import settings
from app.rag import bm25, fallback
from app.rag.chunks import build_chunks
from app.rag.fallback import ANSWER_PREFIX, SUGGEST_TEXT, chunk_query, retrieve
from app.services import answer as answer_module
from app.services import knowledge_base as kb
from app.services.answer import answer
from app.services.matcher import match_category
from app.services.responder import generate_response, is_answered


# --- pemetaan chunk -> pertanyaan rule-based ---------------------------------------------

@pytest.mark.parametrize("chunk", build_chunks(kb.KB), ids=lambda c: c.id)
def test_every_chunk_maps_to_answerable_rule_question(chunk):
    # Jaminan utama: jawaban retrieval dan klik tombol saran selalu dijawab rule-based
    category, query = chunk_query(chunk)
    assert match_category(query) == category
    assert is_answered(category, generate_response(category, query))


def test_chunk_query_examples():
    chunks = {c.id: c for c in build_chunks(kb.KB)}
    assert chunk_query(chunks["jadwal:senin:multimedia"]) == ("jadwal", "jadwal hari Senin lab Multimedia")
    assert chunk_query(chunks["lab:riset-1"]) == ("laboratorium", "lab Research Room 1")
    assert chunk_query(chunks["pakaian:wanita"]) == ("aturan", "aturan pakaian wanita")
    assert chunk_query(chunks["asisten:1"]) == ("asisten", "Asisten Budi Santoso")


# --- keyakinan BM25 ------------------------------------------------------------------------

def test_confidence_is_between_0_and_1_and_penalizes_unknown_words():
    index = bm25.get_index()
    q_in, q_out = "toleransi keterlambatan praktikum", "resep kue toleransi"
    c_in = index.confidence(q_in, index.search(q_in, k=1)[0].score)
    c_out = index.confidence(q_out, index.search(q_out, k=1)[0].score)
    assert 0 < c_out < c_in <= 1


def test_common_words_are_not_informative():
    index = bm25.get_index()
    top = index.search("lab", k=1)[0]
    assert index.best_matched_idf("lab", top.chunk.id) < fallback.MIN_INFORMATIVE_IDF


# --- router --------------------------------------------------------------------------------

def test_recognized_question_stays_rule_based():
    a = answer("jadwal hari senin")
    assert a.source == "rule" and a.category == "jadwal" and a.answered
    assert a.references == [] and a.suggestions == []


@pytest.mark.parametrize("question, ref", [
    ("boleh ngemil di dalam ruangan praktikum?", "peraturan:larangan-umum-etika"),
    ("praktikum berlangsung berapa lama?", "peraturan:durasi-toleransi-waktu"),
    ("minimal pertemuan supaya bisa ikut uas", "peraturan:kehadiran-akademik"),
])
def test_unrecognized_question_answered_from_retrieval(question, ref):
    assert match_category(question) is None          # dulu: "Maaf, saya tidak paham"
    a = answer(question)
    assert a.source == "retrieval" and a.answered and a.category == "aturan"
    assert a.references == [ref]
    assert a.response.startswith(ANSWER_PREFIX)


def test_ambiguous_question_gets_suggestions():
    a = answer("lab yang bisa buat ngoding")
    assert a.source == "suggest" and not a.answered and a.category is None
    assert 1 <= len(a.suggestions) <= settings.retrieval_max_suggestions
    assert a.response.startswith(SUGGEST_TEXT)
    for s in a.suggestions:
        assert f"• {s.label}" in a.response               # tampilan lama tetap bisa membaca saran
        assert answer(s.message).source == "rule"        # klik saran -> dijawab rule-based
    assert len({s.message for s in a.suggestions}) == len(a.suggestions)


@pytest.mark.parametrize("question", [
    "siapa presiden indonesia",
    "cara masak nasi goreng",
    "lab",                       # kata umum saja -> jangan menebak
    "bukan itu maksud saya",     # "bukan" ada di data pakaian, tetapi stopword
    "asdfgh",
])
def test_off_topic_falls_back(question):
    a = answer(question)
    assert a.source == "fallback" and not a.answered
    assert a.response.startswith("Maaf, saya tidak paham")


def test_disabled_retrieval_behaves_like_before(monkeypatch):
    monkeypatch.setattr(settings, "retrieval_fallback_enabled", False)
    a = answer("boleh ngemil di dalam ruangan praktikum?")
    assert a.source == "fallback" and a.response.startswith("Maaf, saya tidak paham")


def test_retrieval_error_does_not_break_chat(monkeypatch):
    def boom(_):
        raise RuntimeError("indeks rusak")
    monkeypatch.setattr(answer_module, "retrieve", boom)
    assert answer("boleh ngemil di dalam ruangan praktikum?").source == "fallback"


def test_strict_thresholds_turn_answer_into_suggestion(monkeypatch):
    monkeypatch.setattr(settings, "retrieval_answer_min", 1.01)   # tidak pernah cukup yakin
    result = retrieve("boleh ngemil di dalam ruangan praktikum?")
    assert result.mode == "suggest"
    assert result.suggestions[0].message == "Peraturan: Larangan Umum & Etika"
