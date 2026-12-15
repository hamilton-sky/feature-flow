# Run the bar and the acceptance tests, and record the results

Type: task
Status: resolved
Blocked by: 07
Test first: no
Level: 1
Floor: allow flow-edit
Builder: docs
Touches: .feature-flow/state/draft/orchestrator-depth/tasks/08-run-the-bar.md

This ticket changes no file but its own Answer. It runs the proof of the bar (spec.md, Goal and the bar) once every other ticket is resolved, and records what the commands printed.

- Run `bash tests/run.sh` (about 11 minutes) and copy its last lines into the Answer.
- Run the Acceptance line of commands.md, `python3 -m unittest discover -s plans/orchestrator-depth/acceptance -v`, and copy its last lines into the Answer.
- Resolve the ticket with both results written down, whether or not they passed (a failure is reported by the conductor's own acceptance run and the final review, not fixed here).

## Not in this ticket

- Any fix to code, tests or docs: a failure is recorded, not repaired.

## Done when

- The Answer holds the last lines of `bash tests/run.sh` (with the `failed` count; it is long, so not in the check block) and of the acceptance command.
- The acceptance command ran: it prints `OK`.

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s plans/orchestrator-depth/acceptance -v
prints OK
```

## Reference

- spec.md § Goal and the bar; commands.md (`Test:`, `Acceptance:`)

## Answer

- **Built**: no file changed but this ticket.
- **Proof**:
  - `bash tests/run.sh` last lines: `  ok    and TESTFIRST-FAIL in the log` then `467 passed, 0 failed`. The bar passes. No test_blocks_mcp failure appeared (no "mcp" line in the output).
  - `python3 -m unittest discover -s plans/orchestrator-depth/acceptance -v` ended `Ran 48 tests in 146.058s` / `FAILED (failures=2)` (exit 1, no `OK`). The two failures are the known ones in test_story_1_level_3_tickets_share_the_story_build.py, ruled TEST WRONG by the product owner (ticket 01 `## Consulted`): `test_a_level_3_ticket_outside_any_story_is_built_alone_with_its_own_review` and `test_the_checklist_names_a_ticket_with_a_sensitive_path`. The other 46 passed.
  - The "prints OK" bullet is therefore not met as written; it is recorded, not repaired, as the ticket says.
- **Decisions**: resolved with both results written down, as the ticket asks.
- **Shortcuts taken**: none
- **For later tickets**: none. The conductor's own acceptance run and final review judge the 2 TEST WRONG failures.

Handoff: bar is 467 passed, 0 failed; acceptance is 46 of 48 passing, the 2 failures being the product-owner-ruled TEST WRONG tests in test_story_1_*.py.
