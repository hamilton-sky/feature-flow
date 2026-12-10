# Make plan repair and the session handoff blocks

Type: task
Status: open
Blocked by: 06
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Builder: backend
Touches: feature_flow/conductor/handlers/session_steps.py (new), feature_flow/conductor/guards.py, feature_flow/conductor/repair.py, tests/py/test_interpreter_session.py (new)

Two hard-wired pieces of the run become run-level blocks.

- `("run", "handoff")`: `guards.handoff`/`guards.before_next` hand the session off after `per_session` tickets (a mode default: fix 4, small 6, feature 4, careful 3; agent-driven runs never hand off without an explicit limit; `FLOW_TICKETS_PER_SESSION`). The block's `after_tickets` is `"by-mode"` (today's value) or a number. With a number under a version 3 flow, that number is the limit; `FLOW_TICKETS_PER_SESSION` still wins when set (an operator override, as today). Template runs hand off exactly as before.
- `("run", "plan_repair")`: `repair.py` (`replan-prompt repair`, `repair-check`, the repair commit that lets `next` build the stopped ticket again) and `guards.after_repair` run under the block's handler; `on` is `stuck` (a ticket stopped) or `gap` (the plan has a gap). A document without a `plan_repair` step has no repair: a stopped ticket stays stopped and `replan-prompt repair` answers `STOP Block Flow has no plan_repair step`. Every template has the step, so today's runs are unchanged.
- `guards.py` and `repair.py` call the walk where they hard-code these; move code behind the handlers, keep STOP texts and log events.

Tests (`tests/py/test_interpreter_session.py`, new): a version 3 flow with `handoff.after_tickets: 1` hands off after the first ticket (`HANDOFF` line), the template hands off as before; a flow without `plan_repair` refuses the repair command with the STOP above, the template allows it (a short repair session as `tests/py/test_repair*.py` plays); a relay session still hands off after each phase.

The only skip allowed in this ticket is the optional-extra guard, `unittest.skipUnless(find_spec("jsonschema"), ...)` or the same for `mcp`; any other skip, or a skip of another kind, is a floor failure.

## Not in this ticket

- The checks of a repair (`repair-check`) and the add-check/propose flows of 0.50.0: unchanged.
- The tester and the acceptance run: ticket 05.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_interpreter_session.py"` prints `OK`.
- Recordings, the repair and guard tests and the package rules still pass (the checks below print `OK`).
- `bash tests/run.sh` passes (the gate runs it).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_interpreter_session.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_golden.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_block_execution.py"
prints OK
```

## Reference

- spec.md, Design, Edge cases (plan repair mid-ticket; relay)
- `feature_flow/conductor/guards.py` (`handoff`, `before_next`, `after_repair`), `feature_flow/conductor/repair.py`, `feature_flow/conductor/block_repair.py` (read-only), `feature_flow/conductor/settings.py` (`per_session`)

## Answer

