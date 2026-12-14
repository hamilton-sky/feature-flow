# Review each story at the depth the plan sets, and send a failed review back to a named ticket

Type: task
Status: resolved
Blocked by: 05
Test first: yes
Level: 3
Story: story-builds
Floor: allow flow-edit
Builder: backend
Acceptance: python3 -m unittest discover -s plans/stories/acceptance -p "test_story_[37]_*.py" -v
Touches: feature_flow/conductor/phases/final.py, feature_flow/conductor/phases/review.py, feature_flow/conductor/checkpoint.py, feature_flow/conductor/stories.py, feature_flow/conductor/prompts.py, feature_flow/conductor/schedulers/serial.py, tests/py/test_story_review.py, tests/py/test_phases.py, tests/py/test_contract_prompts.py, tests/py/golden/

The story's end (built in the previous ticket) hands out the feature review of the deferred tickets. Make that review the story's own, at the depth the plan names (spec.md, Story 3, Decisions on lightest, a failed review and strict). Read `Final` in `feature_flow/conductor/phases/final.py` and `record_verdict` in `feature_flow/conductor/phases/review.py` first.

- Scope. When a story's checkpoint passes, keep `story_review = "<name> <depth>"` in the run state. `Final` uses `stories`' members of that story instead of every deferred ticket for the review base (`Final.feature_base`), the ticket list in its prompt, the specialty choices and what a pass removes from `deferred`. Other deferred tickets (a `none` story's, a ticket outside any story) stay deferred. Without `story_review` `Final` behaves as it does today.
- Depth, at the point `serial.pick_ticket` hands the review out after a passed checkpoint:
  - `none`: no review is handed out; log `STORY-DONE <name> none`; the story's tickets stay in `deferred`, so the end-of-run checkpoint and the final feature review still cover them; the next ticket is picked. A closed story is not due again (keep the closed names in the run state; `due_story` skips them).
  - `light`: one reviewer, the `REVIEW <plan> all <base>` line as today.
  - `lightest`: as `light`, and the prompt's conductor notes say: this is a diff-only review, run no command, not the Done when commands and not the Test command, the conductor already ran them.
  - `strict`: two reviewers side by side, as a ticket's pair review is: the line ends ` pair`, the prompt holds two prompts split by `SECOND` (`feature_flow/conductor/replies.py`): one does the quality review (the guide's checks 2 and 3) and probes the combined diff as a hostile caller, the other does the spec checks (1 and 4). `record_verdict(final=True)` reads a file holding both replies when the pending review is a pair and keeps the worse, as it does for a ticket pair.
