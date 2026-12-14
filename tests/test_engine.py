import asyncio
from app.engine import Engine
from app.rules import match, compile_one
from app.validation import Invalid
from app.main import app
from fastapi.testclient import TestClient

def event(n,typ,**kw):
    ts=f"2026-12-10T22:{n:02}:00+06:00"
    return dict(session_id="S-test",seq=n,type=typ,ts=ts,received_at=ts,**kw)

def rules(items=None):
    return {"version":"R","default":{"decision":"APPROVE","reason":"NONE"},"rules":items or []}

def start(items=None,capacity=1,session="S-test"):
    e=event(1,"SESSION_START",config={"night_start":"2026-12-10T22:00:00+06:00",
      "night_end":"2026-12-11T04:00:00+06:00","hold_capacity_per_hour":capacity,"gap_timeout_ms":50,
      "accounts":[{"account_id":"A-1","customer_id":"C-1","balance":1000},{"account_id":"A-2","customer_id":"C-2","balance":0}],"rules":rules(items)})
    e["session_id"]=session
    return e

def customer():
    return {"id":"C-1","segment":"GENERAL","age_band":"26-35","account_age_days":365,
        "last_active_days":1,"avg_monthly_out":1000,"home_geo":"Dhaka"}

def transfer(n,amount=100,rail="INTERNAL"):
    return event(n,"TRANSFER",customer=customer(),account_id="A-1",amount=amount,rail=rail,
        device_id="D-1",geo="Dhaka",counterparty={"account_id":"A-2","bank":"Byte","name":"Test","first_seen":None})

def test_health_and_malformed():
    with TestClient(app) as client:
        assert client.get("/health").json()=={"status":"ok"}
        r=client.post("/decide",content="{")
        assert (r.status_code,r.json())==(400,{"error":"MALFORMED_JSON"})

def test_strict_operators():
    assert not match({"fact":"x","op":"eq","value":1},{"x":True})
    assert not match({"fact":"x","op":"neq","value":1},{"x":None})
    assert match({"not":{"fact":"x","op":"gte","value":5}},{"x":None})
    assert match({"fact":"x","op":"contains_any","value":["É"]},{"x":"e\u0301"})

def test_order_duplicates_and_ledger():
    async def run():
        eng=Engine()
        assert (await eng.decide(start()))[0]==200
        late=asyncio.create_task(eng.decide(transfer(3,200)))
        await asyncio.sleep(.005)
        first=await eng.decide(transfer(2,900))
        second=await late
        assert first[1]["balance_after"]==100
        assert second[1]["reason_codes"]==["INSUFFICIENT_FUNDS"]
        assert (await eng.decide(transfer(2,900)))==first
        assert eng.sessions["S-test"].balances["A-2"]==900
        try:await eng.decide(transfer(2,901))
        except Invalid as e:assert (e.status,e.code)==(409,"PAYLOAD_MISMATCH")
        else:raise AssertionError("mismatch accepted")
    asyncio.run(run())

def test_gap_and_invalid_retry():
    async def run():
        eng=Engine()
        await eng.decide(start())
        try:await eng.decide(transfer(2,0))
        except Invalid as e:assert e.code=="INVALID_FIELD"
        else:raise AssertionError("invalid amount accepted")
        assert (await eng.decide(transfer(3)))[1]["balance_after"]==900
        try:await eng.decide(transfer(2))
        except Invalid as e:assert e.code=="STALE_SEQ"
        else:raise AssertionError("stale accepted")
    asyncio.run(run())

def test_hold_verdict_and_capacity():
    async def run():
        eng=Engine()
        r={"id":"rule","priority":1,"enabled":True,"text":"If the amount is at least 100 Taka, hold it for the analysts as mule activity, and keep checking the rest."}
        assert (await eng.decide(start([r])))[0]==200
        a=(await eng.decide(transfer(2)))[1]
        assert a["decision"]=="HOLD" and a["balance_after"]==900
        await eng.decide(event(3,"ANALYST_VERDICT",ref_seq=2,verdict="FRAUD"))
        b=(await eng.decide(transfer(4)))[1]
        assert b["reason_codes"]==["HOLD_CAPACITY_EXCEEDED"]
        assert b["balance_after"]==900
        assert eng.sessions["S-test"].balances["A-2"]==100
    asyncio.run(run())

def test_isolation_and_failed_update():
    async def run():
        eng=Engine()
        await eng.decide(start())
        await eng.decide(start(session="S-other"))
        await eng.decide(transfer(2))
        assert eng.sessions["S-other"].balances["A-1"]==1000
        bad={"id":"bad","priority":1,"enabled":True,"text":"unparseable"}
        update=event(3,"RULES_UPDATE",rules=rules([bad]))
        assert await eng.decide(update)==(422,{"error":"COMPILATION_FAILED"})
        assert await eng.decide(update)==(422,{"error":"COMPILATION_FAILED"})
        assert (await eng.decide(transfer(4)))[1]["decision"]=="APPROVE"
    asyncio.run(run())

def test_retry_with_new_received_at_is_a_duplicate():
    async def run():
        eng=Engine()
        await eng.decide(start())
        first=await eng.decide(transfer(2))
        retry=transfer(2);retry["received_at"]="2026-12-10T22:02:05+06:00"
        assert await eng.decide(retry)==first
        assert eng.sessions["S-test"].balances["A-1"]==900
    asyncio.run(run())

