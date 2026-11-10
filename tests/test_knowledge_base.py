from app.services import knowledge_base as kb
from app.services.responder import NO_INFO, generate_response


def test_kb_loaded_on_startup():
    assert {"jadwal", "aturan", "spesifikasi"} <= kb.KB.keys()
    assert kb.get("spesifikasi", "pc", "ram") == "8 GB"
    assert kb.get("tidak", "ada", default="-") == "-"


def test_missing_kb_file_is_handled(tmp_path):
    try:
        assert kb.load_knowledge_base(tmp_path / "tidak-ada.json") is False
        assert kb.KB == {}
        assert generate_response("jadwal", "jam buka") == NO_INFO
    finally:
        assert kb.load_knowledge_base() is True  # pulihkan untuk test lain


def test_invalid_json_is_handled(tmp_path):
    bad = tmp_path / "rusak.json"
    bad.write_text("{ ini bukan json", encoding="utf-8")
    try:
        assert kb.load_knowledge_base(bad) is False
    finally:
        kb.load_knowledge_base()
