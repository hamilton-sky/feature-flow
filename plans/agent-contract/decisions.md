# Decisions: agent-contract

## Re-plan lighter (the user's choice, shammai, 2026-12-13)

The feature went over its time budget. The user chose, on a decision card ("Re-plan lighter"), to make tickets 02 to 08 lighter, to save time and tokens:

- Tickets 02, 03, 05, 06 and 07 go from Level 3 to Level 2. Ticket 08 stays Level 1.
- `Sensitive:` in commands.md is narrowed to `scripts/flow-trust.py`, the one trust-critical file. Ticket 04 edits it, so ticket 04 stays Level 3.
- `Gate: batch 3` is added to commands.md: the full gate and one reviewer for each checkpoint of 3 tickets, plus the final feature review.
- Scope, Done when checks, tests, `Floor: allow flow-edit`, Acceptance lines and the bar are unchanged. Ticket 01 (resolved) is unchanged.

Why: save time and tokens on the rest of the build without cutting what the feature promises.
