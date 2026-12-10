# Route a ticket to an extra review or a consult

Type: task
Status: resolved
Blocked by: 05
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Builder: backend
Reviewer: security
Acceptance: python3 -m unittest discover -s plans/dynamic-flow/acceptance -p "test_story_2_*.py" -v
Touches: feature_flow/conductor/block_routes.py, feature_flow/conductor/block_targets.py, feature_flow/conductor/phases/review.py, feature_flow/conductor/phases/ask.py, feature_flow/conductor/phases/specialty.py, tests/py/test_block_targets.py

Two more route targets (spec.md § Design, Route targets), both through phases that exist:

- **A `review` step** (`scope: ticket`, optional `specialty`): hand out one more review of the ticket with `Review.hand_out`, so `next` prints the usual `REVIEW <ticket> <NN> <sha>` line. `prompt` for it is the review prompt with the step's specialty applied, as a ticket's `Reviewer:` field applies one today (`feature_flow/conductor/phases/specialty.py`'s `select` and `deliver`), and it names the Block Flow step and its reason. On PASS the route goes on; on FAIL the ticket goes back to build with the findings (the step's `on_fail` is `build`; `stop` stops the run), as a rework round. After the step's `rounds` failures for one ticket, the run stops as at today's round cap.
- **An `agent` step** with `access: read` and a role in `CONSULT_ROLES` (a consult): hand it out with `Ask.hand_out` as an `ASK <role> <ticket> ...` (role `architect`, `designer` or `po`), with the step's `reason` as the question and the source `block`. Its answer is recorded as today's answers are, given to the next build as a note, and its outcome (`given` or `user`) is recorded for the `consult` fact. `ANSWER: USER` goes to the user as today's ASK to the user does.

The targets left in a route after a review or a consult are kept with the ticket's state (only with an active version 2 flow), so the chain goes on when the review passes or the answer is recorded. Put the target runners in `feature_flow/conductor/block_targets.py` (new) so `block_routes.py` stays small; conductor modules stay under 400 lines.

Add `tests/py/test_block_targets.py` (new), driving throwaway repos with `FLOW_TRUSTED=1` and spec.md's example flow: a ticket whose build touches `src/auth/` gets one extra `REVIEW` after its normal reviews pass, and `prompt` names the security specialty's focus (`Trust boundaries`); a ticket that does not touch it passes with no extra review; a FAIL from the extra review sends the ticket back to build; a consult target prints `ASK po <ticket> ...`, its `ANSWER: GIVEN` reply is recorded with outcome `given`, and the next `BUILD` carries the answer.

## Not in this ticket

