# Run the run-level steps from the program: tester, acceptance run, fix tickets, feature review

Type: task
Status: open
Blocked by: 04, 10
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Builder: backend
Reviewer: security
Acceptance: python3 -m unittest discover -s plans/flow-interpreter/acceptance -p "test_story_[24]_*.py"
Touches: feature_flow/conductor/handlers/run_steps.py (new), feature_flow/conductor/schedulers/serial.py, feature_flow/conductor/schedulers/batch.py, feature_flow/conductor/schedulers/lane.py, feature_flow/conductor/schedulers/end.py, feature_flow/conductor/phases/test.py, feature_flow/conductor/phases/final.py, feature_flow/conductor/checkpoint.py, tests/py/test_interpreter_run.py (new)

The run-level order moves from Python to the program. Today it is spread over `SerialScheduler.pick_ticket` (ticket check, dirty tree, checkpoint due, base guard, `end.tester()`, then the pick) and `EndOfRun.finish` (last checkpoint, `check_acceptance`, `block_runtime.finish`, `Final.hand_out`); `LaneScheduler.next` has its own copy of the tester and the feature review calls.

- `handlers/run_steps.py` (new, `HANDLES` for `tester`, `acceptance_run`, `fix_tickets`, and the feature `review`, plus the run-level `gate` of `base-gate` and the `checkpoint` gates): each wraps the code that exists, moved behind the block (`EndOfRun.tester`/`tests_due`, `check_acceptance`, `acceptance_ticket`, `Final.hand_out`/`fix_ticket`, `checkpoint.run`, `guards.before_ticket(only=("base",))`). Move code, do not rewrite it: behaviour, STOP texts and log events stay.
- The schedulers call `interpreter.walk(c, "run", ctx)` where they call those pieces in sequence today, and take the document's order: for the template the order is exactly today's, so every recording stays equal. `tester` with `after_ticket` is handed out by the ticket loop the first time ticket NN is resolved, before the next ticket's `BUILD`; without it, before the first ticket. `acceptance-run` and `feature-review` run where the document puts them; when a step is absent from the document it is skipped. The tester's rule "each test must fail now" is kept while an open ticket remains and waived when the tester ran after the last ticket (`Test.judge`).
- `BLOCK-STEP <id>` logs only under a version 3 flow, so the golden recordings (no `flow.json`) carry no new event.

Tests (`tests/py/test_interpreter_run.py`, new), as `tests/py/test_golden.py` drives sessions (`Session`, `Repo` from `tests/py/helpers.py`): the same session with `flow.json = mode_flow_v3("feature")` prints the same `next` lines as without one; a flow with `tester.after_ticket: "01"` prints `BUILD ... 01`, then (after 01's review passes) `TEST`, then `BUILD ... 02`; a flow that moves `acceptance-run` before `feature-review` runs it there (log: `ACCEPT-PASS` before `FEATURE-PASS`, `BLOCK-STEP acceptance-run` before `BLOCK-STEP feature-review`); a failing acceptance run writes `NN-acceptance-fixes-1.md` through the `acceptance-fixes` step; no Acceptance command means no `TEST`, no `BLOCK-STEP tester`.

The only skip allowed in this ticket is the optional-extra guard, `unittest.skipUnless(find_spec("jsonschema"), ...)` or the same for `mcp`; any other skip, or a skip of another kind, is a floor failure.

## Not in this ticket

- Per-ticket checks, scouts, consults and reviews: tickets 06 and 07.
- `plan_repair` and `handoff`: ticket 08.
- How lanes run in parallel (worktrees, merge): untouched; only the calls to the tester and feature review change.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_interpreter_run.py"` prints `OK`.
- Every golden recording compares equal and the conductor package rules hold (the checks below print `OK`).
- `bash tests/run.sh` passes (the gate runs it).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_interpreter_run.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_golden.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_interpreter_program.py"
prints OK
```

## Reference

- spec.md, Stories 2 and 4, Design, Edge cases (tester after ticket 1; no Acceptance command)
- `feature_flow/conductor/schedulers/serial.py` (`pick_ticket`), `end.py` (`EndOfRun`), `lane.py` (`next`), `batch.py`, `feature_flow/conductor/phases/test.py`, `feature_flow/conductor/phases/final.py`, `tests/py/test_golden.py` (`test_acceptance`, `test_failing_feature_review`, `test_lanes_acceptance`), `tests/py/golden/` (read-only: never change a recording)

## Answer

