"""Test retriever BM25 & chunking (data fixture, nama samaran)."""
import pytest

from app.rag import bm25
from app.rag.bm25 import BM25Index
from app.rag.chunks import Chunk, build_chunks
from app.rag.text import analyze, stem
from app.services import knowledge_base as kb


# --- normalisasi teks ----------------------------------------------------------------------

@pytest.mark.parametrize("word, expected", [
    ("keterlambatan", "lambat"),
    ("terlambat", "lambat"),
    ("kehadiran", "hadir"),
    ("makanan", "makan"),
    ("dibuka", "buka"),
    ("sanksinya", "sanksi"),
    ("senin", "senin"),      # terlalu pendek untuk dipotong
    ("lab", "lab"),
])
def test_stem(word, expected):
    assert stem(word) == expected


def test_analyze_drops_stopwords_and_splits_codes():
    terms = analyze("Apa jadwal kelas TI_SO-2 (A2) yang ada?")
    assert "apa" not in terms and "yang" not in terms
    assert {"ti_so-2", "so", "a2", "jadwal"} <= set(terms)


def test_analyze_ignores_urls_emails_and_single_letters():
    terms = analyze("Modul https://drive.google.com/file/d/1aO9 hubungi a@b.com kelas A B2 room 2")
    assert {"modul", "b2", "2"} <= set(terms)              # angka tunggal tetap (nomor ruang)
    assert not {"drive", "google", "com", "a", "b"} & set(terms)


# --- chunking ------------------------------------------------------------------------------

@pytest.fixture
def chunks():
    return {c.id: c for c in build_chunks(kb.KB)}


def test_chunk_ids(chunks):
    expected = {
        "jadwal:senin:data-science", "jadwal:senin:multimedia", "jadwal:sabtu:multimedia",
        "lab:iot", "lab:riset-1", "asisten:1", "asisten:4",
        "peraturan:kehadiran-akademik", "peraturan:durasi-toleransi-waktu", "peraturan:larangan-umum-etika",
        "sanksi", "pakaian:pria", "pakaian:wanita", "kontak", "pimpinan", "dokumen:modul", "dokumen:sop",
    }
    assert expected <= chunks.keys()
    assert len(chunks) == len(build_chunks(kb.KB))  # id unik


def test_jadwal_chunk_groups_day_and_lab(chunks):
    c = chunks["jadwal:senin:data-science"]
    assert c.title == "Jadwal praktikum hari Senin di lab Data Science"
    assert "Pengenalan Pemrograman" in c.text and "Sistem Operasi" in c.text
    assert "Jaringan Komputer" not in c.text          # itu di lab Multimedia


def test_names_are_prettified_in_chunks(chunks):
    text = chunks["jadwal:senin:multimedia"].text
    assert "Budi Hartono (Asisten Pendukung)" in text and "BUDI" not in text


def test_asisten_chunk_has_profile_and_duties(chunks):
    c = chunks["asisten:1"]
    assert "Budi Santoso" in c.text and "Python" in c.text and "Koordinator lab: IoT" in c.text
    assert c.text.count("sebagai") == 3                # tiga sesi tugas


def test_riset_room_chunk(chunks):
    c = chunks["lab:riset-1"]
    assert c.title == "Ruang riset Research Room 1" and "penelitian" in c.text


def test_empty_kb_gives_no_chunks():
    assert build_chunks({}) == []


# --- BM25 ------------------------------------------------------------------------------------

@pytest.mark.parametrize("query, top_id", [
    ("jadwal hari senin lab multimedia", "jadwal:senin:multimedia"),
    ("berapa menit toleransi keterlambatan", "peraturan:durasi-toleransi-waktu"),
    ("boleh bawa makanan ke lab?", "peraturan:larangan-umum-etika"),
    ("minimal kehadiran supaya ikut UAS", "peraturan:kehadiran-akademik"),
    ("asisten yang keahlian python", "asisten:1"),
    ("software lab iot", "lab:iot"),
    ("modul jaringan komputer", "dokumen:modul"),
    ("email lab", "kontak"),
])
def test_bm25_top_hit(query, top_id):
    hits = bm25.search(query, k=3)
    assert hits and hits[0].chunk.id == top_id, [(h.chunk.id, round(h.score, 2)) for h in hits]


