import pytest

from app.validation import Invalid, check
from test_engine import event, rules, start


def code(e):
    with pytest.raises(Invalid) as info:
        check(e)
    return info.value.code


def test_session_start_without_default_is_rejected():
    e = start()
    del e["config"]["rules"]["default"]
    assert code(e) == "MISSING_FIELD"


def test_rule_with_wrong_types_is_rejected():
    bad = {"id": "R-1", "priority": "1", "enabled": True, "text": "x"}
    assert code(event(2, "RULES_UPDATE", rules=rules([bad]))) == "INVALID_FIELD"


def test_unknown_default_decision_is_rejected():
    rs = rules()
    rs["default"]["decision"] = "MAYBE"
    assert code(event(2, "RULES_UPDATE", rules=rs)) == "INVALID_FIELD"


def test_rule_list_must_be_a_list():
    rs = rules()
    rs["rules"] = {}
    assert code(event(2, "RULES_UPDATE", rules=rs)) == "INVALID_FIELD"


def test_valid_ruleset_passes():
    check(start())
    check(event(2, "RULES_UPDATE", rules=rules()))
