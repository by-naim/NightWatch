"""A whole synthetic night through the HTTP API (no organizer data)."""
from fastapi.testclient import TestClient

from app.main import app

SESSION = "S-flow"


def ev(seq, typ, minute, **kw):
    ts = f"2026-12-10T22:{minute:02}:00+06:00"
    return dict(session_id=SESSION, seq=seq, type=typ, ts=ts, received_at=ts, **kw)


CUSTOMER = {"id": "C-9", "segment": "SALARIED", "age_band": "36-45", "account_age_days": 900,
            "last_active_days": 0, "avg_monthly_out": 40000, "home_geo": "Rajshahi"}
RULE = ("If the customer has failed to log in 2 or more times in the 45 minutes before this event, and their SIM "
        "was swapped 60 minutes ago or less, hold it for the analysts as an account takeover, and keep checking "
        "the rest.")
START = ev(1, "SESSION_START", 0, config={
    "night_start": "2026-12-10T22:00:00+06:00", "night_end": "2026-12-11T04:00:00+06:00",
    "hold_capacity_per_hour": 5, "gap_timeout_ms": 200,
    "accounts": [{"account_id": "A-9", "customer_id": "C-9", "balance": 50000}],
    "rules": {"version": "v1", "default": {"decision": "APPROVE", "reason": "NONE"},
              "rules": [{"id": "R-1", "priority": 10, "enabled": True, "text": RULE}]}})


def login(seq, minute, ok):
    return ev(seq, "LOGIN", minute, customer=CUSTOMER, device_id="D-new", geo="Dhaka", success=ok)


def test_takeover_night_end_to_end():
    with TestClient(app) as client:
        post = lambda e: client.post("/decide", json=e)
        assert post(START).json()["decision"] == "ACK"
        assert post(login(2, 5, False)).status_code == 200
        assert post(login(3, 6, False)).status_code == 200
        assert post(ev(4, "SIM_SWAP", 10, customer=CUSTOMER)).json()["decision"] == "ACK"
        transfer = ev(5, "TRANSFER", 20, customer=CUSTOMER, account_id="A-9", amount=20000, rail="NPSB",
                      device_id="D-new", geo="Dhaka",
                      counterparty={"account_id": "X-1", "bank": "Other", "name": "Someone", "first_seen": None})
        body = post(transfer).json()
        assert body["decision"] == "HOLD"
        assert body["reason_codes"] == ["ACCOUNT_TAKEOVER"]
        assert body["matched_rules"] == ["R-1"]
        assert body["facts"] == {"f.failed_logins_45m": 2, "f.mins_since_sim_swap": 10}
        assert body["balance_after"] == 30000
        assert post(transfer).json() == body
        verdict = post(ev(6, "ANALYST_VERDICT", 30, ref_seq=5, verdict="FRAUD")).json()
        assert verdict["decision"] == "ACK"
        assert post(ev(7, "SESSION_END", 40)).status_code == 200