def test_bm25_class_code_finds_schedule():
    # Profil asisten juga memuat kode kelas di daftar tugasnya, jadi boleh bersaing;
    # yang penting chunk jadwalnya ikut terambil.
    ids = [h.chunk.id for h in bm25.search("kelas TI_SO-2", k=3)]
    assert "jadwal:sabtu:multimedia" in ids


def test_bm25_section_filter():
    hits = bm25.search("jaringan komputer", k=10, sections={"dokumen"})
    assert hits and all(h.chunk.section == "dokumen" for h in hits)


def test_bm25_no_terms_or_no_match():
    assert bm25.search("apa yang ada?") == []        # hanya stopword
    assert bm25.search("xyzzy qwerty") == []


def test_bm25_rare_term_beats_common_term():
    docs = [Chunk("a", "x", "", "praktikum praktikum microcontroller"),
            Chunk("b", "x", "", "praktikum jadwal"),
            Chunk("c", "x", "", "praktikum lab")]
    index = BM25Index(docs)
    assert index.search("microcontroller")[0].chunk.id == "a"
    # "praktikum" ada di semua dokumen -> IDF rendah, tidak mendominasi
    assert index.search("praktikum microcontroller")[0].chunk.id == "a"


def test_index_rebuilt_after_kb_reload():
    first = bm25.get_index()
    assert bm25.get_index() is first                  # dipakai ulang selama KB sama
    kb.load_knowledge_base()
    assert bm25.get_index() is not first              # dibangun ulang setelah reload


# --- kamus sinonim (query expansion) -------------------------------------------------------

from app.rag.synonyms import EXPANSION_WEIGHT, SYNONYMS, expand  # noqa: E402


def test_expand_keeps_user_terms_at_full_weight():
    w = expand("telat masuk praktikum")
    assert w["telat"] == 1.0 and w["praktikum"] == 1.0
    assert w[stem("toleransi")] == EXPANSION_WEIGHT  # dari kamus, bobot lebih kecil


def test_expand_does_not_override_user_term():
    # "jilbab" diketik user -> tetap 1.0 walau juga hasil perluasan "hijab"
    assert expand("hijab atau jilbab")["jilbab"] == 1.0


def test_expand_matches_phrases_and_suffixes_but_not_inside_words():
    assert stem("premiere") in expand("lab buat edit video")
    assert "handphone" in expand("hpnya boleh dibawa?")
    assert "handphone" not in expand("php dan mysql")          # "hp" di dalam kata lain
    assert "kontak" not in expand("wanita")                     # "wa" di dalam kata lain


def test_synonym_targets_produce_terms():
    for key, target in SYNONYMS.items():
        assert analyze(target), f"sinonim '{key}' tidak menghasilkan kata apa pun"


@pytest.mark.parametrize("query, top_id", [
    ("siapa yang bisa saya hubungi?", "kontak"),
    ("di mana alamat lab?", "kontak"),
    ("kalau telat masuk gimana?", "peraturan:durasi-toleransi-waktu"),
    ("aturan baju cewek", "pakaian:wanita"),
    ("boleh bawa hp?", "peraturan:larangan-umum-etika"),
])
def test_bm25_synonyms_find_chunk(query, top_id):
    assert bm25.search(query, k=1)[0].chunk.id == top_id


def test_bm25_synonyms_can_be_disabled():
    assert bm25.search("siapa yang bisa saya hubungi?", synonyms=False) == [] or \
        bm25.search("siapa yang bisa saya hubungi?", k=1, synonyms=False)[0].chunk.id != "kontak"


def test_custom_analyzer_is_used_for_documents_query_and_synonyms():
    # stemmer bisa ditukar (eksperimen Sastrawi, docs/pengujian/08) tanpa mengubah default
    upper = lambda w: w.upper()
    index = BM25Index(build_chunks(kb.KB), analyzer=lambda t: analyze(t, stemmer=upper))
    assert "TOLERANSI" in index.query_terms("toleransi")
    assert "TERLAMBAT" in index.query_terms("telat")            # target sinonim ikut analyzer kustom
    assert index.search("toleransi keterlambatan", k=1)[0].chunk.id == "peraturan:durasi-toleransi-waktu"
    assert stem("toleransi") in bm25.get_index().query_terms("toleransi")   # default tidak berubah
