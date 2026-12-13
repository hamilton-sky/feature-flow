# Tell every reviewer whether the gate passed at the reviewed commit

Type: task
Status: resolved
Blocked by: 02
Test first: yes
Level: 2
Floor: allow flow-edit
Builder: backend
Acceptance: python3 -m unittest discover -s plans/agent-contract/acceptance -p "test_story_3_*.py" -v
Touches: feature_flow/conductor/buildchecks.py, feature_flow/conductor/schedulers/batch.py, feature_flow/conductor/phases/review.py, feature_flow/conductor/phases/final.py, tests/py/test_gate_note.py, tests/py/test_buildchecks.py, tests/py/golden/

Fix bug B (spec.md, Problem and Story 3). The gate passes the whole Test command, but no note tells the reviewer, so a reviewer fails a "Test command passes" bullet whose gate passed at the same HEAD. This happens to `Check: none` tickets and to ordinary ones.

- `buildchecks.Gate.run`: record in the run state what passed (whole Test or Quick) and at which commit. Clear the record on a failure. The batch gate in `feature_flow/conductor/schedulers/batch.py` (where it calls `checks.gate` before the per-ticket loop) records the same.
- `buildchecks.gate_note(c, sha)`: the one sentence in spec.md, Interfaces "Gate note". It claims a pass only when the record says the whole Test command passed at exactly `sha`.
- `Review.prompt` in `feature_flow/conductor/phases/review.py` adds `gate_note(ws, ws.get("review_sha"))` to the notes of every pass (both parts of a pair). `Final.prompt` in `feature_flow/conductor/phases/final.py` adds it for the review's `review_sha`.
- The note's words must match the rule the review guides already have (`guides/review.md`, `guides/review-single.md`): "If the conductor's notes say a check already passed (its gate, ...), write `MET (conductor)`".
- Re-record the golden runs with `python3 tests/py/test_golden.py --record`. The recording diff must show only the new note (and a new state key, if the record adds one).
- Tests in `tests/py/test_gate_note.py` (new), driving sessions as `tests/py/test_review_pass.py` does:
  - an acceptance-fix ticket with `Check: none` (as `feature_flow/conductor/schedulers/end.py` writes it), whose REVIEW prompt holds the passed note with `MET (conductor)`;
  - an ordinary ticket with a check block, holding the same note;
  - a pair review, with the note in both parts;
  - a commit landing between the gate and the review, giving the not-passed note;
  - `Gate: batch` or a Quick gate, giving the not-passed note for a ticket review;
  - the gate off, giving the off note;
  - the feature review, holding the note for its HEAD.

## Not in this ticket

