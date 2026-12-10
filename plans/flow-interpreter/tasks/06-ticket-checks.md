# Run a ticket's smoke, gate and checks in the document's order

Type: task
Status: resolved
Blocked by: 04
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Builder: backend
Touches: feature_flow/conductor/handlers/ticket_steps.py (new), feature_flow/conductor/buildchecks.py, feature_flow/conductor/phases/build.py, feature_flow/conductor/guards.py, tests/py/test_interpreter_ticket.py (new)

After a build, `Build.judge` and `buildchecks.py` run the gate and the checks in a fixed sequence (`CHECKS`, `GATE-*`, `GUARD-*`, `CHANGED`, `DONEWHEN-*`, `LEVEL-*`, `ACCEPT-TICKET-*`, test first), and `guards.before_ticket` runs the smoke. Move that order behind the program's ticket steps.

- `handlers/ticket_steps.py` (new): `HANDLES` for `command` (the smoke, `Smoke` of commands.md), `gate` (the ticket gate and quick gate, the boundary gate), and `run_check` for the built-in ids `floor-guard`, `footprint`, `done-when`, `ticket-acceptance`, `test-first`. Each calls the function `buildchecks.py` already has for it. A `run_check` with another `check_id` is a registered check: it keeps going through `block_runtime.routed_check` as today.
- `Build.judge` and `guards.before_ticket(stage=...)` call `interpreter.walk(c, "ticket", ctx)` over the steps between `smoke` and the review, in the document's order; the template's order is today's, so every recording stays equal. A failing step sends the ticket back exactly as today (same notes, same counters). The floor steps stay where the validator (ticket 03) keeps them, so no flow can skip them; the walk additionally stops with `STOP Block Flow ticket step <id> was not reached` if a ticket would end without having run `floor-guard`, `footprint` and `test-first` (a belt for a document that bypassed validation).
- A version 3 flow that swaps `done-when` and `ticket-acceptance` runs them in that order: the log shows `DONEWHEN-*` after `ACCEPT-TICKET-*` and `BLOCK-STEP done-when` after `BLOCK-STEP ticket-acceptance`.

Tests (`tests/py/test_interpreter_ticket.py`, new): the swap above; the same session with `flow.json = mode_flow_v3("careful")` prints the same `next` lines and the same log events apart from `BLOCK-STEP` lines as without a flow; a failing `floor-guard` still sends the ticket back; a registered extra check still runs; the walk's belt stops a hand-built program that omits `floor-guard`.

The only skip allowed in this ticket is the optional-extra guard, `unittest.skipUnless(find_spec("jsonschema"), ...)` or the same for `mcp`; any other skip, or a skip of another kind, is a floor failure.

## Not in this ticket

- Scouts, `ticket-ask` and the review steps: ticket 07.
- The run-level steps: ticket 05.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_interpreter_ticket.py"` prints `OK`.
- Recordings and package rules still pass (the checks below print `OK`); the existing build-check, floor and test-first tests pass.
- `bash tests/run.sh` passes (the gate runs it).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_interpreter_ticket.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_golden.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_block_root_check.py"
prints OK
```

## Reference

- spec.md, Design, Edge cases; Story 6 (the floor)
- `feature_flow/conductor/buildchecks.py`, `feature_flow/conductor/phases/build.py` (`judge`), `feature_flow/conductor/guards.py` (`before_ticket`), `feature_flow/conductor/block_runtime.py` (`routed_check`), `tests/py/golden/` (read-only)

## Answer


**Built**: `feature_flow/conductor/handlers/ticket_steps.py` (new: `HANDLES` for ticket `command`, `gate`, `run_check`); `buildchecks.py` (`BUILT_IN`, `FLOOR`, `walk(c, gate=True)`); `phases/build.py` (`judge` calls `buildchecks.walk(ws)` in place of `run(ws, pipeline(ws))`); `guards.py` (`Smoke.run` walks the ticket steps with `{"stage": "start"}`); `tests/py/test_interpreter_ticket.py` (new, committed alone first as 1698e97).

**Proof**: `python3 -m unittest discover -s tests/py -p test_interpreter_ticket.py` ran 9 tests, OK (it failed 8 of 9 at the test-only commit, for the missing `buildchecks.walk`). `test_golden.py` 14 tests OK, `test_conductor_package.py` 6 OK, `test_block_root_check.py` 4 OK, `test_buildchecks.py` 18 OK, `test_guards.py` 18 OK, `test_interpreter_program.py` 27 OK, floor tests 59 OK, checkpoint 12 OK, batch 6 OK, block routes 12 OK, gate 25 OK, layout 7 OK. The Smoke command of commands.md parses OK. `bash tests/run.sh`: left to the conductor's gate.

**Decisions**: `ctx` is a dict: `stage` ("start" runs only the smoke, "judge" only the gate and checks), `gate`, `notes`, `failed` (source, report), `reached`, `approved`. The walk returns the first Result and stops, so a passing step returns None and the handler logs its own `BLOCK-STEP` (only when the program is approved); a failing step returns `Result(source, True)` and the walk logs it. Each handler applies the same conditions as `pipeline` (gate on, checkpointed gate), so the template order equals today's. The belt is in `buildchecks.walk`: it tracks the floor steps reached (even when skipped by a condition) and raises `Stop("Block Flow ticket step <id> was not reached")`. The checkpoint's second run (full gate, Done when, acceptance at level 3) and the batch path still use `run`/`pipeline` directly. A `run_check` with a registered check id returns None here and keeps going through `block_routes`/`routed_check`.

**Shortcuts taken**: the same-session test is a unit-level comparison (patched checks, template with no flow vs the approved template) rather than a full golden session with `flow.json`; the golden recordings (no flow) pass unchanged. `BLOCK-STEP smoke` is logged only when a smoke command exists.

**For later tickets**: `program_for` is called once more per handler batch only for the approved lookup (cached in `ctx`). `ctx["stage"]` must be set by any new caller of `walk(c, "ticket", ctx)`; handlers of other types (ticket 07) should ignore the stages they do not own.

Extra file: tests/py/test_guards.py - its `Fake` conductor had no `all` or `settings.mode`, which the program lookup `Smoke.run` now reads; I added both to the fixture (no assertion changed).
