# Run a ticket's scouts, consults and reviews from the program

Type: task
Status: open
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

