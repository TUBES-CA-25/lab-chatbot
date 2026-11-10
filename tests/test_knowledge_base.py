from app.services import knowledge_base as kb
from app.services.responder import NOT_SYNCED, generate_response


def test_kb_loaded_from_fixture_and_manual():
    assert {"jadwal", "laboratorium", "peraturan", "sanksi", "kontak", "dokumen"} <= kb.KB.keys()
    assert kb.get("pakaian", "pria")          # dari data/manual.json
    assert "_keterangan" not in kb.KB         # field komentar di manual.json diabaikan
    assert kb.get("tidak", "ada", default="-") == "-"
    assert kb.section("pakaian") == []        # bukan list -> []


def test_missing_kb_file_is_handled(tmp_path):
    try:
        assert kb.load_knowledge_base(tmp_path / "tidak-ada.json") is False
        assert "jadwal" not in kb.KB
        assert "pakaian" in kb.KB              # data manual tetap ada
        assert generate_response("jadwal", "jadwal senin") == NOT_SYNCED.format(bagian="jadwal")
    finally:
        kb.load_knowledge_base()


def test_invalid_json_is_handled(tmp_path):
    bad = tmp_path / "rusak.json"
    bad.write_text("{ ini bukan json", encoding="utf-8")
    try:
        assert kb.load_knowledge_base(bad) is False
    finally:
        kb.load_knowledge_base()