- The `## Do and don't` section's `MET (conductor)` line: ticket 02.
- Rewording the review guides: they already match. Any wording change belongs to the roles and guides ticket.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_gate_note.py"` prints `OK`.
- The golden runs pass against the new recordings, and the review and checkpoint tests pass (the checks below print `OK`).
- Conductor modules stay under 400 lines (`test_conductor_package.py` prints `OK`).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_gate_note.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_golden*.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_review_pass.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_small_review.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
```

## Reference

- spec.md § Problem (bug B), Story 3, Interfaces (gate note), Decisions (where the gate result reaches the reviewer), Edge cases
- `feature_flow/conductor/buildchecks.py` (`Gate`, `DoneWhen`), `feature_flow/conductor/policy/review.py` (read-only), `feature_flow/conductor/schedulers/end.py` (`acceptance_ticket`, read-only), `feature_flow/conductor/checkpoint.py` (read-only: it runs `Gate(quick=False)`)

## Answer

**Built**
- `feature_flow/conductor/buildchecks.py`: `record_gate(c, ok, quick, sha)` writes run-state key `gate_at` as `full <sha>` or `quick <sha>` (empty on a failure); `Gate.run` calls it; `gate_note(c, sha)` builds the note (passed, did not pass, gate off).
- `feature_flow/conductor/schedulers/batch.py`: `judge_batch` records the batch gate at the home HEAD, and clears the record when the per-ticket rerun fails.
- `feature_flow/conductor/phases/review.py`: `Review.prompt` adds `gate_note(ws, ws.get("review_sha"))` once, to the single, spec, quality and pair notes (both parts of a pair).
- `feature_flow/conductor/phases/final.py`: `Final.prompt` adds `gate_note(ws, ws.all.get("review_sha"))`.
- Tests: new `tests/py/test_gate_note.py` (9 session tests), `tests/py/test_buildchecks.py` (record, clear, note unit test), goldens re-recorded.
- Test-first commit: 022b9c2 (`tests/py/test_gate_note.py` alone, 9 failures).

**Proof**
- `python3 -m unittest discover -s tests/py -p "test_gate_note.py"`: Ran 9 tests, OK.
- `-p "test_golden*.py"`: Ran 19 tests, OK (after `python3 tests/py/test_golden.py --record`). Recording diff: 8 `+gate_at` state keys, 6 passed notes and 1 not-passed note, nothing else.
- `-p "test_review_pass.py"`: 12 OK. `-p "test_small_review.py"`: 10 OK. `-p "test_conductor_package.py"`: 6 OK (buildchecks.py is 368 lines).
- Also run and OK: test_buildchecks (19), test_standard, test_contract_prompts, test_levels, test_quick_gate_mode, test_gate, test_batch_drive, test_checkpoint_drive, test_cwd.

**Decisions**
- The record is one state key, `gate_at = "<full|quick> <sha>"`, so a resume keeps it and a lane stores it as `L<k>.gate_at`. A lane's gate therefore never reaches the feature review, and a lane merge gate records nothing: the feature review says "did not pass" (safe side).
- A checkpoint's full gate (`Gate(quick=False)`) records a pass too, so a level 3 ticket under `Gate: batch` is told the pass (the checkpoint really ran the whole Test command at that HEAD). Only a Quick gate gives the not-passed note for a ticket review.
- The note is computed at prompt time against `review_sha`, so it never claims a pass for another commit.

Extra file: tests/py/test_golden.py - its `SHA` scrub only matched 40-hex shas, but the note holds the 12-hex short sha, so recordings changed on every run; the scrub now also matches `commit <12 hex>`.

**Shortcuts taken**: none.

**For later tickets**
- `gate_at` is a new run-state key (shows in goldens). Ticket 06 or 08 should expect it.
- A session test cannot land a commit between a review hand-out and its prompt (the conductor stops on it), so `test_a_gate_record_of_another_commit_gives_the_not_passed_note` rewrites `gate_at` in the state file, and the unit test in test_buildchecks.py covers another sha.
- Acceptance Story 3 (`python3 -m unittest discover -s plans/agent-contract/acceptance -p "test_story_3_*.py"`) now passes 8 of 10. Two fail for reasons outside this ticket: `test_a_commit_after_the_gate...` expects a REVIEW-ask consult answer to be committed, but `phases/ask.py` commits nothing for a review ask (the head does not move); `test_a_feature_review_after_lane_merges...` gets exit 2 from `next` in the lane sequence before any prompt is built. Both failed before my change too. A human or the tester should check those two tests.


## Review findings (round 1, footprint check)

the build changed paths outside the ticket's `Touches:` line (feature_flow/conductor/buildchecks.py feature_flow/conductor/schedulers/batch.py feature_flow/conductor/phases/review.py feature_flow/conductor/phases/final.py tests/py/test_gate_note.py tests/py/test_buildchecks.py tests/py/golden/): tests/py/test_golden.py. tickets run side by side because their Touches do not overlap, so change only what Touches names. if the ticket cannot be done inside it, say so in the Answer and stop: the plan has to change, not the footprint. one file the ticket truly needs (a test that pins the old behaviour, a generator) may be named in the Answer as `Extra file: <path> - <why>`, when it is the only one

**Review fixes**: the footprint finding named tests/py/test_golden.py. It is the one extra file the ticket needs (the scrub change above); the Answer line is now plain `Extra file:` text so the conductor reads it.

## Review findings (round 2, acceptance tests)

the acceptance tests this ticket's `Acceptance:` line maps to it fail: `python3 -m unittest discover -s plans/agent-contract/acceptance -p "test_story_3_*.py" -v`. the tester wrote them from spec.md, so make them pass; you cannot change them. if one asks for something spec.md does not say, add `## Ask: po` naming the test and the spec line, and stop. the last lines:

