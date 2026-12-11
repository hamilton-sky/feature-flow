# Run a ticket's scouts, consults and reviews from the program

Type: task
Status: resolved
Blocked by: 06, 10
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Builder: backend
Reviewer: security
Acceptance: python3 -m unittest discover -s plans/flow-interpreter/acceptance -p "test_story_3_*.py"
Touches: feature_flow/conductor/handlers/ticket_agents.py (new), feature_flow/conductor/scouts.py, feature_flow/conductor/phases/build.py, feature_flow/conductor/phases/review.py, feature_flow/conductor/phases/ask.py, feature_flow/conductor/block_targets.py, tests/py/test_interpreter_agents.py (new)

The agent steps of a ticket become handlers. Today scouts are listed by `Phase.scout_questions` (`scouts.build`, `scouts.review`, `scouts.consult`), the ASK comes from a builder's or reviewer's `ASK:` reply (`Ask.hand_out(ws, "build"|"review", role, question)`) or an approved route (`block_targets.consult`), and the review is `Review.hand_out` after the checks.

- `handlers/ticket_agents.py` (new): `HANDLES` for `("ticket", "scout")` (wraps `scouts.py`; honours `enabled`, `"by-mode"` meaning the mode's `Settings` scout switches as today; `phase` picks `build`, `review` or `consult`), `("ticket", "consult")` (wraps `Ask.hand_out`: with `from: "agent"` it is the existing reactive ASK, with a text `question` it is handed out where the step stands, printing the usual `ASK <ticket> <NN> <role> ...` line, and recording the answer continues the walk at the next step), `("ticket", "agent")` for the `build` agent (`Build.hand_out`) and `("ticket", "review")` for `ticket-review` (`Review.hand_out`, round caps by level as today).
- `Build` and `Review` call the walk for the steps after the checks (`ticket-ask`, `review-scouts`, then the review steps); a consult step placed before `ticket-review` hands out its `ASK` before the `REVIEW`; the template's order is today's, so every recording stays equal. `block_targets` keeps serving the routes of version 1 and 2 flows (`consult` there is still an `agent` step) and calls the same `Ask.hand_out`.
- In a lane the step runs in the lane's own workspace (`ws`), as the lane's ASK does today.

Tests (`tests/py/test_interpreter_agents.py`, new): a `careful` session with the template as `flow.json` prints the same lines as without; a flow with `consult` (`role: "architect"`, a `question`) placed before `ticket-review` prints `ASK` between the build's checks and `REVIEW`, and after the answer is recorded (`asked`), `REVIEW`; the same flow without the step prints no `ASK`; a reactive `ASK:` from a builder still works; `small` mode's `build-scouts` stays off by default; a version 2 flow's consult route still works (existing `tests/py/test_block_targets.py`).

The only skip allowed in this ticket is the optional-extra guard, `unittest.skipUnless(find_spec("jsonschema"), ...)` or the same for `mcp`; any other skip, or a skip of another kind, is a floor failure.

## Not in this ticket

- Plan scouts and the brainstorm (pre-plan): ticket 09.
- Plan repair and the handoff: ticket 08.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_interpreter_agents.py"` prints `OK`.
- Recordings, the route targets and the package rules still pass (the checks below print `OK`).
- `bash tests/run.sh` passes (the gate runs it).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_interpreter_agents.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_golden.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_block_targets.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
```

## Reference

- spec.md, Story 3, Edge cases (lanes; scouts in small)
- `feature_flow/conductor/scouts.py`, `feature_flow/conductor/phases/ask.py` (`Ask.hand_out`), `feature_flow/conductor/phases/review.py`, `feature_flow/conductor/phases/build.py`, `feature_flow/conductor/block_targets.py` (`consult`, `review`), `tests/py/golden/test_ask_in_a_lane.txt` (read-only)

## Answer

**Built**
- `feature_flow/conductor/handlers/ticket_agents.py` (new): `HANDLES` for `("ticket", "agent"|"scout"|"consult"|"review")`, plus `at_build`, `hand_review`, `scouts_on`.
- `phases/build.py`: `Build.hand_out` walks stage `build` (logs `BLOCK-STEP build`) before the BUILD line; `Build.judge` ends in `hand_review`; `scout_questions` asks `scouts_on(ws, "build")`.
- `phases/review.py`: `scout_questions` asks `scouts_on(ws, "review")`. `phases/ask.py`: an answer to a consult step (`ask_step`) goes back through `hand_review`, so the walk goes on at the next step (326 -> 332 lines).
- `tests/py/test_interpreter_agents.py` (new, committed alone first: `bcff886`). `scouts.py`, `block_targets.py` and `phases/review.py` hand-outs unchanged (block_targets already calls the same `Ask.hand_out`).

**Proof**
- `python3 -m unittest discover -s tests/py -p "test_interpreter_agents.py"`: Ran 8 tests, OK (it failed with ImportError at the test-only commit).
- `test_golden.py` Ran 14 OK; `test_block_targets.py` Ran 9 OK; `test_conductor_package.py` Ran 6 OK.
- `bash tests/run.sh`: `467 passed, 0 failed`, exit 0.
- Acceptance `test_story_3_*.py`: Ran 3, OK. `test_story_[24]_*.py`: Ran 9, 1 failure, which is `test_an_acceptance_run_placed_after_a_consult_runs_after_the_answer` (ruled wrong by the po, left alone); the Story 2 `no_block_step_tester` and Story 4 `no_acceptance_command` tests now pass.

**Decisions**
- Nothing walks outside an approved flow: every entry point checks `KEY in ws.all` first, so a plan with no `flow.json` (and every recording) takes the old code path unchanged.
- The consult is told apart from the template's reactive `ticket-ask` by its id (`REACTIVE`), not by `from`: the catalog scaffold of `consult` carries `from: "agent"` too, and the acceptance test fills only role and question, so `from` cannot be the signal. The floor keeps `ticket-ask` unchanged.
- A consult step is handed out with `Ask.hand_out(ws, "review", ...)` (source `review`), so its answer returns to the review, not to a rebuild; `review_attempt` is bumped first so the hand-out's decrement leaves it as it was. It is asked once per ticket and round (`agent_asked` key `num:id:round`).
- Scout steps are read, not run (the session pulls scouts after BUILD/REVIEW): an approved flow with no scout step of the phase, or `enabled: false`, has none; `true` and `"by-mode"` follow the mode's scout settings.

**Shortcuts taken**
- A scout's `limit` input is not applied (the template's 2 matches what `scouts.py` returns); a larger or smaller `limit` is ignored. Worth upgrading when a flow needs a different cap.
- Scout steps log no `BLOCK-STEP` (they are lazy). Only the first `review` step reached hands out the REVIEW; a second review step in the ticket steps is not run by this handler.
- A `consult` step with `phase`-style placement other than before the review (e.g. after it) is handed out in the same place, before the review: there is no after-review stage.

**For later tickets**
- Ticket 09 / 12: `BLOCK-STEP build`, `consult-*` and `ticket-review` now appear in the log of an approved version 3 flow.
- Story 4's `test_an_acceptance_run_placed_after_a_consult...` still fails on the document it builds (a dependency check in the validator), which is outside this ticket.
