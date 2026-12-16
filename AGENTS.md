# NightWatch implementation guidance

Read all local organizer files in problem_set/ before changes. They are not tracked; obtain them from the team's official ZIP. Treat the specification as authoritative.

Priority:
1. Run python -m pytest and replay Night 0 against a fresh server.
2. Extend the English compiler to handle the published conventions and all keyword descriptions. Never hardcode IDs, thresholds, or expected answers. Prefer deterministic parsing with validated DSL.
3. Add synthetic fixtures for nested conditions, strict types, all history windows, multiple matching rules, updates, invalid requests, duplicates, out-of-order delivery, gap expiry, holds, verdicts, freezes and concurrent sessions.
4. Review validation precedence and request cancellation; ensure every call finishes within 8 seconds.
5. Clarify the unspecified aggregation of multiple conflicting matched rules with organizers; document the decision.
6. Deploy one worker/replica, keep the service reachable through the full evaluation window, and submit only the tested commit before the deadline.

Run python -m pytest before every commit; CI runs it too. Do not expose secrets, upload organizer files without authorization, invent fraud rules, or claim tests passed unless actually executed. Keep AI assistance disclosed in README. Do not push changes after submission locks.
