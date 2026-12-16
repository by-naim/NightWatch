from app.features import FEATURES
from app.rules import compile_one, local_condition


def rule(text, rid="R-1"):
    return {"id": rid, "priority": 1, "enabled": True, "text": text}


def test_failed_logins_25_minutes_uses_the_table_name():
    c = local_condition("If the customer has failed to log in 3 or more times in the 25 minutes before this event, "
                        "hold it for the analysts as an account takeover, and keep checking the rest.")
    assert c == {"fact": "f.failed_25m", "op": "gte", "value": 3}
    assert c["fact"] in FEATURES


def test_failed_logins_other_windows():
    for n in (20, 30, 45, 60):
        c = local_condition(f"If the customer has failed to log in 2 or more times in the {n} minutes before this event, "
                            "hold it for the analysts as an account takeover, and keep checking the rest.")
        assert c["fact"] == f"f.failed_logins_{n}m" and c["fact"] in FEATURES


def test_reason_is_the_one_after_the_outcome():
    from app.rules import outcome
    text = ("If the memo mentions money sent as mule activity before, decline it as a social engineering scam, "
            "and don't check any further rules.")
    then, stop = outcome(text)
    assert then["reason"] == "SOCIAL_ENGINEERING_SCAM" and then["decision"] == "DECLINE" and stop


def test_thousands_separator_in_amount():
    c = local_condition("If the amount is 50,000 Taka or more, hold it for the analysts as mule activity, "
                        "and keep checking the rest.")
    assert c == {"fact": "event.amount", "op": "gte", "value": 50000}


def test_amount_operators():
    cases = {"at least 500 Taka": "gte", "500 Taka or more": "gte", "more than 500 Taka": "gt",
             "less than 500 Taka": "lt", "500 Taka or less": "lte", "no more than 500 Taka": "lte",
             "exactly 500 Taka": "eq"}
    for words, op in cases.items():
        c = local_condition(f"If the amount is {words}, hold it for the analysts as mule activity, "
                            "and keep checking the rest.")
        assert c == {"fact": "event.amount", "op": op, "value": 500}, words


def test_llm_needs_a_model_name(monkeypatch):
    import pytest
    from app.rules import llm_condition
    monkeypatch.setenv("RULE_LLM_API_KEY", "test-key")
    monkeypatch.delenv("RULE_LLM_MODEL", raising=False)
    with pytest.raises(ValueError, match="RULE_LLM_MODEL"):
        llm_condition("anything")


def test_parse_answer_handles_fences_and_wrappers():
    from app.rules import parse_answer
    leaf = {"fact": "event.amount", "op": "gte", "value": 5}
    assert parse_answer('{"fact": "event.amount", "op": "gte", "value": 5}') == leaf
    assert parse_answer('```json\n{"fact": "event.amount", "op": "gte", "value": 5}\n```') == leaf
    assert parse_answer('{"when": {"fact": "event.amount", "op": "gte", "value": 5}}') == leaf


def test_normalize_wraps_single_values_for_list_operators():
    from app.rules import normalize
    c = normalize({"any": [{"fact": "event.rail", "op": "in", "value": "RTGS"},
                           {"not": {"fact": "event.memo", "op": "is_missing", "value": "x"}}]})
    assert c == {"any": [{"fact": "event.rail", "op": "in", "value": ["RTGS"]},
                         {"not": {"fact": "event.memo", "op": "is_missing", "value": None}}]}


def test_llm_rules_compile_in_parallel_and_keep_order(monkeypatch):
    import time
    import app.rules as rules_mod

    def slow_llm(text):
        time.sleep(0.3)
        return {"fact": "undefined.score", "op": "gte", "value": int(text.split()[4])}

    monkeypatch.setattr(rules_mod, "llm_condition", slow_llm)
    texts = [f"If the score is {n} or more by the new model, hold it for the analysts as mule activity, "
             "and keep checking the rest." for n in range(4)]
    ruleset = {"default": {"decision": "APPROVE", "reason": "NONE"},
               "rules": [{"id": f"R-{n}", "priority": n, "enabled": True, "text": t} for n, t in enumerate(texts)]}
    t0 = time.perf_counter()
    compiled = rules_mod.compile_rules(ruleset)
    assert time.perf_counter() - t0 < 0.9
    assert [c["id"] for c in compiled] == ["R-0", "R-1", "R-2", "R-3"]
    assert [c["when"]["value"] for c in compiled] == [0, 1, 2, 3]


def test_llm_answers_are_cached_by_text(monkeypatch):
    import app.rules as rules_mod
    calls = []

    def fake_llm(text):
        calls.append(text)
        return {"fact": "undefined.score", "op": "gte", "value": 7}

    monkeypatch.setattr(rules_mod, "llm_condition", fake_llm)
    monkeypatch.setattr(rules_mod, "_cache", {})
    text = "If the risk score is 7 or more, decline it as mule activity, and don't check any further rules."
    first = rules_mod.compile_one(rule(text))
    second = rules_mod.compile_one(rule(text, "R-2"))
    assert len(calls) == 1
    assert first["when"] == second["when"] and first["when"] is not second["when"]
