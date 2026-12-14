# Let a level 3 ticket stay in its story's build, with a strict story review and a checklist

Type: task
Status: resolved
Blocked by: —
Test first: yes
Level: 3
Story: level-3-stories
Floor: allow flow-edit
Builder: backend
Acceptance: python3 -m unittest discover -s plans/orchestrator-depth/acceptance -p "test_story_1_*.py" -v
Touches: feature_flow/conductor/storylevel.py, feature_flow/conductor/stories.py, feature_flow/conductor/schedulers/batch.py, feature_flow/conductor/phases/build.py, feature_flow/conductor/policy/review.py, tests/py/test_story_drive.py, tests/py/test_story_review.py, tests/py/test_policy.py, feature_flow/conductor/checkpoint.py, feature_flow/conductor/repair.py, feature_flow/plan/tickets.py, guides/build.md, tests/py/test_prompts.py, tests/py/test_recovery.py

Today a level 3 ticket is built alone, in three places. This ticket takes each out, for tickets that belong to a story (spec.md, Story 1 and Decisions).

- **`stories.rest`** in `feature_flow/conductor/stories.py`: drop the two `level_of(...) >= 3` exclusions (the first ticket's and each later one's). Keep the `alone` exclusion and the blocked-by rule. Its `level_of` argument stays only if something still needs it (otherwise remove it and the lambda in `BatchScheduler.story_for`).
- **`BatchScheduler.judge_batch`** in `feature_flow/conductor/schedulers/batch.py`: the failure `a batch cannot defer its review, so build it alone` for `c.measure_level() >= 3` applies only to a ticket that is in no story (a fast-mode batch). A story ticket that measures level 3 is recorded for its story (see the checklist below) and passes the per-ticket checks as any other.
- **`Build.judge`** in `feature_flow/conductor/phases/build.py` and **`policy.review.after_checks`**: a level 3 ticket that is in a story (`stories.of(...)` is not None) and is built alone (the last open ticket of its story) defers its review like a level 2 ticket, and does not run its own full gate and Done when (the `ws.checkpointing() and level >= 3` branch): the story's end runs them. A level 3 ticket in no story keeps both. Give `after_checks` a keyword (for example `story=False`) rather than reading state in the pure function.
- **The story's depth and checklist** in `stories.begin_review`, `stories.notes` and `stories.pair`: a story's level is the highest level of its tickets (declared: `Level: 3`, `Review: full`, `Type: convert` through `policy.levels.declared`; measured: a `Sensitive:` path in a ticket's diff, recorded in a run-state key when `judge_batch` or `Build.judge` measures it). When the story has a level 3 ticket, `story_review` takes depth `strict` if the planned depth is `light` or `lightest` (a planned `none` stays `none`, the final review is its review; the floor is spec.md's Story 4), and `stories.notes` adds to both reviewers of the pair one checklist line per level 3 ticket: its number, why it is level 3 (the reason `levelcalc.base_level` or `policy.levels.describe` already words), and the instruction to probe it as a hostile caller, as the review guide says for level 3. It logs `STORY-LEVEL3 <story> <numbers>` once when the review starts.
- Tests, each failing first. `tests/py/test_story_drive.py`: replace `test_a_level_3_ticket_of_a_story_is_built_alone` by one where a 3 ticket story with a middle `Level: 3` ticket is one `BUILD` whose prompt lists all three, with `STORY-BUILD s1 3` and no `REVIEW` before the story's end; update `open_tickets_of` (it skips `Level: 3`); add a level 3 ticket outside any story that is still built alone. `tests/py/test_story_review.py`: a story planned `light` with a level 3 ticket is reviewed as a pair, and the prompt names the ticket and its reason; a planned `strict` one the same; a `Sensitive:`-measured one too. `tests/py/test_policy.py`: `after_checks` with the new keyword defers at level 3.

`stories.py` is 195 lines and `batch.py` 227: stay under 400 (`test_conductor_package.py`); put anything long in a new module `feature_flow/conductor/storylevel.py`.

## Not in this ticket

