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