test_a_commit_after_the_gate_makes_the_note_say_it_did_not_pass_at_this_commit (test_story_3_a_reviewer_is_told_the_gate_result.GateNote.test_a_commit_after_the_gate_makes_the_note_say_it_did_not_pass_at_this_commit) ... FAIL
test_a_feature_review_after_lane_merges_says_it_did_not_pass_at_this_commit (test_story_3_a_reviewer_is_told_the_gate_result.GateNote.test_a_feature_review_after_lane_merges_says_it_did_not_pass_at_this_commit) ... FAIL
test_a_quick_only_gate_is_not_reported_as_a_pass (test_story_3_a_reviewer_is_told_the_gate_result.GateNote.test_a_quick_only_gate_is_not_reported_as_a_pass) ... ok
test_a_ticket_with_a_check_block_is_told_the_gate_passed (test_story_3_a_reviewer_is_told_the_gate_result.GateNote.test_a_ticket_with_a_check_block_is_told_the_gate_passed) ... ok
test_a_ticket_with_check_none_is_told_the_gate_passed (test_story_3_a_reviewer_is_told_the_gate_result.GateNote.test_a_ticket_with_check_none_is_told_the_gate_passed) ... ok
test_both_parts_of_a_pair_review_carry_the_note (test_story_3_a_reviewer_is_told_the_gate_result.GateNote.test_both_parts_of_a_pair_review_carry_the_note) ... ok
test_each_review_pass_carries_the_note (test_story_3_a_reviewer_is_told_the_gate_result.GateNote.test_each_review_pass_carries_the_note) ... ok
test_the_acceptance_fix_ticket_is_told_the_gate_passed (test_story_3_a_reviewer_is_told_the_gate_result.GateNote.test_the_acceptance_fix_ticket_is_told_the_gate_passed) ... ok
test_the_feature_review_after_a_batch_gate_says_it_passed_at_that_head (test_story_3_a_reviewer_is_told_the_gate_result.GateNote.test_the_feature_review_after_a_batch_gate_says_it_passed_at_that_head) ... ok
test_with_the_gate_off_the_note_says_so (test_story_3_a_reviewer_is_told_the_gate_result.GateNote.test_with_the_gate_off_the_note_says_so) ... ok

======================================================================
FAIL: test_a_commit_after_the_gate_makes_the_note_say_it_did_not_pass_at_this_commit (test_story_3_a_reviewer_is_told_the_gate_result.GateNote.test_a_commit_after_the_gate_makes_the_note_say_it_did_not_pass_at_this_commit)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/home/user/feature-flow/plans/agent-contract/acceptance/test_story_3_a_reviewer_is_told_the_gate_result.py", line 117, in test_a_commit_after_the_gate_makes_the_note_say_it_did_not_pass_at_this_commit
    self.assertNotEqual(self.repo.head(), gate_head, "the consult answer should have been committed")
    ~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
AssertionError: '53d08abd2067de6f6bb43ff5b9459cd5f23fc138' == '53d08abd2067de6f6bb43ff5b9459cd5f23fc138' : the consult answer should have been committed

======================================================================
FAIL: test_a_feature_review_after_lane_merges_says_it_did_not_pass_at_this_commit (test_story_3_a_reviewer_is_told_the_gate_result.GateNote.test_a_feature_review_after_lane_merges_says_it_did_not_pass_at_this_commit)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/home/user/feature-flow/plans/agent-contract/acceptance/test_story_3_a_reviewer_is_told_the_gate_result.py", line 153, in test_a_feature_review_after_lane_merges_says_it_did_not_pass_at_this_commit
    line = self.next()
  File "/home/user/feature-flow/plans/agent-contract/acceptance/acc_support.py", line 104, in next
    self.assertEqual(rc, 0, out)
    ~~~~~~~~~~~~~~~~^^^^^^^^^^^^
AssertionError: 2 != 0 : 

----------------------------------------------------------------------
Ran 10 tests in 18.971s

FAILED (failures=2)

## Ask: po

Round 2 says two acceptance tests in `plans/agent-contract/acceptance/test_story_3_a_reviewer_is_told_the_gate_result.py` fail. I re-ran them: the same 2 fail, the other 8 pass. The gate note itself is built and the 8 tests that read it pass. Both failing tests need something spec.md does not say, and I may not change the tests or anything outside `Touches:`.

1. `test_a_commit_after_the_gate_makes_the_note_say_it_did_not_pass_at_this_commit` (spec.md Edge cases, line 103: "Gate passed, then a commit landed before the review (a consult answer)"). It asserts that a `REVIEW: ASK po` then `ANSWER: GIVEN` moves HEAD. In `feature_flow/conductor/phases/ask.py` (about line 225) an ask raised in review (`source == "review"`) appends the answer to `review_notes` in run state and goes back to review. It commits nothing, so HEAD stays at the gate's commit and the note correctly still says the gate passed at it. Making the answer a commit means changing `ask.py`, which is outside `Touches:`. The spec does not say that a review-time consult answer is committed.
2. `test_a_feature_review_after_lane_merges_says_it_did_not_pass_at_this_commit` (spec.md line 105, "Lane merge gate, then the feature review at a later HEAD"). The test builds two Level 2 tickets in lanes and calls `next` per lane, but never sends a `verdict` for their reviews. The final plain `next` then exits 2 with no output, before any prompt is built. The lane drive in `tests/py/test_lanes_drive.py` sends a verdict and then `next <lane>` for each review.