- The `depth` command and the floor that keeps a level 3 story at `light` or above after a change: ticket 04 (this ticket only sets `strict` at the review's start).
- The handoff note and a fresh builder's prompt: ticket 02. Rebuilding from the failing ticket: ticket 03.
- Parallel lanes for stories (still refused).

## Done when

- `test_story_drive.py` and `test_story_review.py` and `test_policy.py` print `OK`, and the first holds a test where a story with a level 3 ticket is one `BUILD` with `STORY-BUILD s1 3` in the log.
- The review of a story planned `light` that holds a level 3 ticket is a pair (the `REVIEW` line ends `pair`), and each prompt names the level 3 ticket and why.
- A level 3 ticket outside a story is still built alone with its own review.
- `test_conductor_package.py` and `test_batch_drive.py` print `OK`.

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_story_drive.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_story_review.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_policy.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_batch_drive.py"
prints OK
```

## Reference

- spec.md § Story 1, Design, Decisions (level 3 story, level 3 alone)
- `feature_flow/conductor/stories.py` (`rest`, `begin_review`, `notes`), `feature_flow/conductor/schedulers/batch.py` (`story_for`, `judge_batch`), `feature_flow/conductor/phases/build.py` (`judge`), `feature_flow/conductor/policy/review.py` (`after_checks`), `feature_flow/conductor/levelcalc.py`, `tests/py/test_story_drive.py` (`setup`, `finish`, `drive`)

## Answer

**Built**: `feature_flow/conductor/storylevel.py` (new: records a story's level 3 tickets in run-state key `story_level3` as JSON {number: reason}, words the checklist line); `stories.py` (`rest` lost `level_of` and both level 3 exclusions, `begin_review` raises `light`/`lightest` to `strict` when the story holds a level 3 ticket and logs `STORY-LEVEL3 <story> <numbers>`, `notes` adds one checklist line per level 3 ticket to both reviewers); `schedulers/batch.py` (`story_for` call, `judge_batch` fails a level 3 ticket only when it is in no story, else records it); `phases/build.py` (`judge`: a level 3 story ticket is recorded, skips its own full gate and Done when, and defers); `policy/review.py` (`after_checks(..., story=False)` defers at level 3 when story is True). Tests: `test_story_drive.py` (the old "built alone" test replaced, `open_tickets_of` no longer skips `Level: 3`, a level 3 ticket outside a story is still built alone, and the fixture no longer adds its own `Touches:` when a ticket gives one), `test_story_review.py` (light and strict pair with the ticket and reason named, a `Sensitive:` diff, a `none` story stays `none`), `test_policy.py` (`story=True` defers at level 3).

**Proof**: ran fresh, after the last edit: `test_story_drive.py` Ran 11 OK; `test_story_review.py` Ran 16 OK; `test_policy.py` Ran 10 OK; `test_conductor_package.py` Ran 6 OK; `test_batch_drive.py` Ran 6 OK. Smoke (Python 3.9 parse) printed nothing and exit 0. `stories.py` is 207 lines, `batch.py` 231, `storylevel.py` 41. The failing-first commit is `test(orchestrator-depth): 01 failing test` (it failed: 1, 4 and 1 tests). Last Done when bullet (whole Test command): none asked; left to the conductor's gate.

**Decisions**: the reason of a declared `Level: 3` is worded by `storylevel.reason` as "the ticket declares Level: 3", since `levels.describe` words no reason for it; the other reasons are `levels.describe`'s own text after "raised because ". A story ticket is "in a story" by `stories.of(...)` on the plan. `none` stays `none` (begin_review returns before the raise). The pair/notes functions needed no change beyond `notes`.

**Shortcuts taken**: the recorded entry is never cleared when a story passes or fails (it is overwritten when the ticket is judged again); a ticket whose level 3 came from a run before this change is not on the checklist. It matters only if a story is resumed across the upgrade.

**Review fixes**: none (no findings).

**For later tickets**: ticket 04 reads the story's level from `story_level3` (`storylevel.of_story(c, numbers)`) for its floor. Two of the 12 acceptance tests in `test_story_1_*.py` still fail, and I could not change them: `test_a_level_3_ticket_outside_any_story_is_built_alone_with_its_own_review` calls `flow next` once and then `drive()`, which calls `next` again before ticket 01 is built, so the run STOPs at the floor guard on 01 whatever the code does (shown by calling `next` twice at once); `test_the_checklist_names_a_ticket_with_a_sensitive_path` only lists `src/auth/x.txt` in `Touches:` and never writes it, so no `Sensitive:` path is in the diff and the ticket's own rule ("a `Sensitive:` path in a ticket's diff") cannot make it level 3. A human or the tester should decide whether to fix those two tests or to count a `Sensitive:` path in `Touches:` as level 3.

**Ruling (po)**: both disputed acceptance tests (`test_a_level_3_ticket_outside_any_story_is_built_alone_with_its_own_review` and `test_the_checklist_names_a_ticket_with_a_sensitive_path`) are TEST WRONG. The two failing tests are referred to the tester, who fixes them; no code change, and I did not edit them. Level 3 still comes from the diff.


**Footprint review finding (round 1)**: the paths it lists (checkpoint.py, repair.py, plan/tickets.py, guides/build.md, test_prompts.py, test_recovery.py) belong to tickets 02 and 03, whose commits fell in this ticket's range after a `resume`. This ticket changed none of them. The user-approved plan repair added them to this ticket's `Touches:`, so the footprint is now covered. No code change. Check block re-run fresh: test_story_drive.py Ran 15 OK; test_story_review.py Ran 16 OK; test_policy.py Ran 10 OK; test_conductor_package.py Ran 6 OK; test_batch_drive.py Ran 6 OK.
Handoff: ticket 01 is done: a story's level 3 tickets stay in the story build with a strict review and a checklist, and the code is unchanged by the ruling. The two failing acceptance tests are the tester's to fix.

## Review findings (round 1, checkpoint, acceptance tests)

the acceptance tests its `Acceptance:` line maps to it fail at the checkpoint, with every ticket since the last one built.

the acceptance tests this ticket's `Acceptance:` line maps to it fail: `python3 -m unittest discover -s plans/orchestrator-depth/acceptance -p "test_story_1_*.py" -v`. the tester wrote them from spec.md, so make them pass; you cannot change them. if one asks for something spec.md does not say, add `## Ask: po` naming the test and the spec line, and stop. the last lines:


    FEATURE
    - tickets met: <NN, NN, ...> | NOT MET: <NN: the bullet>
    1. blocker|major|minor <file> (ticket NN): <finding> - <what to change>

    STATUS: done
    EVIDENCE: <the command you ran and what it printed>
    REVIEW: PASS

The indentation above only marks where the template starts and stops. Write your own report flush left, as plain text, and **do not wrap it in a code fence**.

`STATUS: fail` goes with `REVIEW: FAIL`; if you cannot finish, end `STATUS: blocked` with the reason on `EVIDENCE:`. The last line of your whole reply must be exactly `REVIEW: PASS` or `REVIEW: FAIL`, flush left, with nothing after it. The flow takes the last line that matches `^REVIEW: (PASS|FAIL)[[:space:]]*$`, so a decorated verdict line is not found and counts as no verdict.

`PASS` only if every ticket is met and there is no `blocker` or `major` finding. `minor` findings are listed but do not fail the review. When in doubt, fail it and say why.

---

## Do and don't

Do:
- End your reply with these lines, flush left, nothing after them: `STATUS: done | fail | ask | blocked`, `EVIDENCE: <the command you ran and what it printed>`, `ASK: <role>` (only with STATUS: ask), `REVIEW: PASS`, `REVIEW: FAIL`.
- Put the command you ran and what it printed on the `EVIDENCE:` line.
- Write `MET (conductor)` only for a Done when bullet a conductor note says passed (the gate or the ticket's check block) at the commit you review. To ask, put the question under `## Question` and end `STATUS: ask`, `ASK: <role>`, `REVIEW: ASK <role>`.

Don't:
- Run a conductor command (`start`, `next`, `prompt`, `verdict`, `reset`, `resume`, `fast`, `mode`, `propose`, `decide`, `plan-accept` and the rest of `scripts/flow.py`, `scripts/flow-trust.py`, `feature-flow resume`, `feature-flow blocks propose`): only the orchestrator, the session that started you, runs them, and a second caller breaks the run's state.
- Set a ticket's `Status:` to `parked`, `wontfix` or a waiting word, or write text that tells anyone to: the conductor treats every status but `resolved` as unfinished and hands the build out again.
- Edit a file or commit: your reply is your only output.

Your task: review the whole feature `f` (feature pass), from commit `522cf98b1a46c92cff6d131b2de7e15f877fa37b` to HEAD. The plan is in `plans/f`. These tickets were built in fast mode without a review of their own: 01, 02, 03.
Run `git log` and `git status` yourself before you start: a git snapshot taken when your session began can be stale.
Do not edit any file or create a commit. Your final reply must end with these lines, flush left, in this order: `STATUS: done | fail | ask | blocked`, `EVIDENCE: <the command you ran and what it printed>`, `ASK: <role>` (only with STATUS: ask), and last, exactly `REVIEW: PASS` or `REVIEW: FAIL`.
The conductor notes: the conductor ran the full gate and each of these tickets' Done when checks at HEAD, and they passed; each ticket also passed the floor guard and the footprint check as it was built. read the combined diff for what those checks cannot see. this is a checkpoint, not the end: tickets not built yet are not part of this review, so do not report what they will add
The conductor notes: the conductor's gate ran the whole Test command (`"/usr/local/bin/python3" -c "import glob, sys; open(r'/tmp/tmp27xf8p8w/full-runs.txt', 'a').write('x'); sys.exit(1 if glob.glob('w*/bad.txt') else 0)"`) at commit 27a0f4dd7561 and it passed: count a Done when bullet that asks for the Test command, or a part of it, to pass as MET (conductor)
The conductor notes: this is the review of story `s1`, not of the whole feature: only its tickets are in scope

----------------------------------------------------------------------
Ran 12 tests in 26.219s

FAILED (failures=2)

## Ask: po

Two acceptance tests of `test_story_1_*.py` still fail after the code was checked again. I believe both tests are wrong, and I may not edit them. The tester or the PO should fix them (or say what the spec means).

1. `test_a_level_3_ticket_outside_any_story_is_built_alone_with_its_own_review`. It calls `flow next` (BUILD 01), then `drive()`, which calls `next` again before ticket 01 is built. I reproduced it: the second `next` logs CHECKS and re-hands BUILD 01 as a failed round (ticket unchanged). Four rounds later the run STOPs with "still fails the floor guard after 3 round(s)". Every other test in the file calls `next` once and then builds. Nothing about level 3 is involved: a level 2 ticket in the same position fails the same way. spec.md does not say that a repeated `next` with no commit is a no-op, and making it one would change the conductor's retry counting for every ticket (out of scope).
2. `test_the_checklist_names_a_ticket_with_a_sensitive_path`. Ticket 02 only lists `src/auth/x.txt` in `Touches:`. `finish(2)` writes only `w2/x.txt`, so no `Sensitive:` path is in the diff. spec.md (Edge cases: "Level 3 comes from the diff (a `Sensitive:` path), seen only after the build") and `levelcalc.measure_level` measure it from the built diff, so ticket 02 is level 2 and is not on the checklist. This is not a code bug.

Checked: the other 10 tests of the file pass; `levelcalc.measure_level` and `base_level`; spec.md lines 35 and 105.

Options:
- A. Fix test 1 (drop the first `self.flow("next")` or build 01 before `drive()`), and test 2 (have `finish(2)` write `src/auth/x.txt` through its `hook`). No code change.
- B. For test 2 only, decide that a `Sensitive:` path in `Touches:` also makes a ticket level 3 before the build. That changes spec.md's rule (level 3 "from the diff") and `levelcalc.base_level`; it needs a new ticket.

## Consulted (po)

**Question:**

Two acceptance tests of `test_story_1_*.py` still fail after the code was checked again. I believe both tests are wrong, and I may not edit them. The tester or the PO should fix them (or say what the spec means).

1. `test_a_level_3_ticket_outside_any_story_is_built_alone_with_its_own_review`. It calls `flow next` (BUILD 01), then `drive()`, which calls `next` again before ticket 01 is built. I reproduced it: the second `next` logs CHECKS and re-hands BUILD 01 as a failed round (ticket unchanged). Four rounds later the run STOPs with "still fails the floor guard after 3 round(s)". Every other test in the file calls `next` once and then builds. Nothing about level 3 is involved: a level 2 ticket in the same position fails the same way. spec.md does not say that a repeated `next` with no commit is a no-op, and making it one would change the conductor's retry counting for every ticket (out of scope).
2. `test_the_checklist_names_a_ticket_with_a_sensitive_path`. Ticket 02 only lists `src/auth/x.txt` in `Touches:`. `finish(2)` writes only `w2/x.txt`, so no `Sensitive:` path is in the diff. spec.md (Edge cases: "Level 3 comes from the diff (a `Sensitive:` path), seen only after the build") and `levelcalc.measure_level` measure it from the built diff, so ticket 02 is level 2 and is not on the checklist. This is not a code bug.

Checked: the other 10 tests of the file pass; `levelcalc.measure_level` and `base_level`; spec.md lines 35 and 105.

Options:
- A. Fix test 1 (drop the first `self.flow("next")` or build 01 before `drive()`), and test 2 (have `finish(2)` write `src/auth/x.txt` through its `hook`). No code change.
- B. For test 2 only, decide that a `Sensitive:` path in `Touches:` also makes a ticket level 3 before the build. That changes spec.md's rule (level 3 "from the diff") and `levelcalc.base_level`; it needs a new ticket.

**Answer:**

Option A for both tests. The tester fixes the tests and no code changes. Option B is out: it would change spec.md's rule that level 3 comes from the diff.

1. `test_a_level_3_ticket_outside_any_story_is_built_alone_with_its_own_review`: the test makes a second `next` call before building ticket 01. The tester should either drop the first `self.flow("next")` and the assertions that depend on its output, or call `self.finish(1)`, `finish(2)` and `finish(3)` before `self.drive(...)`, so `drive()` starts from a built story, as the other tests do. spec.md never says a repeated `next` with no commit is a no-op. The conductor's retry counting must stay as it is, so no code change.
2. `test_the_checklist_names_a_ticket_with_a_sensitive_path`: `Touches: ... src/auth/x.txt` only declares a path. The tester should have ticket 02 actually write a file under `src/auth/` when it is built, for example `finish(2, hook=...)` creating `src/auth/x.txt`. Without that write the diff has no `Sensitive:` path, so ticket 02 is level 2 and is correctly not on the checklist.

RULING: TEST WRONG for test 1. spec.md, Story 1: "A level 3 ticket outside any story (in a plan with stories) is still built alone with its own reviews." The test does not exercise this rule; it breaks the build order by calling `next` twice.

RULING: TEST WRONG for test 2. spec.md, Edge cases: "Level 3 comes from the diff (a `Sensitive:` path), seen only after the build | The story is still reviewed at `strict`, the ticket is named in the checklist". The test never puts a sensitive path in the diff.

The product owner ruled the test wrong: leave it failing and finish the rest. The tester changes it once this ticket is resolved.

## Review findings (round 1, footprint check)

the build changed paths outside the ticket's `Touches:` line (feature_flow/conductor/storylevel.py feature_flow/conductor/stories.py feature_flow/conductor/schedulers/batch.py feature_flow/conductor/phases/build.py feature_flow/conductor/policy/review.py tests/py/test_story_drive.py tests/py/test_story_review.py tests/py/test_policy.py): feature_flow/conductor/checkpoint.py, feature_flow/conductor/repair.py, feature_flow/plan/tickets.py, guides/build.md, tests/py/test_prompts.py, tests/py/test_recovery.py. tickets run side by side because their Touches do not overlap, so change only what Touches names. if the ticket cannot be done inside it, say so in the Answer and stop: the plan has to change, not the footprint. one file the ticket truly needs (a test that pins the old behaviour, a generator) may be named in the Answer as `Extra file: <path> - <why>`, when it is the only one
