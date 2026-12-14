# Changelog

## Unreleased: review fixes

### Fixed
- Retries with a new `received_at` are treated as duplicates instead of `409 PAYLOAD_MISMATCH`.
- `NONE` is dropped from `reason_codes` when a fraud reason matched.
- A cancelled waiting request no longer stalls the session queue.
- A malformed ruleset returns `MISSING_FIELD` / `INVALID_FIELD` instead of a 500 crash.
- The 25-minute failed-login phrase compiles to `f.failed_25m`.
- The reason code no longer depends on set iteration order.
- A missing `RULE_LLM_MODEL` gives a clear error.
- Unexpected errors return `{"error": "INTERNAL_ERROR"}`.

### Added
- Amounts with thousands separators and "exactly N Taka".
- LLM fallback: tolerant JSON parsing, list normalization, parallel compile, cache by text hash,
  configurable timeouts, a fuller prompt with the published phrasing conventions.
- `HEAD /health` and `GET /`.
- Replay timing, `--suffix`, synthetic end-to-end test, GitHub Actions, Docker health check,
  non-root user and `.dockerignore`.