Options:
- Po rules that a review-time consult answer must be committed. Then a ticket changes `phases/ask.py` (and its tests and goldens). This ticket stays as built.
- Po rules the consult answer need not be committed. Then the tester rewrites test 1 to move HEAD another way, and rewrites test 2 to send the review verdicts.

## Consulted (po)

**Question:**

Round 2 says two acceptance tests in `plans/agent-contract/acceptance/test_story_3_a_reviewer_is_told_the_gate_result.py` fail. I re-ran them: the same 2 fail, the other 8 pass. The gate note itself is built and the 8 tests that read it pass. Both failing tests need something spec.md does not say, and I may not change the tests or anything outside `Touches:`.

1. `test_a_commit_after_the_gate_makes_the_note_say_it_did_not_pass_at_this_commit` (spec.md Edge cases, line 103: "Gate passed, then a commit landed before the review (a consult answer)"). It asserts that a `REVIEW: ASK po` then `ANSWER: GIVEN` moves HEAD. In `feature_flow/conductor/phases/ask.py` (about line 225) an ask raised in review (`source == "review"`) appends the answer to `review_notes` in run state and goes back to review. It commits nothing, so HEAD stays at the gate's commit and the note correctly still says the gate passed at it. Making the answer a commit means changing `ask.py`, which is outside `Touches:`. The spec does not say that a review-time consult answer is committed.
2. `test_a_feature_review_after_lane_merges_says_it_did_not_pass_at_this_commit` (spec.md line 105, "Lane merge gate, then the feature review at a later HEAD"). The test builds two Level 2 tickets in lanes and calls `next` per lane, but never sends a `verdict` for their reviews. The final plain `next` then exits 2 with no output, before any prompt is built. The lane drive in `tests/py/test_lanes_drive.py` sends a verdict and then `next <lane>` for each review.

Options:
- Po rules that a review-time consult answer must be committed. Then a ticket changes `phases/ask.py` (and its tests and goldens). This ticket stays as built.
- Po rules the consult answer need not be committed. Then the tester rewrites test 1 to move HEAD another way, and rewrites test 2 to send the review verdicts.

**Answer:**

Test 1 and test 2 both ask for more than spec.md says. Keep ticket 03 as built and do not touch `phases/ask.py`. The tester changes both tests.
- Test 1: the edge case at spec.md line 103 is triggered by "a commit landed before the review". The consult answer is only an example in parentheses. The expected behaviour is that the note compares the gate's commit with the reviewed commit and says it did not pass at this commit. The tester should move HEAD with any commit after the gate and drop the assertion that the consult answer was committed.
- Test 2: spec.md line 105 only says the note says it did not pass at this commit. It sets no rule on how lane reviews are driven. The tester should send a `verdict` and then `next <lane>` for each lane review, as `tests/py/test_lanes_drive.py` does, before the final plain `next`.
The builder should leave the ticket as built and note that the two remaining failures are the tests' to fix.

The product owner ruled the test wrong: leave it failing and finish the rest. The tester changes it once this ticket is resolved.

## Answer (final, after the po ruling)

Re-proved fresh at HEAD 83f7a13: test_gate_note.py 9 OK; test_golden*.py 19 OK; test_review_pass.py 12 OK; test_small_review.py 10 OK; test_conductor_package.py 6 OK.

**Review fixes**: round 1 (footprint) is covered by the `Extra file: tests/py/test_golden.py - its SHA scrub matched only 40-hex shas, but the gate note holds a 12-hex short sha` line in the Answer above. Round 2 (acceptance): 8 of 10 Story 3 tests pass. The two that fail (`test_a_commit_after_the_gate_makes_the_note_say_it_did_not_pass_at_this_commit` and `test_a_feature_review_after_lane_merges_says_it_did_not_pass_at_this_commit`) were ruled wrong by the po (see Consulted): the tester changes them. I left them and changed nothing for them.
