from datetime import datetime

import pytest

import app as app_module


@pytest.fixture
def client():
    app_module.app.config["TESTING"] = True
    app_module.conversation_history.clear()
    app_module.request_log.clear()
    with app_module.app.test_client() as c:
        yield c


def test_index(client):
    assert client.get("/").status_code == 200


def test_chat_success_and_history(client):
    res = client.post("/chat", json={"message": "jam berapa lab buka?"})
    assert res.status_code == 200
    data = res.get_json()
    assert data["category"] == "jadwal"
    assert "07:00" in data["response"]

    history = client.get("/history").get_json()["history"]
    assert len(history) == 1 and history[0]["user"] == "jam berapa lab buka?"

    assert client.post("/clear").status_code == 200
    assert client.get("/history").get_json()["history"] == []


@pytest.mark.parametrize("payload", [
    {"message": ""},
    {"message": "   "},
    {"message": 123},
    {"message": "a" * 501},
    {},
])
def test_chat_invalid_message(client, payload):
    res = client.post("/chat", json=payload)
    assert res.status_code == 400
    assert "error" in res.get_json()


def test_chat_invalid_json(client):
    res = client.post("/chat", data="bukan json", content_type="application/json")
    assert res.status_code == 400
    assert "error" in res.get_json()


def test_chat_not_json(client):
    res = client.post("/chat", data={"message": "halo"})
    assert res.status_code == 400


def test_rate_limit(client):
    app_module.request_log["127.0.0.1"] = [datetime.now()] * app_module.MAX_REQUESTS_PER_MINUTE
    res = client.post("/chat", json={"message": "halo"})
    assert res.status_code == 429
    assert "error" in res.get_json()


def test_404_and_405_keep_their_status(client):
    assert client.get("/tidak-ada").status_code == 404
    assert client.get("/chat").status_code == 405


def test_health(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.get_json()["status"] == "healthy"
