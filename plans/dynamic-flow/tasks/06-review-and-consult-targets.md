# Route a ticket to an extra review or a consult

Type: task
Status: open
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

