# Evaluate when at the five boundaries and record each route

Type: task
Status: resolved
Blocked by: 04
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Builder: backend
Reviewer: security
Touches: feature_flow/plan/block_conditions.py, feature_flow/conductor/block_facts.py, feature_flow/conductor/block_routes.py, feature_flow/conductor/block_runtime.py, feature_flow/conductor/phases/build.py, feature_flow/conductor/phases/review.py, tests/py/test_block_conditions.py, tests/py/test_block_routes.py

The conductor measures facts at each boundary, evaluates the admitted `when` steps hanging there, records a route for each, and follows the three targets that need no new phase: a `run_check`, the route word `build` and the route word `stop`. Reviews, consults and decisions come in the next tickets; until then admission accepts them but this ticket's runner stops on them with `STOP Block Flow target <id> is not supported yet`.

- `feature_flow/plan/block_conditions.py` (new): `evaluate(condition, facts)` → bool, pure, for every condition kind of version 1 and 2 (spec.md § Design, Facts), with `all`, `any` and `not`. `touches` uses the same matcher as `commands.md`'s `Sensitive:` line (`feature_flow/plan/tickets.py`'s `matches_sensitive` or what it calls). A fact the boundary does not have makes the condition false and is named in the route's reason.
- `feature_flow/conductor/block_facts.py` (new): `measure(ws, boundary)` → the facts dict: mode, the measured level, the paths changed since the ticket's base (`feature_flow/infra/git.py`'s `diff_names`), the ticket's header fields, `failures` (how many times the ticket has been sent back in this run, the current failure included, counted from the run's own records), the attempt number, the last result of each named check for this ticket, `diff_lines` (`diff_size`), `budget_spent` (from `feature_flow/conductor/budget.py`, none without a budget) and each consult step's last outcome.
- `feature_flow/conductor/block_routes.py` (new): `at(ws, boundary)` runs the boundary's root steps in flow order. A `when` records a route row (`kind` `when`; `selected` `then` when its condition holds, `otherwise` when it does not and the step has an `otherwise`, `none` when it has none; `by` `script`; `reason` naming the facts it read) and logs `BLOCK-ROUTE <step> <selected> script`, then runs the selected targets in order: a `run_check` runs and is recorded as today's appended checks are (`block_runtime._run_check`), and a failure sends the ticket back with its output; `build` sends the ticket back with the step's reason as a rework round; `stop` raises `Stop("<ticket> stopped by Block Flow step <step>: <reason>")`. A route to `build` or `stop` ends the boundary. A boundary evaluated again for the same ticket attempt (a `next` after a STOP) reuses its recorded routes instead of recording new ones, so every `next` after a `stop` route prints the same STOP.
- The hooks, each one short call (search hints): `before_build` in `Build.hand_out` before the `BUILD` line is emitted; `after_build` in `Build.judge` next to the call to `block_runtime.ticket(ws)`; `after_review` in `Review.judge` before `ws.pass_ticket()`; `on_fail` in `Build.judge` and `Review.judge` before each `ws.send_back(...)`; `after_tickets` in `block_runtime.finish`. Each hook does nothing without an active version 2 flow, so no state, log or output changes for any other run. Leave the `"BUILD %s %s %s%s"` line in `Build.hand_out` exactly as it is: `tests/py/test_trust_drive.py`'s `PlantedBytecode` reads it from that file.

Add `tests/py/test_block_conditions.py` (new): a table of condition, facts and result for every kind. Add `tests/py/test_block_routes.py` (new), driving throwaway repos with `FLOW_TRUSTED=1`: a `when` `touches` at `after_build` routing to a registered `run_check` runs it for a ticket that touches the path and records `then`, and records `otherwise` (or `none`) for one that does not; a failing routed check sends the ticket back; a `when` `failures: {"at_least": 2}` at `on_fail` routing to `stop` stops on the second failure, and the next `next` prints the same STOP; an `after_tickets` `when` on `diff_lines` routes to a feature check; the evidence passes `read_progress` throughout.

## Not in this ticket

