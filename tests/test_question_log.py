import json
import logging
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.api.deps import rate_limiter
from app.main import app
from app.storage import question_log as ql_module
from app.storage.question_log import WITA, QuestionLog


def read_lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_record_writes_redacted_jsonl(tmp_path):
    log = QuestionLog(tmp_path, retention_days=180)
    now = datetime(2026, 11, 11, 9, 0, tzinfo=WITA)
    log.record(question="NIM 13020220123 boleh telat?", category="aturan", answered=True,
               session_id="sesi-asli-123", now=now)

    rows = read_lines(tmp_path / "2026-11.jsonl")
    assert rows == [{
        "waktu": "2026-11-11T09:00:00+08:00",
        "pertanyaan": "NIM [NIM] boleh telat?",
        "kategori": "aturan",
        "terjawab": True,
        "sumber": "rule",
        "referensi": [],
        "sesi": rows[0]["sesi"],
        "versi_bot": rows[0]["versi_bot"],
    }]
    assert "sesi-asli-123" not in (tmp_path / "2026-11.jsonl").read_text(encoding="utf-8")


def test_one_file_per_month(tmp_path):
    log = QuestionLog(tmp_path, retention_days=180)
    for month in (10, 11):
        log.record(question="halo", category="greeting", answered=True, session_id=None,
                   now=datetime(2026, month, 5, tzinfo=WITA))
    assert sorted(p.name for p in tmp_path.iterdir()) == ["2026-10.jsonl", "2026-11.jsonl"]


def test_disabled_writes_nothing(tmp_path):
    QuestionLog(tmp_path, retention_days=180, enabled=False).record(
        question="halo", category=None, answered=False, session_id=None)
    assert list(tmp_path.iterdir()) == []


def test_purge_expired_files(tmp_path):
    for name in ("2026-03.jsonl", "2026-05.jsonl", "2026-11.jsonl", "catatan.jsonl"):
        (tmp_path / name).write_text("{}\n", encoding="utf-8")
    log = QuestionLog(tmp_path, retention_days=180)

    removed = log.purge_expired(now=datetime(2026, 11, 11, tzinfo=WITA))  # batas: 15 Mei 2026

    assert removed == ["2026-03.jsonl"]   # akhir Mei masih di dalam masa simpan
    assert sorted(p.name for p in tmp_path.iterdir()) == ["2026-05.jsonl", "2026-11.jsonl", "catatan.jsonl"]


def test_write_error_does_not_raise(tmp_path):
    blocker = tmp_path / "bukan-folder"
    blocker.write_text("x", encoding="utf-8")   # path berupa file -> mkdir gagal
    QuestionLog(blocker, retention_days=180).record(
        question="halo", category=None, answered=False, session_id=None)


# --- integrasi dengan /api/chat ---------------------------------------------------------

@pytest.fixture
def logging_client(tmp_path, monkeypatch):
    monkeypatch.setattr(ql_module.question_log, "directory", tmp_path)
    monkeypatch.setattr(ql_module.question_log, "enabled", True)
    rate_limiter.reset()
    with TestClient(app) as c:
        yield c, tmp_path


def test_chat_records_question(logging_client):
    client, folder = logging_client
    client.post("/api/chat", json={"message": "jadwal hari senin"})
    client.post("/api/chat", json={"message": "siapa presiden indonesia? saya a@b.com"})

    rows = [r for f in folder.glob("*.jsonl") for r in read_lines(f)]
    assert [(r["kategori"], r["terjawab"]) for r in rows] == [("jadwal", True), (None, False)]
    assert rows[1]["pertanyaan"] == "siapa presiden indonesia? saya [EMAIL]"
    assert [(r["sumber"], r["referensi"]) for r in rows] == [("rule", []), ("fallback", [])]


def test_chat_records_retrieval_source(logging_client):
    client, folder = logging_client
    client.post("/api/chat", json={"message": "boleh ngemil di dalam ruangan praktikum?"})
    row = [r for f in folder.glob("*.jsonl") for r in read_lines(f)][0]
    assert row["sumber"] == "retrieval" and row["terjawab"] is True
    assert row["referensi"] == ["peraturan:larangan-umum-etika"]


def test_chat_survives_log_failure(logging_client, monkeypatch):
    client, folder = logging_client
    blocker = folder / "file"
    blocker.write_text("x", encoding="utf-8")
    monkeypatch.setattr(ql_module.question_log, "directory", blocker)
    res = client.post("/api/chat", json={"message": "halo"})
    assert res.status_code == 200 and res.json()["category"] == "greeting"


def test_app_log_has_no_raw_question(logging_client, caplog):
    client, _ = logging_client
    app_logger = logging.getLogger("chatbot")   # propagate=False -> pasang handler caplog langsung
    app_logger.addHandler(caplog.handler)
    old_level = app_logger.level
    app_logger.setLevel(logging.DEBUG)          # termasuk level DEBUG
    try:
        session = client.post("/api/chat", json={"message": "NIM 13020220123 jadwal"}).json()["session_id"]
    finally:
        app_logger.removeHandler(caplog.handler)
        app_logger.setLevel(old_level)
    text = caplog.text
    assert "category=jadwal" in text            # log tetap informatif
    assert "13020220123" not in text            # NIM tidak bocor, bahkan di DEBUG
    assert session not in text                  # session id asli tidak dicatat
