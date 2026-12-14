from app.features import FEATURES
from app.prompt import SYSTEM_PROMPT


def test_prompt_lists_every_feature():
    for name in FEATURES:
        assert name in SYSTEM_PROMPT
