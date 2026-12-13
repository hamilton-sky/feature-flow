# Decisions: agent-contract

## Re-plan lighter (the user's choice, shammai, 2026-12-13)

The feature went over its time budget. The user chose, on a decision card ("Re-plan lighter"), to make tickets 02 to 08 lighter, to save time and tokens:

- Tickets 02, 03, 05, 06 and 07 go from Level 3 to Level 2. Ticket 08 stays Level 1.
- `Sensitive:` in commands.md is narrowed to `scripts/flow-trust.py`, the one trust-critical file. Ticket 04 edits it, so ticket 04 stays Level 3.
- `Gate: batch 3` is added to commands.md: the full gate and one reviewer for each checkpoint of 3 tickets, plus the final feature review.
- Scope, Done when checks, tests, `Floor: allow flow-edit`, Acceptance lines and the bar are unchanged. Ticket 01 (resolved) is unchanged.

Why: save time and tokens on the rest of the build without cutting what the feature promises.

## 03-gate-note-in-review-prompts, asked by the builder, answered by the po

- **Question:** Round 2 says two acceptance tests in `plans/agent-contract/acceptance/test_story_3_a_reviewer_is_told_the_gate_result.py` fail. I re-ran them: the same 2 fail, the other 8 pass. The gate note itself is built and the 8 tests that read it pass. Both failing tests need something spec.md does not say, and I may not change the tests or anything outside `Touches:`. 1. `test_a_commit_after_the_gate_makes_the_note_say_it_did_not_pass_at_this_commit` (spec.md Edge cases, line 103: "Gate passed, then a commit landed before the review (a consult answer)"). It asserts that a `REVIEW: ASK po` then `ANSWER: GIVEN` moves HEAD. In `feature_flow/conductor/phases/ask.py` (about line 225) an ask raised in review (`source == "review"`) appends the answer to `review_notes` in run state and goes back to review.
- **Answer:** Test 1 and test 2 both ask for more than spec.md says. Keep ticket 03 as built and do not touch `phases/ask.py`. The tester changes both tests. - Test 1: the edge case at spec.md line 103 is triggered by "a commit landed before the review". The consult answer is only an example in parentheses. The expected behaviour is that the note compares the gate's commit with the reviewed commit and says it did not pass at this commit. The tester should move HEAD with any commit after the gate and drop the assertion that the consult answer was committed. - Test 2: spec.md line 105 only says the note says it did not pass at this commit. It sets no rule on how lane reviews are driven. The tester should send a `verdict` and then `next <lane>` for each lane review, as `tests/py/test_lanes_drive.py` does, before the final plain `next`. The builder should leave the ticket as built and note that the two remaining failures are the tests' to fix. The product owner ruled the test wrong: leave it failing and finish the rest. The tester changes it once this ticket is resolved.
- **Why:** Spec line 143 says the note is computed from the commit when the prompt is built, and line 47 says a gate at another commit never gives `MET (conductor)`. Neither says a review-time consult answer is committed. Making it a commit would add a rule the spec never states, and the docs say the answer comes back in the review notes. I am sure of this reading, but I did not run the tests. RULING: TEST WRONG Spec.md line 103: "Gate passed, then a commit landed before the review (a consult answer) | the note compares the gate's commit with the reviewed commit and says it did not pass at this commit"