- `decide` and `ask_human` (the `DECIDE` and `ASK-HUMAN` lines and the `decide` command): the next ticket.
- Showing the routes in the views: the views' ticket.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_block_targets.py" -v` prints `OK`.
- `tests/py/test_golden.py`, `tests/py/test_ask_drive.py` and `tests/py/test_conductor_package.py` pass unchanged (each check below prints `OK`).
- `bash tests/run.sh` passes (the gate runs it).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_block_targets.py" -v
prints OK
$ python3 -m unittest discover -s tests/py -p "test_golden.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_ask_drive.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
```

## Reference

- spec.md § Stories (Story 2), § Design (Route targets), § Decisions (The consult's question), § Edge cases (an extra review FAILs, a consult's role answers `ANSWER: USER`)
- `feature_flow/conductor/phases/review.py` (`Review.hand_out`, `Review.judge`, `take_verdict`), `feature_flow/conductor/phases/ask.py` (`Ask.hand_out`, `record_answer`, `ask_user`), `feature_flow/conductor/phases/specialty.py`, `feature_flow/plan/specialties.py` (`BUILTIN_SPECIALTIES`)

## Answer

**Built**
- `feature_flow/conductor/block_targets.py` (new): the `review` and consult (`agent`) targets, the parked rest of a route (`block_todo`), the extra review's state (`block_extra`), and per ticket outcomes (`block_done`: `"<ticket>:<step>"` to `{outcome, round, fails}`).
- `feature_flow/conductor/block_routes.py`: the walk now runs a queue of (step, target) items instead of recursing, so a target that hands out a REVIEW or an ASK leaves the rest of the route in the queue; `resume(ws)` runs it when the review passes or the answer is recorded. `review`/`agent` targets dispatch to `block_targets`.
- `phases/review.py`: an extra review's PASS/FAIL goes to `block_targets.reviewed`; the prompt gets the step's note.
- `phases/ask.py`: source `block` (no attempt used, ticket reopened for a user answer, recorded as a `build` consultation), outcome recorded, `block_routes.resume` before the next BUILD.
- `phases/specialty.py`: `named(...)` reads a named reviewer specialty from the approved registry; `select` uses it while an extra review is out.
- `tests/py/test_block_targets.py` (new, 7 tests).
Extra file: tests/py/test_block_routes.py - its `test_a_target_that_needs_a_later_phase_stops` pinned the old "target extra-review is not supported yet" text for a review hung at `after_build`; it now pins the new stop for a review off `after_review`.

**Proof**
- `python3 -m unittest discover -s tests/py -p "test_block_targets.py" -v`: Ran 7 tests, OK. It failed first (6 failures, "not supported yet") in the test-only commit.
- `test_golden.py` (14 tests), `test_ask_drive.py` (11), `test_conductor_package.py` (6): each OK, unchanged. Also OK: test_layout, test_block_routes, test_specialty_dispatch, test_review_pass, test_small_review, test_block_execution, test_block_admission_v2, and the acceptance `test_story_2_*` (4 tests).
- `bash tests/run.sh`: left to the conductor's gate.

**Decisions**
- A review target runs only at `after_review` (a review at `after_build` would need the rest of `Build.judge`, not in Touches); a consult only at `after_build` and `after_review` (`before_build` ignores a hand-out and `on_fail` is followed by the caller's own `send_back`). Elsewhere the run stops with a message naming the boundaries. Ticket 07's `decide` option `ask-po` at `on_fail` will need `Build`/`on_fail` changes.
- A consult is not asked again in the round it was answered (the rebuilt ticket meets `after_build` again).
- Outcomes live in the ticket state, not in `routes`: evidence validation only allows kinds `when`, `decide`, `ask_human` and `block_evidence.py` is outside Touches. The consultation record is stored as from `build` for the same reason (`infra/consultations.py` allows only build/review).
- A FAIL counts per step: more than `rounds` fails (by-level: the level's round cap) stops the run; `on_fail: stop` stops at once; any other `on_fail` sends back.

**Shortcuts taken**
- `reviewers: 2` still hands out one review (a pair would need the pair verdict path tested). Upgrade when a flow needs two extra reviewers.
- An `ANSWER: USER` consult drops the rest of its route.
- `block_facts.measure` still returns empty `reviews`/`consults`; the outcomes are in `block_done` but the `review` and `consult` conditions are not wired (needs `block_facts.py`).
- New test file is not in `tests/py/timings.json` (outside Touches).

**Review fixes**
- Footprint check: the `Extra file:` line was written as a bullet (`- Extra file: ...`), so the check, which matches `^Extra file:` at line start, did not see it. It now starts the line (see above). No code changed.

**For later tickets**
- 07: wire `reviews`/`consults` facts from `block_done` in `block_facts.py` if wanted; reuse `block_routes.run`/`resume` and `block_targets.park` for `decide`/`ask_human` handoffs. Views ticket: `block_done` is the only record of review/consult outcomes; the log has `BLOCK-ROUTE <step> <outcome> script`.

## Review findings (round 1, footprint check)

the build changed paths outside the ticket's `Touches:` line (feature_flow/conductor/block_routes.py feature_flow/conductor/block_targets.py feature_flow/conductor/phases/review.py feature_flow/conductor/phases/ask.py feature_flow/conductor/phases/specialty.py tests/py/test_block_targets.py): tests/py/test_block_routes.py. tickets run side by side because their Touches do not overlap, so change only what Touches names. if the ticket cannot be done inside it, say so in the Answer and stop: the plan has to change, not the footprint. one file the ticket truly needs (a test that pins the old behaviour, a generator) may be named in the Answer as `Extra file: <path> - <why>`, when it is the only one
