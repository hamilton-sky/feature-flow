# Make plan repair and the session handoff blocks

Type: task
Status: resolved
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

**Built**: `feature_flow/conductor/handlers/session_steps.py` (new: `("run","handoff")` and `("run","plan_repair")` handlers, and the `after_repair` body moved from `guards.py`); `guards.py` (`SessionHandoff.run`, `after_repair` and `replan_prompt repair` now walk the run scope; new `require_plan_repair`); `repair.py` (`repair_check` calls `require_plan_repair`); `tests/py/test_interpreter_session.py` (new, 13 tests; test-first commit 6fbc8b5).

**Proof**:
- `python3 -m unittest discover -s tests/py -p "test_interpreter_session.py"`: Ran 13 tests, OK (failed 5 + 2 errors before the code).
- `test_golden.py`, `test_conductor_package.py`, `test_block_execution.py`: each prints OK. Also OK: `test_guards`, `test_agent_driven`, `test_resume`, `test_recovery`, `test_settings`, `test_interpreter_ticket`, `test_interpreter_program`, `test_layout`.
- The conductor's import-allow-list grep from `tests/run.sh` prints nothing; the 3.9 parse check passes.
- `bash tests/run.sh`: left to the conductor's gate.

**Decisions**:
- A numeric `after_tickets` is the limit unless `settings.per_session_given` (FLOW_TICKETS_PER_SESSION set by hand, not filled by the profile); then the env wins. An agent-driven run with a number does hand off (the number is an explicit limit).
- The handler also sets `c.per_session` to that number so `schedulers/batch.py` and `workspace.py` read the same limit.
- Stages in `ctx["stage"]`: `handoff` (with `busy`), `repair`, `after_repair`. `plan_repair.on` (stuck/gap) is not enforced; both allow the repair.
- No `plan_repair` step: `replan-prompt repair` and `repair-check` raise `Stop("Block Flow has no plan_repair step")`; `after_repair` does nothing. No `handoff` step: no handoff.

**Shortcuts taken**: `on` is not checked (any state allows the repair); `c.per_session` is mutated by the handler rather than resolved in settings; no end-to-end test with a real approved version 3 flow, the version 3 cases mock `interpreter.program_for`. Upgrade if a flow needs `gap` to differ from `stuck`.

**For later tickets**: guards.py is now 372 lines. `test_guards.Fake` works because its `settings` is a Mock (`per_session_given` truthy, so the env limit wins); a stricter Fake needs `settings.per_session_given`.
