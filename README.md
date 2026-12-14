# NightWatch — Epoch Zero

Initial executable baseline for RUET CSE FEST 2K27 BYTE CITY, Mission 01. Synthetic banking events only.

## Run locally

    python -m venv .venv
    source .venv/bin/activate
    pip install -r requirements-dev.txt
    uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1

GET or HEAD /health returns {"status":"ok"}. POST /decide accepts one JSON event.
Use a single worker and a single replica because sessions are in memory.

## Tests

    python -m pytest -q
    python scripts/replay.py problem_set/Night_Watch_Night_0.json --url http://127.0.0.1:8000
    python scripts/replay.py problem_set/Night_Watch_Night_0.json --url http://127.0.0.1:8000 --suffix=-run2

The replay prints each call's latency and fails on any answer slower than 8 s. Use --suffix to replay
again on the same server; otherwise every answer comes from the duplicate cache.

| Suite | Result |
| --- | --- |
| pytest (engine, rules, validation, prompt, API, a synthetic night through HTTP) | 39 passed |
| Night 0 replay against a local server | 7 / 7, every call under 10 ms |

GitHub Actions runs pytest on every push and pull request.

## Modules

- app/main.py: HTTP endpoints
- app/validation.py: envelope and event validation
- app/engine.py: per-session ordering, cache, ledger, holds and verdicts
- app/features.py: built-in facts and history feature registry
- app/rules.py: strict DSL evaluator, initial English patterns, optional LLM fallback (parallel, cached)
- app/prompt.py: system prompt for the LLM fallback, built from the feature registry
- scripts/replay.py: replays an organizer fixture against a running server

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| PORT | 8000 | Port inside the container |
| RULE_LLM_API_KEY | empty | Key for the optional LLM compiler; empty means local parser only |
| RULE_LLM_BASE_URL | https://api.openai.com/v1 | Any OpenAI-compatible endpoint, e.g. https://generativelanguage.googleapis.com/v1beta/openai for Gemini |
| RULE_LLM_MODEL | empty | Model name, required when a key is set |
| RULE_LLM_TIMEOUT | 4 | Seconds for one LLM call |
| RULE_COMPILE_TIMEOUT | 5.5 | Seconds for compiling a whole ruleset before answering 422 |

See .env.example. Set real keys only in the hosting platform's secret settings.

## Container

    docker build -t nightwatch .
    docker run --rm -p 8000:8000 nightwatch

## Review fixes (December 2026)

Each fix has a test in tests/.

| Problem | Effect before | Fix |
| --- | --- | --- |
| Duplicate check compared received_at | A retry of the same event got 409 PAYLOAD_MISMATCH | received_at is ignored when matching duplicates |
| NONE kept next to fraud reasons | reason_codes like ["NONE", "MULE_ACTIVITY"] | NONE only when no other reason is left |
| Cancelled waiting request stayed queued | The night's queue could stall for good | The waiter is removed and the queue woken |
| Ruleset shape not validated | SESSION_START without default crashed with 500 | MISSING_FIELD / INVALID_FIELD |
| 25-minute failed-login window | Compiled to f.failed_logins_25m, which does not exist; rule never matched | f.failed_25m |
| Reason picked from a set | A text naming two reason phrases could compile differently | The reason after the outcome words |
| LLM fallback | Missing model name crashed, fenced JSON failed, rules compiled one by one | Clear error, tolerant parsing, parallel calls, cache by text |
| Unexpected errors | Plain-text 500 | {"error": "INTERNAL_ERROR"} and a log line |
| HEAD /health | 405 for uptime monitors | 200 |

## Important limitations / next steps

This is a development baseline, not a validated contest submission. Night 0 replays 7 / 7, but that sample has only two rules. The deterministic English parser covers only a small subset of the published phrasing conventions, including the sample's core patterns. Expand and test it for arbitrary nesting, negation, typed comparisons, lists, enum phrases and all feature descriptions. Unsupported rules go to the LLM compiler when a key is configured; without one the whole ruleset returns 422, so set a key before deploying. Optional OpenAI-compatible compiler needs RULE_LLM_API_KEY, RULE_LLM_MODEL and optionally RULE_LLM_BASE_URL set on the host; ChatGPT/Copilot coding subscriptions are not runtime API keys. Keep secrets out of Git.

The documents do not clearly specify aggregation across conflicting matched decisions; the current assumption is strongest decision (DECLINE > HOLD > APPROVE), with unique reasons in evaluation order. Verify with organizers. Additional validation, cancellation behavior and concurrency stress tests are needed. Restarting loses sessions. Do not deploy multiple workers. No supplied problem materials or answer fixture have been committed.

## AI disclosure

ChatGPT assisted with architecture, initial source code and documentation. Claude assisted with the December review: finding the bugs listed above, the fixes, the tests and this documentation. Every change was run against the test suite and the Night 0 replay. The team must review and validate the implementation, disclose any additional AI tools, and deploy before the deadline.