- A pass: remove the story's tickets from `deferred`, clear the story's review state, log `STORY-DONE <name> <depth>`, and pick the next ticket. Minor findings go to `followups.md` as a feature review's do.
- A fail: reopen one ticket with `checkpoint.reopen`: the one the first blocker or major finding names (`(ticket NN)` at the end of the finding line, as the guide's output format has it), else the story's last ticket. Log `STORY-FAIL <name>` against it. No fix ticket is written. The report is the findings. The rounds are the checkpoint's (`checkpoint_round` against `max_rounds`), counted per story. The reopened ticket is built alone, passes the cheap checks, and the story's full run and review happen again.
- `guides/review-feature.md` and the other guides are unchanged: the depth is said in the conductor's notes in the prompt (`Final.prompt` and `feature_review` in `feature_flow/conductor/prompts.py`).
- Size: the size test (`tests/py/test_conductor_package.py`) fails a conductor module at 400 lines; `prompts.py` is 354, `checkpoint.py` 170, `final.py` 207. Story-depth logic and prompt text go in `feature_flow/conductor/stories.py` (new in the earlier story ticket, 300 lines at most); `prompts.py` gets at most 20 added lines. The size test's limits are not changed.
- Tests in `tests/py/test_story_review.py` (new), in the style of `tests/py/test_checkpoint_drive.py`: `strict` gives a `pair` line and two prompts, and a pair file with one FAIL fails the story; `light` gives one reviewer; `lightest` gives one reviewer whose prompt says diff only; `none` gives no `REVIEW` for the story, the next story's `BUILD` follows, `STORY-DONE <name> none` is logged and the final feature review at the end names the story's tickets; a failed review reopens the ticket its finding names (and the last ticket when none is named) and the story's `GATE-FULL` and review run again; a failed review writes no feature-review fix ticket; the round limit stops the run; a pass logs `STORY-DONE <name> <depth>`, and `feature-flow eval` counts it as a story (the eval totals from the earlier ticket). Existing final-review tests stay unchanged and green.

## Not in this ticket

- The story's build, quick checks and full run: ticket 05.
- Changing what the final feature review checks (the brief puts it out of scope), or the guides' text.
- A depth the orchestrator changes mid-run (feature 4).

## Done when

- `python3 -m unittest discover -s tests/py -p "test_story_review.py"` prints `OK`.
- `python3 -m unittest discover -s tests/py -p "test_story_drive.py"` prints `OK` (the build side is unchanged).
- The final feature review is unchanged: `python3 -m unittest discover -s tests/py -p "test_checkpoint_drive.py"`, `python3 -m unittest discover -s tests/py -p "test_fast_drive.py"` and `python3 -m unittest discover -s tests/py -p "test_golden.py"` print `OK`.
- `python3 -m unittest discover -s tests/py -p "test_evaluate.py"` prints `OK`.

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_story_review.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_story_drive.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_checkpoint_drive.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_fast_drive.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_golden.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_evaluate.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_schedulers.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_review_pass.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_golden_flow.py"
prints OK
```

## Reference

- spec.md § Story 3, Story 7, Design, Decisions
- `feature_flow/conductor/phases/final.py` (`hand_out`, `judge`, `prompt`, `feature_base`), `feature_flow/conductor/phases/review.py` (`record_verdict`, `pair_verdict`, `Review.prompt`), `feature_flow/conductor/checkpoint.py` (`run`, `reopen`), `feature_flow/conductor/schedulers/serial.py` (`pick_ticket`), `guides/review-feature.md` (read-only), `tests/py/test_checkpoint_drive.py`

## Answer

- **Built**: `feature_flow/conductor/stories.py` (closed stories skipped by `due_story`; `begin_review`, `review_items`, `notes`, `record_pass`, `passed`, `failed`), `phases/final.py` (base, ticket list, prompt, pair line and pass/fail use the story), `phases/review.py` (`record_verdict(final=True)` reads a pair file for a strict story), `schedulers/serial.py` (`none` story: no review, next ticket), `tests/py/test_story_review.py` (new, 11 tests, test-only commit first).
- **Proof**: ran fresh, each printed OK: test_story_review (11 tests), test_story_drive, test_checkpoint_drive, test_fast_drive, test_golden, test_evaluate, test_conductor_package, test_schedulers, test_review_pass, test_golden_flow, test_phases, test_contract_prompts, test_lint_conductor_text. Acceptance `test_story_[37]_*.py`: 13 tests OK. `tests/stdlib_imports.py`: stdlib only. The whole Test command: left to the conductor's gate.
- **Decisions**: state keys `story_review` ("name depth"), `stories_closed`, `story_logged`. The depth notes are in stories.py, so `prompts.py` is unchanged. `STORY-DONE` is logged when the pass verdict is recorded (the acceptance test reads the log right after `verdict`), once per story via `story_logged`. The round count is `checkpoint_round`, cleared when a story passes or closes, so it is per story. A story fail calls `checkpoint.reopen`, so it logs `CHECKPOINT-FAIL` and `STORY-FAIL`.
- **Shortcuts taken**: STORY-DONE is logged at verdict time, so a reviewer who edits files after a pass verdict (the retry path) leaves a logged STORY-DONE that a later fail does not retract. Worth fixing if the eval count must be exact in that case. `strict` pair is also not labelled `pair_` in specialty.judged (take_verdict labels pairs only for tickets).
- **For later tickets**: ticket 07 docs can say the story review state is `story_review` in the run state. Lanes and relay stay stopped with stories, so lane.py was not changed.


## Review findings (round 1, pair review)

Reviewed 01936f6 (the ticket's last commit, END = HEAD, nothing later skipped). Read the ticket at ef4dc7a without its Answer, the diff of code and tests, and the touched modules. Level 3 probe: inputs touched were the reviewer reply file (verdict, findings text, `(ticket NN)` token), the `story_review` / `stories_closed` / `story_logged` run-state keys, the story depth from the plan, and the pending `pair` flag. A `(ticket NN)` naming a ticket outside the story is ignored and falls back to the last ticket. A minor finding cannot pick the target. A pair reply file is parsed per reviewer and the worse wins. Sizes are within limits (stories.py 202, final.py 221, prompts.py untouched).

QUALITY
1. major feature_flow/conductor/stories.py (`record_pass`, called from `record_verdict` in feature_flow/conductor/phases/review.py): STORY-DONE is logged when the verdict is recorded, before `Final.judge` accepts it. `judge` can still discard the pass (`undo_edit` finds the reviewer changed files, then `hand_out(retry=True)`), and a re-run of `verdict` can overwrite it with a fail. The log then holds STORY-DONE followed by STORY-FAIL for the same story, and `feature-flow eval` (feature_flow/commands/eval_counts.py counts STORY-DONE) over-counts stories. `failed()` also leaves `story_logged` set, so when the story later really passes, STORY-DONE is suppressed and the story is not counted at all. Log STORY-DONE in `stories.passed` (judge time), and clear `story_logged` in `failed` and `_leave` if the early log stays. If the early log is kept only for acceptance tests that read the log right after `verdict`, say so in the ticket and change those tests instead. (no rule)
2. minor tests/py/test_story_review.py: no test covers a recorded pass that `judge` then rejects, which is how finding 1 got through. Add one. (no rule)
3. minor feature_flow/conductor/stories.py (`failed`): `_leave(ws)` clears state in memory before `checkpoint.reopen` can raise Stop at the round limit, and `ws.save()` is not called first. This is harmless today because a resumed run re-judges and stops again, but it is fragile. Reopen first, then clear. (no rule)

STATUS: fail
EVIDENCE: ran `python3 -m unittest discover -s tests/py -p "<name>.py"` for test_story_review (11 tests OK), test_conductor_package (6 OK), test_story_drive (10 OK), test_checkpoint_drive (12 OK) and test_evaluate (19 OK); `git status --short` is clean. I did not re-run test_fast_drive, test_golden, test_schedulers, test_review_pass or test_golden_flow; the conductor gate's passing run of bash tests/run.sh at 01936f6 covers them (MET (conductor)). `grep` shows eval_counts.py counts "STORY-DONE" events.
REVIEW: FAIL

=== SECOND REVIEWER ===
SPEC
- `python3 -m unittest discover -s tests/py -p "test_story_review.py"` prints `OK`: MET (conductor). I also re-ran it and it printed "Ran 11 tests ... OK".
- `python3 -m unittest discover -s tests/py -p "test_story_drive.py"` prints `OK`: MET (conductor). I also re-ran it and it printed "Ran 10 tests ... OK".
- The final feature review is unchanged, shown by `test_checkpoint_drive.py`, `test_fast_drive.py` and `test_golden.py` printing `OK`: MET (conductor), from the conductor's gate (the whole `bash tests/run.sh` passed at 01936f6) and its check block. I did not re-run these.
- `python3 -m unittest discover -s tests/py -p "test_evaluate.py"` prints `OK`: MET (conductor). I also re-ran it and it printed "Ran 19 tests ... OK".
- scope: OK. Every changed file in `ef4dc7a..01936f6` is listed under Touches or is the ticket's own bookkeeping (`plans/stories/map.md`, `plans/stories/learnings.md` and the ticket). `prompts.py` and `checkpoint.py` are untouched. `stories.py` is 202 lines, under the 300 limit, and the other modules are under 400.
- test first: OK. Commit 58b653b adds `tests/py/test_story_review.py` alone, and the conductor saw it fail before the code. The tests cover the pair line and two prompts, a pair file with one FAIL, light, lightest and none, the reopened named ticket and the last-ticket fallback, no fix ticket, GATE-FULL running again, the round limit, and a pass that logs `STORY-DONE`.

Findings
- Minor: the new tests never run `feature-flow eval` on a story run, which the ticket's test list asks for ("`feature-flow eval` counts it as a story"). Only the logged `STORY-DONE` events are asserted. The acceptance test and `test_evaluate.py` cover the eval side and pass, so I did not fail on this. (no rule)
- The review ran `ef4dc7a..01936f6`, which is HEAD, so no later commits were left out. The ticket's `Status` changed from open to resolved. I did not read the Answer. The working tree is clean.

LEVEL: 3

STATUS: done
EVIDENCE: ran `python3 -m unittest discover -s tests/py -p "test_story_review.py"`, which printed "Ran 11 tests in 42.284s OK". `test_story_drive.py` printed "Ran 10 tests OK" and `test_evaluate.py` printed "Ran 19 tests OK". `git status --short` printed nothing.
REVIEW: PASS


## Ask: po

Review finding 1 (major): STORY-DONE is logged when the pass verdict is recorded, so a pass that `judge` later discards (reviewer edited files, retry) or a verdict re-run that becomes a fail leaves STORY-DONE followed by STORY-FAIL, and `feature-flow eval` over-counts. The right fix is to log STORY-DONE in `stories.passed` (judge time, at the next `next`). The acceptance test `plans/stories/acceptance/test_story_3_...py::test_a_passed_story_logs_story_done_with_its_depth` reads the log right after `verdict` and before `next`, and I cannot edit acceptance tests.

What I did: finding 3 (reopen first, then clear state) and clearing `story_logged` in `failed`, so a story that fails and later passes is logged again. test_story_review, test_story_drive, test_checkpoint_drive, test_conductor_package print OK.

Options: (a) the po rules the acceptance test wrong and lets it read the log after `next` (then I move the log to `passed` and add the finding-2 test); (b) keep the early log and accept that eval may count a discarded pass (the po says the count is of recorded passes); (c) eval counts STORY-DONE minus a later STORY-FAIL of the same story (touches eval_counts.py, outside this ticket's Touches).

## Consulted (po)

**Question:**

Review finding 1 (major): STORY-DONE is logged when the pass verdict is recorded, so a pass that `judge` later discards (reviewer edited files, retry) or a verdict re-run that becomes a fail leaves STORY-DONE followed by STORY-FAIL, and `feature-flow eval` over-counts. The right fix is to log STORY-DONE in `stories.passed` (judge time, at the next `next`). The acceptance test `plans/stories/acceptance/test_story_3_...py::test_a_passed_story_logs_story_done_with_its_depth` reads the log right after `verdict` and before `next`, and I cannot edit acceptance tests.

What I did: finding 3 (reopen first, then clear state) and clearing `story_logged` in `failed`, so a story that fails and later passes is logged again. test_story_review, test_story_drive, test_checkpoint_drive, test_conductor_package print OK.

Options: (a) the po rules the acceptance test wrong and lets it read the log after `next` (then I move the log to `passed` and add the finding-2 test); (b) keep the early log and accept that eval may count a discarded pass (the po says the count is of recorded passes); (c) eval counts STORY-DONE minus a later STORY-FAIL of the same story (touches eval_counts.py, outside this ticket's Touches).

**Answer:**

Option (a). The acceptance test is wrong to read the log before `next`.

- Log `STORY-DONE` in `stories.passed`, at judge time, and keep your finding 3 and `story_logged` changes.
- Add the finding-2 test.
- Do not edit the acceptance test. Leave `test_a_passed_story_logs_story_done_with_its_depth` failing and note it as a disputed test. The tester changes it to read the log after `next`, as in the earlier rulings in `decisions.md`.
- Do not choose (b) or (c). (b) keeps a known over-count, and (c) changes `eval_counts.py`, which is outside this ticket's Touches.

spec.md line 55: "A passed story logs `STORY-DONE <name> <depth>`." The spec's happy path (line 107) says: "A pass logs `STORY-DONE` and the next story starts."

The product owner ruled the test wrong: leave it failing and finish the rest. The tester changes it once this ticket is resolved.

## Answer (round 2, after review findings and the po's ruling)

- **Built**: `feature_flow/conductor/stories.py` (`record_pass` removed; `passed` logs `STORY-DONE <name> <depth>` at judge time; `failed` reopens first, then clears state and `story_logged`), `feature_flow/conductor/phases/review.py` (the `record_pass` call in `record_verdict` removed), `tests/py/test_story_review.py` (new test `test_a_recorded_pass_that_judge_rejects_leaves_no_story_done`, seen failing first for the right reason: STORY-DONE was in the log after an EDIT-UNDONE retry).
- **Proof**: ran fresh, each printed OK: test_story_review (12 tests), test_story_drive (10), test_checkpoint_drive (12), test_fast_drive (14), test_golden (14), test_evaluate (19), test_conductor_package (6), test_schedulers (13), test_review_pass (12), test_golden_flow (5), test_phases (8), test_contract_prompts (9). Acceptance `test_story_[37]_*.py`: 13 tests, 1 failure, the disputed one below. The whole Test command: left to the conductor's gate.
- **Review fixes**: 1 (major): STORY-DONE is now logged in `stories.passed`, so a pass `judge` discards or a verdict that becomes a fail leaves none. 2 (minor): test added. 3 (minor): `failed` reopens before it clears state (done in the earlier round, kept).
- **Disputed test**: `test_a_passed_story_logs_story_done_with_its_depth` in plans/stories/acceptance reads the log right after `verdict` and before `next`; the po ruled it TEST WRONG (decisions.md). Left failing and unedited, for the tester.
- **Shortcuts taken**: `story_logged` is now only cleared, never set (kept as the po asked); remove it when convenient.
- **For later tickets**: STORY-DONE appears only after `next`, not after `verdict`.
