from fastapi.testclient import TestClient

from app.main import app


def test_health_answers_get_and_head():
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}
        assert client.head("/health").status_code == 200
        assert client.get("/").json()["status"] == "ok"


def test_body_must_be_a_json_object():
    with TestClient(app) as client:
        r = client.post("/decide", json=[1, 2, 3])
        assert (r.status_code, r.json()) == (400, {"error": "MALFORMED_JSON"})


def test_unexpected_error_returns_json(monkeypatch):
    import app.main as main

    async def boom(e):
        raise RuntimeError("bug")

    monkeypatch.setattr(main.engine, "decide", boom)
    with TestClient(app) as client:
        r = client.post("/decide", json={"session_id": "S"})
        assert (r.status_code, r.json()) == (500, {"error": "INTERNAL_ERROR"})
