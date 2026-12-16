from app.features import FEATURES
from app.prompt import SYSTEM_PROMPT


def test_prompt_lists_every_feature():
    for name in FEATURES:
        assert name in SYSTEM_PROMPT


def test_prompt_explains_operator_phrases():
    for phrase in ("or more", "or less", "is one of", "is none of", "ignoring case", "is missing or null"):
        assert phrase in SYSTEM_PROMPT


def test_prompt_lists_enum_codes_and_typed_values():
    for word in ("EXPAT_FAMILY", "INTERNAL", "60+", "the number 1", "counterparty.is_new eq true"):
        assert word in SYSTEM_PROMPT


def test_prompt_explains_grouping_and_undefined_keywords():
    for word in ('"any"', '"not"', "on top of both of those", "undefined.<name>"):
        assert word in SYSTEM_PROMPT