def test_none_reason_is_dropped_next_to_a_fraud_reason():
    async def run():
        eng=Engine()
        ok={"id":"a","priority":1,"enabled":True,"text":"If the amount is at least 1 Taka, approve it with no fraud reason, and keep checking the rest."}
        mule={"id":"b","priority":2,"enabled":True,"text":"If the amount is at least 100 Taka, hold it for the analysts as mule activity, and keep checking the rest."}
        await eng.decide(start([ok,mule]))
        body=(await eng.decide(transfer(2)))[1]
        assert body["decision"]=="HOLD"
        assert body["reason_codes"]==["MULE_ACTIVITY"]
        assert body["matched_rules"]==["a","b"]
    asyncio.run(run())

def test_only_none_reasons_stay_none():
    async def run():
        eng=Engine()
        ok={"id":"a","priority":1,"enabled":True,"text":"If the amount is at least 1 Taka, approve it with no fraud reason, and keep checking the rest."}
        await eng.decide(start([ok]))
        assert (await eng.decide(transfer(2)))[1]["reason_codes"]==["NONE"]
    asyncio.run(run())

def test_cancelled_waiter_does_not_stall_the_night():
    async def run():
        eng=Engine()
        await eng.decide(start())
        waiting=asyncio.create_task(eng.decide(transfer(3)))
        await asyncio.sleep(.01)
        waiting.cancel()
        await asyncio.gather(waiting,return_exceptions=True)
        await eng.decide(transfer(2))
        status,body=await asyncio.wait_for(eng.decide(transfer(4)),1)
        assert status==200 and body["decision"]=="APPROVE"
    asyncio.run(run())

def at(n,minute,hour=22):
    e=transfer(n);ts=f"2026-12-10T{hour}:{minute:02}:00+06:00"
    e["ts"]=e["received_at"]=ts
    return e

def test_freeze_declines_later_payments():
    async def run():
        eng=Engine()
        r={"id":"big","priority":1,"enabled":True,"text":"If the amount is at least 500 Taka, decline it as an account takeover, freeze the account, and don't check any further rules."}
        await eng.decide(start([r]))
        first=(await eng.decide(transfer(2,600)))[1]
        assert first["decision"]=="DECLINE" and first["actions"]==[{"type":"FREEZE","account_id":"A-1"}]
        assert first["balance_after"]==1000
        later=(await eng.decide(transfer(3,10)))[1]
        assert (later["decision"],later["reason_codes"])==("DECLINE",["ACCOUNT_FROZEN"])
    asyncio.run(run())

def test_hold_capacity_resets_on_the_next_dhaka_hour():
    async def run():
        eng=Engine()
        r={"id":"rule","priority":1,"enabled":True,"text":"If the amount is at least 100 Taka, hold it for the analysts as mule activity, and keep checking the rest."}
        await eng.decide(start([r],capacity=1))
        assert (await eng.decide(at(2,10)))[1]["decision"]=="HOLD"
        assert (await eng.decide(at(3,59)))[1]["reason_codes"]==["HOLD_CAPACITY_EXCEEDED"]
        assert (await eng.decide(at(4,0,hour=23)))[1]["decision"]=="HOLD"
    asyncio.run(run())

def test_legit_verdict_on_internal_hold_credits_the_payee():
    async def run():
        eng=Engine()
        r={"id":"rule","priority":1,"enabled":True,"text":"If the amount is at least 100 Taka, hold it for the analysts as mule activity, and keep checking the rest."}
        await eng.decide(start([r]))
        await eng.decide(transfer(2,300))
        s=eng.sessions["S-test"]
        assert (s.balances["A-1"],s.balances["A-2"])==(700,0)
        await eng.decide(event(3,"ANALYST_VERDICT",ref_seq=2,verdict="LEGIT"))
        assert (s.balances["A-1"],s.balances["A-2"])==(700,300)
        assert "A-2" not in s.fraud
    asyncio.run(run())

def test_fraud_verdict_marks_the_payee():
    async def run():
        from app.features import fact
        eng=Engine()
        await eng.decide(start())
        await eng.decide(transfer(2))
        await eng.decide(event(3,"ANALYST_VERDICT",ref_seq=2,verdict="FRAUD"))
        s=eng.sessions["S-test"]
        assert fact("counterparty.confirmed_fraud",transfer(4),s) is True
    asyncio.run(run())

def test_duplicate_of_a_waiting_event_gets_the_same_answer():
    async def run():
        eng=Engine()
        await eng.decide(start())
        a=asyncio.create_task(eng.decide(transfer(3,50)))
        b=asyncio.create_task(eng.decide(transfer(3,50)))
        await asyncio.sleep(.01)
        await eng.decide(transfer(2,50))
        ra,rb=await asyncio.gather(a,b)
        assert ra==rb and ra[1]["balance_after"]==900
    asyncio.run(run())

def test_unknown_session_and_account():
    async def run():
        eng=Engine()
        try:await eng.decide(transfer(2))
        except Invalid as e:assert e.code=="UNKNOWN_SESSION"
        else:raise AssertionError("unknown session accepted")
        await eng.decide(start())
        bad=transfer(2);bad["account_id"]="A-404"
        try:await eng.decide(bad)
        except Invalid as e:assert e.code=="UNKNOWN_ACCOUNT"
        else:raise AssertionError("unknown account accepted")
    asyncio.run(run())
