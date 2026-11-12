from collections import deque
from time import monotonic

import pytest
from fastapi.testclient import TestClient

from app.api.deps import rate_limiter
from app.main import app
from app.storage.conversation import conversation_store


@pytest.fixture
def client():
    conversation_store.reset()
    rate_limiter.reset()
    with TestClient(app) as c:
        yield c


def test_index_serves_frontend(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "ICLABS" in res.text
    assert client.get("/static/script.js").status_code == 200


def test_view_uses_relative_paths(client):
    # Wajib relatif agar tetap jalan di sub-path https://iclabs.fikom.umi.ac.id/chatbot/
    html = client.get("/").text
    assert 'href="static/style.css"' in html and 'src="static/script.js"' in html
    assert 'const API_BASE = "api";' in client.get("/static/script.js").text


def test_works_behind_proxy_sub_path():
    """
    Produksi: Apache meneruskan /chatbot/... ke uvicorn (prefix dibuang) dan uvicorn
    dijalankan dengan --root-path /chatbot. Endpoint tetap jalan dan /docs memakai prefix.
    """
    rate_limiter.reset()
    with TestClient(app, root_path="/chatbot") as c:
        assert c.get("/api/health").status_code == 200
        assert c.post("/api/chat", json={"message": "halo"}).json()["category"] == "greeting"
        assert "/chatbot/openapi.json" in c.get("/docs").text


def test_chat_creates_session_and_history(client):
    res = client.post("/api/chat", json={"message": "jam berapa lab buka?"})
    assert res.status_code == 200
    data = res.json()
    assert data["category"] == "jadwal"
    assert "07:00" in data["response"]
    session_id = data["session_id"]

    headers = {"X-Session-ID": session_id}
    # pesan kedua di sesi yang sama -> session_id tetap
    res2 = client.post("/api/chat", json={"message": "halo"}, headers=headers)
    assert res2.json()["session_id"] == session_id

    history = client.get("/api/history", headers=headers).json()["history"]
    assert [h["user"] for h in history] == ["jam berapa lab buka?", "halo"]

    assert client.delete("/api/history", headers=headers).status_code == 200
    assert client.get("/api/history", headers=headers).json()["history"] == []


def test_sessions_are_isolated(client):
    a = client.post("/api/chat", json={"message": "halo"}).json()["session_id"]
    b = client.post("/api/chat", json={"message": "aturan lab"}).json()["session_id"]
    assert a != b
    hist_a = client.get("/api/history", headers={"X-Session-ID": a}).json()["history"]
    assert len(hist_a) == 1 and hist_a[0]["user"] == "halo"


def test_history_without_or_invalid_session(client):
    assert client.get("/api/history").json() == {"history": []}
    assert client.get("/api/history", headers={"X-Session-ID": "bukan-uuid"}).json() == {"history": []}


@pytest.mark.parametrize("payload, expected_error", [
    ({"message": ""}, "kosong"),
    ({"message": "   "}, "kosong"),
    ({"message": 123}, "teks"),
    ({"message": "a" * 501}, "terlalu panjang"),
    ({}, "wajib"),
])
def test_chat_invalid_message(client, payload, expected_error):
    res = client.post("/api/chat", json=payload)
    assert res.status_code == 422
    assert expected_error in res.json()["error"]


def test_chat_invalid_json(client):
    res = client.post("/api/chat", content="bukan json", headers={"Content-Type": "application/json"})
    assert res.status_code == 422
    assert "JSON" in res.json()["error"]


def test_rate_limit(client):
    # anggap IP test client sudah memakai seluruh jatah request menit ini
    rate_limiter._hits["testclient"] = deque([monotonic()] * rate_limiter.max_requests)
    res = client.post("/api/chat", json={"message": "halo"})
    assert res.status_code == 429
    assert "error" in res.json()


def test_404_and_405(client):
    res = client.get("/api/tidak-ada")
    assert res.status_code == 404 and res.json() == {"error": "Endpoint tidak ditemukan"}
    assert client.get("/api/chat").status_code == 405


def test_health(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "healthy"
    assert body["knowledge_base"]["synced_at"] == "2026-11-10T08:00:00+08:00"
    assert body["knowledge_base"]["sections"]["laboratorium"] == 5


def test_openapi_docs_available(client):
    assert client.get("/docs").status_code == 200
    assert "/api/chat" in client.get("/openapi.json").json()["paths"]


def test_chat_response_has_source_fields(client):
    rule = client.post("/api/chat", json={"message": "jadwal hari senin"}).json()
    assert rule["source"] == "rule" and rule["references"] == [] and rule["suggestions"] == []

    found = client.post("/api/chat", json={"message": "boleh ngemil di dalam ruangan praktikum?"}).json()
    assert found["source"] == "retrieval" and found["category"] == "aturan"
    assert found["references"] == ["peraturan:larangan-umum-etika"]


def test_suggestion_click_is_answered(client):
    data = client.post("/api/chat", json={"message": "lab yang bisa buat ngoding"}).json()
    assert data["source"] == "suggest" and data["suggestions"]
    first = data["suggestions"][0]
    assert set(first) == {"label", "message"}
    clicked = client.post("/api/chat", json={"message": first["message"]}).json()
    assert clicked["source"] == "rule" and not clicked["response"].startswith("Maaf")
