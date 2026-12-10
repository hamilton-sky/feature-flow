# Run a ticket's smoke, gate and checks in the document's order

Type: task
Status: open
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

