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

