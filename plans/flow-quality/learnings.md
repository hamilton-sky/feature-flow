# Learnings for flow-quality

Append one or two short lines per lesson, newest last, tagged with the ticket number.

- (01) Small mode checks Smoke before the first build. The benchmark starter must import successfully while the full Test command still requires the missing implementation and tests.
- (01) Use `PYTHONDONTWRITEBYTECODE=1` for the build and isolated child interpreters. A cache in a new top-level directory can cause the verifier to link that entire directory into earlier checkouts.
- (01) macOS refused a nested sandbox-exec with exit 71. Keep Codex's native shell sandbox and use sandbox-exec for the other checks. Use plain Markdown before the report table.
- (01) A successful Claude call can include tool denials. Report denial counts separately from the trial outcome.