- `review` and consult `agent` targets: the next ticket. `decide` and `ask_human`: the ticket after it.
- Showing routes in `blocks progress`, `replay`, the report or the page: the views' ticket.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_block_conditions.py" -v` prints `OK`.
- `python3 -m unittest discover -s tests/py -p "test_block_routes.py" -v` prints `OK`.
- `tests/py/test_golden.py` and `tests/py/test_conductor_package.py` pass unchanged (each check below prints `OK`).
- `bash tests/run.sh` passes (the gate runs it).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_block_conditions.py" -v
prints OK
$ python3 -m unittest discover -s tests/py -p "test_block_routes.py" -v
prints OK
$ python3 -m unittest discover -s tests/py -p "test_golden.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
```

## Reference

- spec.md § Design (the boundaries table, Route targets, Facts), § Interfaces (Evidence), § Edge cases (a route to `stop`, two steps at one boundary)
- `feature_flow/conductor/phases/build.py` (`Build.hand_out`, `Build.judge`), `feature_flow/conductor/phases/review.py` (`Review.judge`), `feature_flow/conductor/block_runtime.py` (`ticket`, `finish`, `_run_check`), `feature_flow/conductor/workspace.py` (`send_back`, `pass_ticket`; at 399 lines it may not grow)

## Answer

**Built**: `feature_flow/plan/block_conditions.py` (new: `evaluate(condition, facts, read=None)`), `feature_flow/conductor/block_facts.py` (new: `measure(ws, boundary, data, source="")`), `feature_flow/conductor/block_routes.py` (new: `at(ws, boundary)`, `on_fail(ws, source, report)`), `block_runtime.py` (`routed_check`, `_plain`, the `after_tickets` hook in `finish`; 327 -> 357 lines), one-line hooks in `phases/build.py` (`before_build` first line of `hand_out`, `after_build` after `block_runtime.ticket(ws)`, `on_fail` before both `send_back`s) and `phases/review.py` (`after_review` before `pass_ticket`, `on_fail` before `send_back`), `tests/py/test_block_conditions.py` (8 tests) and `tests/py/test_block_routes.py` (12 tests), committed first and failing (`test(dynamic-flow): 05 failing test`: conditions test an import error, routes 12 of 12 failed on missing routes).

**Proof** (all run fresh after the last edit):
- `python3 -m unittest discover -s tests/py -p "test_block_conditions.py" -v`: `Ran 8 tests ... OK`.
- `... -p "test_block_routes.py" -v`: `Ran 12 tests ... OK`.
- `... -p "test_golden.py"`: `Ran 14 tests ... OK`. `... -p "test_conductor_package.py"`: `Ran 6 tests ... OK`.
- Also `OK`: `test_layout` (7), `test_trust_drive` (11), `test_trust_runner` (77), `test_block_admission_v2` (17), `test_block_execution` (19), `test_block_progress`, `test_block_ratchet`, `test_block_floor`, `test_block_history`, `test_block_catalog`, `test_blocks_cli`, `test_recovery` (40). Smoke (Python 3.9 parse) exit 0.
- `bash tests/run.sh`: left to the conductor's gate. The acceptance folder run did not finish inside my 100 s limit, so I did not read its result.

**Decisions**:
- A routed or boundary-hung `run_check` has no row in the admitted `checks`, so the route makes its own row in `data["checks"]` (`id` `<step>@<ticket>`, or the step id after the tickets; `step`, `routed: true`, `added_in` the initial revision so a later repair's `added` lists stay right) and runs it with `block_runtime._run_check`. `_definitions`, `ticket_numbers`, `ticket` and `finish` skip `routed` rows, so the pin check and the appended-check runner are unchanged.
- A failed routed check: sent back with its output at `after_build` (check round) and `after_review` (review round); its output joins the findings at `on_fail` (already being sent back); a stop at `before_build` and `after_tickets` (no build to go back to).
- Route `build`: at `before_build` and `on_fail` it ends the boundary and carries on; at `after_build`/`after_review` it calls `ws.send_back("Block Flow step <id>", <step reason>)`; after the tickets it stops with a message. A send-back a route makes does not run `on_fail` again.
- Same-attempt reuse: a route row also carries `round` and `attempt` (extra keys, `read_progress` ignores them); a boundary met again with the same ticket, step, round and attempt reuses that row and re-runs its targets (a passed check is not run twice), so every `next` after a `stop` prints the same STOP. `before_build` runs before `count_run` and before the attempt is raised, so a STOP there leaves the state untouched.
- Facts: `failures` is `round` (plus 1 at `on_fail`); `attempt` is the attempt (plus 1 at `before_build`); `check` has the appended checks' last result (routed ones by step id), `floor-guard` and `footprint` as passed (the gate-only ones too when the gate is on) and the failing build check as failed at `on_fail`; `decision` reads recorded routes; `review` and `consult` facts are empty until the next tickets, so a condition on them is false; `diff_lines` after the tickets counts from the revision at `start`. An unknown fact is false, also under `not`.
- STOP wording: `<ticket name> stopped by Block Flow step <step>: <reason>` (the feature name after the tickets); `Block Flow target <id> is not supported yet` for a review, consult, `decide` or `ask_human` target or root.

**Shortcuts taken**:
- After the tickets a recorded route is reused for the whole run (the key is round 0, attempt 0): a Final review that reopens a ticket and reaches `finish` again re-runs the same targets without re-reading the facts. Worth fixing when the views/final-review ticket needs it (add the head to the key).
- `block_routes` uses `block_runtime`'s underscored helpers (`_pinned`, `_sequence`, `_save`, `_failure`), as `block_runtime` already uses `admission._git`; no public wrappers were added to keep `block_runtime.py` small.
- The `check` fact marks `done-when`, `ticket-acceptance` and `test-first` passed whenever the gate is on, without reading which of them skipped.

**For later tickets**: the next ticket (review and consult targets) replaces the `unsupported` stop in `block_routes._Walk.target` and fills `facts["reviews"]` and `facts["consults"]` in `block_facts.measure`; `decide`/`ask_human` rows must carry `round` and `attempt` the way `record` does, if they are to be reused the same way. Views (`blocks progress`, report, page) will see `routed` check rows in `checks` (with `step`) and the extra `round`/`attempt` keys on routes. Extra file: none.
