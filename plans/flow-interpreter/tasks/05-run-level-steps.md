# Run the run-level steps from the program: tester, acceptance run, fix tickets, feature review

Type: task
Status: resolved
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

**Built**: `feature_flow/conductor/handlers/run_steps.py` (new: `HANDLES` for run `tester`, `for_each_ticket`, `gate`, `acceptance_run`, `fix_tickets`, `review`); `schedulers/end.py` (`before`, `finish` walk the program; `fix_acceptance` split from `check_acceptance`); `schedulers/serial.py` and `lane.py` call `end.before`; `phases/test.py` (rule "each test must fail now" waived after the last ticket); `phases/final.py` (fix ticket through the step); `tests/py/test_interpreter_run.py` (new, committed first in ac33b93).
Extra file: `feature_flow/conductor/block_routes.py` - `_open` returned a version 2 walk for an admitted version 3 flow, so every version 3 session crashed with `KeyError: 'before_build'` at the first build; it now returns None for it.

**Proof** (run fresh, after the ruling):
- `test_interpreter_run.py`: `Ran 6 tests ... OK`.
- `test_golden.py`: `Ran 14 tests ... OK` (no recording changed); `test_conductor_package.py`: `Ran 6 tests ... OK`; `test_interpreter_program.py`: `Ran 27 tests ... OK`.
- `bash tests/run.sh`: `467 passed, 0 failed` (also left to the conductor's gate).

**Decisions**: the po ruled `test_an_acceptance_run_placed_after_a_consult_runs_after_the_answer` wrong (spec has no run-level consult); no code change for it, the tester rewrites it to place the consult inside the ticket steps. The two acceptance tests that fail only on `BLOCK-STEP build` wait on ticket 07 (the build agent handler).

**Shortcuts taken**: none.

**For later tickets**: ticket 07 logs `BLOCK-STEP build`; Story 2 `test_no_block_step_tester...` and Story 4 `test_no_acceptance_command...` pass once it does. `lacks_gate` keeps the setting-driven base gate and `Gate:` checkpoint running for a mode whose template has no such step.


## Ask: po

Everything this ticket lists is built and proved (the four check commands print OK, `bash tests/run.sh` prints `467 passed, 0 failed`, and 6 of the 9 Story 2 and 4 acceptance tests pass). One acceptance test asks for something spec.md does not say, so I stopped instead of guessing.

The test: `plans/flow-interpreter/acceptance/test_story_4_the_acceptance_run_is_a_block.py`, `test_an_acceptance_run_placed_after_a_consult_runs_after_the_answer`. It appends a `consult` step `consult-po` (scaffold of `blocks get consult --version 3`, role `po`) to `flow["steps"]` with `needs: ["tickets"]`, sets `acceptance-run.needs = ["tickets", "consult-po"]`, and expects `start` to accept it, then an `ASK po` line after the last ticket and before `ACCEPT-PASS`.

What I checked:
- `start` refuses the flow before any run step is reached: `STOP invalid Block Flow at $.steps[9]: Dependency must be a step in the same scope: consult-po` (`block_catalog._graph`). `consult-po` is not listed in `build-approved.inputs.then`, so it has no run-level owner while `acceptance-run` does. The test never adds it to `then`.
- spec.md names the consult only as a ticket step (Story 3, the handler table: `consult` wraps `phases/ask.py`, ticket 07 owns `("ticket", "consult")`). Story 4's bullet says only "(or after a consult)". No spec line says a run-level consult prints `ASK` after the last ticket, who answers it, or which handler runs it; `("run", "consult")` is a no-op default today.

Options: (a) the po rules the test wrong (a flow with a run-level consult is not specified; the tester fixes the test or drops the case); (b) the po rules that a run-level consult is part of Story 4: then the spec needs a line for it (who is asked, where the answer is recorded) and a `("run", "consult")` handler, which is a new ticket or a wider ticket 05, and the test still has to add `consult-po` to `build-approved.then`.

Also for the conductor, not a question: `test_no_block_step_tester_when_the_document_has_no_tester_step` (Story 2) and `test_no_acceptance_command_means_no_block_step_for_the_acceptance_run` (Story 4) both fail only on `any(text.startswith("BLOCK-STEP build"))` ("the log is not empty"). `BLOCK-STEP build` is logged by the build agent handler, which is ticket 07 (open). Their tester and acceptance-run assertions that follow pass here once the build line exists.

What is built, for the rebuild after the ruling (uncommitted work is in the commit that holds this section):
- `handlers/run_steps.py` (new): `HANDLES` for run `tester`, `for_each_ticket` (hands out a tester with `after_ticket` once its ticket is resolved), `gate` (base gate `each`, checkpoint `end`), `acceptance_run`, `fix_tickets` (acceptance, feature-review), `review` (feature review); `lacks_gate` keeps the setting-driven base gate and `Gate:` checkpoint running for a mode whose template has no such step.
- `schedulers/end.py` (`before`, `finish` walk the program; `check_acceptance` split into `fix_acceptance`), `serial.py` and `lane.py` call `end.before`, `phases/test.py` (rule waived after the last ticket), `phases/final.py` (fix ticket through the step).
- Extra file: `feature_flow/conductor/block_routes.py` - `_open` returned a version 2 walk for a version 3 flow (the saved record says version 2), so any version 3 session crashed with `KeyError: 'before_build'` at the first build; it now returns None for an admitted version 3 flow. No ticket 05 test could drive a session without it.

## Consulted (po)

**Question:**

Everything this ticket lists is built and proved (the four check commands print OK, `bash tests/run.sh` prints `467 passed, 0 failed`, and 6 of the 9 Story 2 and 4 acceptance tests pass). One acceptance test asks for something spec.md does not say, so I stopped instead of guessing.

The test: `plans/flow-interpreter/acceptance/test_story_4_the_acceptance_run_is_a_block.py`, `test_an_acceptance_run_placed_after_a_consult_runs_after_the_answer`. It appends a `consult` step `consult-po` (scaffold of `blocks get consult --version 3`, role `po`) to `flow["steps"]` with `needs: ["tickets"]`, sets `acceptance-run.needs = ["tickets", "consult-po"]`, and expects `start` to accept it, then an `ASK po` line after the last ticket and before `ACCEPT-PASS`.

What I checked:
- `start` refuses the flow before any run step is reached: `STOP invalid Block Flow at $.steps[9]: Dependency must be a step in the same scope: consult-po` (`block_catalog._graph`). `consult-po` is not listed in `build-approved.inputs.then`, so it has no run-level owner while `acceptance-run` does. The test never adds it to `then`.
- spec.md names the consult only as a ticket step (Story 3, the handler table: `consult` wraps `phases/ask.py`, ticket 07 owns `("ticket", "consult")`). Story 4's bullet says only "(or after a consult)". No spec line says a run-level consult prints `ASK` after the last ticket, who answers it, or which handler runs it; `("run", "consult")` is a no-op default today.

Options: (a) the po rules the test wrong (a flow with a run-level consult is not specified; the tester fixes the test or drops the case); (b) the po rules that a run-level consult is part of Story 4: then the spec needs a line for it (who is asked, where the answer is recorded) and a `("run", "consult")` handler, which is a new ticket or a wider ticket 05, and the test still has to add `consult-po` to `build-approved.then`.

Also for the conductor, not a question: `test_no_block_step_tester_when_the_document_has_no_tester_step` (Story 2) and `test_no_acceptance_command_means_no_block_step_for_the_acceptance_run` (Story 4) both fail only on `any(text.startswith("BLOCK-STEP build"))` ("the log is not empty"). `BLOCK-STEP build` is logged by the build agent handler, which is ticket 07 (open). Their tester and acceptance-run assertions that follow pass here once the build line exists.

What is built, for the rebuild after the ruling (uncommitted work is in the commit that holds this section):
- `handlers/run_steps.py` (new): `HANDLES` for run `tester`, `for_each_ticket` (hands out a tester with `after_ticket` once its ticket is resolved), `gate` (base gate `each`, checkpoint `end`), `acceptance_run`, `fix_tickets` (acceptance, feature-review), `review` (feature review); `lacks_gate` keeps the setting-driven base gate and `Gate:` checkpoint running for a mode whose template has no such step.
- `schedulers/end.py` (`before`, `finish` walk the program; `check_acceptance` split into `fix_acceptance`), `serial.py` and `lane.py` call `end.before`, `phases/test.py` (rule waived after the last ticket), `phases/final.py` (fix ticket through the step).
- Extra file: `feature_flow/conductor/block_routes.py` - `_open` returned a version 2 walk for a version 3 flow (the saved record says version 2), so any version 3 session crashed with `KeyError: 'before_build'` at the first build; it now returns None for an admitted version 3 flow. No ticket 05 test could drive a session without it.

**Answer:**

The test is wrong, and the code should not change for it. The ruling covers only one test: `test_an_acceptance_run_placed_after_a_consult_runs_after_the_answer` in /home/user/feature-flow-interp/plans/flow-interpreter/acceptance/test_story_4_the_acceptance_run_is_a_block.py. The other tests in Story 2 and Story 4 stay as they are.

spec.md defines a consult only as a ticket step. Nothing in it describes a consult at run level: who is asked, where the answer is recorded, or which handler runs it. No ticket in the plan adds one either. Ticket 07 owns only `("ticket", "consult")`. Adding a run-level consult would add scope the spec does not give, and the PO will not add it through a test.

Read "(or after a consult)" as: the acceptance run comes after a ticket's consult has been answered.

What the tester should change, at the end of the run:
- Place the `po` consult inside the ticket's steps, the way Story 3 does: `add_ticket_step(flow, consult, before="ticket-review")`.
- Leave `acceptance-run.needs` as the template has it (`["tickets"]`), and do not append a top-level step.
- Keep the ordering check: `LINE ASK po*` before `LOG BLOCK-STEP acceptance-run*` before `LOG ACCEPT-PASS*`.

The rewritten test depends on ticket 07's consult handler, so it can only pass in the end-of-run acceptance run.

Builder of ticket 05: make no change for this test and finish the ticket as built.

On the two other tests (Story 2 `test_no_block_step_tester_when_the_document_has_no_tester_step`, Story 4 `test_no_acceptance_command_means_no_block_step_for_the_acceptance_run`), I agree with the builder. The `build` step is a ticket `agent` step, and ticket 07 ("`("ticket", "agent")` for the `build` agent (`Build.hand_out`)") owns it. So `BLOCK-STEP build` is not expected before ticket 07 is built. Those tests are not wrong and need no ruling; they run again in the end-of-run acceptance run.

The product owner ruled the test wrong: leave it failing and finish the rest. The tester changes it once this ticket is resolved.
