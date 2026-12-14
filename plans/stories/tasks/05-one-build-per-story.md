# Build a whole story in one BUILD, check each ticket quickly, and run the full Test once at the story's end

Type: task
Status: resolved
Blocked by: 01, 02, 03, 04
Test first: yes
Level: 3
Story: story-builds
Floor: allow flow-edit
Builder: backend
Acceptance: python3 -m unittest discover -s plans/stories/acceptance -p "test_story_2_*.py" -v
Touches: feature_flow/conductor/stories.py, feature_flow/conductor/storychecks.py, feature_flow/conductor/workspace.py, feature_flow/conductor/schedulers/batch.py, feature_flow/conductor/checkpoint.py, feature_flow/conductor/buildchecks.py, feature_flow/conductor/settings.py, feature_flow/conductor/guards.py, tests/py/test_story_drive.py, tests/py/test_settings.py, tests/py/test_guards.py, tests/py/golden/, tests/py/test_buildchecks.py, tests/py/test_schedulers.py, tests/py/test_checkpoint_drive.py, tests/py/test_batch_drive.py

The conductor side of a story: one builder for the story, a cheap check per ticket, one full run at the end (spec.md, Story 2, Design, Decisions on how a story is built and ends). It reuses the batch and the checkpoint; read both modules first. The story's review is the existing feature review of the deferred tickets; its depth is ticket 06's.

- `feature_flow/conductor/stories.py` (new): helpers over `feature_flow.plan.stories.read` (ticket 04) for the conductor: `load(c)` (the plan's stories, read from the plan folder with the ticket graph and `c.show_head(c.commands)`), `active(c)` (true when the gate is on and the plan has at least one `Story:` line), `of(c, path)` (the story a ticket belongs to or `None`), `members(c, name)` (its ticket paths in order), `complete(c, name)` (every member's status is in `tickets.DONE`), `due_story(c)` (the first story, by first ticket, that is complete and has at least one ticket in `c.deferred()`).
- Where the code goes, because the size test (`tests/py/test_conductor_package.py`) fails a conductor module at 400 lines and `workspace.py` (after ticket 01 at most 370), `buildchecks.py` (368, plus tickets 02 and 03) and `guards.py` (372) have little room: `buildchecks.Smoke` and the story's per-ticket check run live in `feature_flow/conductor/storychecks.py` (new, `Smoke` and `ticket_checks(c, ...)`), the story stop rules in `stories.py` (`stops(c)`); `workspace.py`, `buildchecks.py` and `guards.py` each get at most 4 added lines, only a call or a one-line condition. The size test's limits are not changed. Below, "`buildchecks.Smoke`" means `storychecks.Smoke`.
- `Workspace.checkpointing()` is also true when `stories.active(c)`: tickets defer their review and run the cheap checks, as at `Gate: batch N`.
- `BatchScheduler.begin(first)` (`feature_flow/conductor/schedulers/batch.py`): when `stories.active(c)` and `first` is in a story and not in `no_batch` or `repair.suspended(c)`, and its declared level is below 3 (`self.footprint`), set `c.st["batch"]` to the story's other open tickets after `first`, in number order, skipping any that is in `no_batch`, suspended, declared level 3, or blocked by an unresolved ticket that is not `first` or already chosen. Log `STORY-BUILD <name> <n>` (n counts `first`). Fast-mode batching (`batch_for`) is not used in a plan with stories. A ticket outside every story starts as in a checkpointed plan. `batch_note` says it is a story and names it, in place of "a batch of small tickets", and still tells the builder to commit each ticket separately and not to start the next after one that cannot be finished.
- `judge_batch`, when `stories.active(c)`: no gate at HEAD. For each ticket at its own last commit run, in order, `buildchecks.Smoke` (new: the plan's Smoke command in the ticket's folder; a failure is the source `smoke`, with the command's output as the report), `Gate(quick=True)` only when `c.has_quick()`, `FloorGuard`, `Footprint` and `TestFirst`. A ticket that fails is reopened with the report and built alone next (as a batch failure does today); one that passes is deferred. A ticket whose measured level is 3 is reopened to be built alone, as today. The batch's other behaviour (a builder that stops early, an `## Ask:`) is unchanged.
- `checkpoint.due(c, at_end=False)`: with `stories.active(c)` and not `at_end`, due means `stories.due_story(c)` is not `None` and the commit is not already `checkpoint_sha`; `at_end` as today. `checkpoint.run(c, only=None)` takes the story's ticket numbers: it checks and blames only those deferred tickets, the review base is their oldest base, and on a pass it keeps the story's name in the run state for ticket 06 to read. A red full run names the ticket it reopens. In `feature_flow/conductor/schedulers/serial.py` nothing changes: `pick_ticket` already calls `checkpoint.due` then `checkpoint.run`, then hands out the feature review.
- Stops (`feature_flow/conductor/settings.py`, `feature_flow/conductor/guards.py`): with `stories.active`, `FLOW_LANES` or a `Lanes:` number above 1, and `FLOW_RELAY=1`, stop with a message naming the setting (a `MODE_RULES` entry each, tested in `tests/py/test_settings.py`); `Lanes: auto` takes one lane in `lanes_wanted`.
- Tests in `tests/py/test_story_drive.py` (new), in the style of `tests/py/test_batch_drive.py`, with a Test command that counts its runs and a Quick that runs only `{changed:...}` files: a plan of two stories gets one `BUILD` per story, the prompt lists the story's tickets in order, the log has `STORY-BUILD`; each ticket gets its own `GATE-QUICK` and no `GATE-FULL` before the story's last ticket; exactly one `GATE-FULL` per story and each ticket's Done when run once; a ticket failing its quick check is built again alone before any `GATE-FULL` of its story, with the findings in its file; a red full run reopens the ticket whose end fails it; a story ticket that is level 3 is built alone; a builder that stops early leaves the rest to single builds; a plan with no `Story:` line logs no `STORY-BUILD` and behaves as before (an existing batch or checkpoint test stays unchanged and green); the lanes, relay and `Lanes: auto` cases.

## Not in this ticket

- The review depth, `none`, a failed story review, `STORY-DONE`: ticket 06. Until then a story's review is the feature review of its deferred tickets.
- The lint of the grouping and the story reader: ticket 04.
- The Quick fill and test first through it: ticket 02. The skip of a repeated full run: ticket 03 (this ticket's full run goes through `Gate.run`, so it benefits).

## Done when

- `python3 -m unittest discover -s tests/py -p "test_story_drive.py"` prints `OK`.
- `python3 -m unittest discover -s tests/py -p "test_settings.py"` prints `OK`, and `python3 -m unittest discover -s tests/py -p "test_guards.py"` prints `OK`.
- `python3 -m unittest discover -s tests/py -p "test_conductor_package.py"` prints `OK`.
- The code this ticket changes (`pipeline`, `Smoke`, `judge_batch`, `checkpoint.due` and `run`, `begin`) keeps its tests green: `test_buildchecks.py`, `test_schedulers.py`, `test_golden.py`, `test_golden_flow.py`, `test_conductor.py`, `test_standard.py` and `test_fast_drive.py` print `OK`.
- The batch and checkpoint behaviour is unchanged: `python3 -m unittest discover -s tests/py -p "test_batch_drive.py"` and `python3 -m unittest discover -s tests/py -p "test_checkpoint_drive.py"` print `OK`.

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_story_drive.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_settings.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_guards.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_batch_drive.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_checkpoint_drive.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_buildchecks.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_schedulers.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_golden.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_golden_flow.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_conductor.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_standard.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_fast_drive.py"
prints OK
```

## Reference

- spec.md § Story 2, Design, Decisions, Edge cases
- `feature_flow/conductor/schedulers/batch.py` (`begin`, `batch_for`, `batch_note`, `judge_batch`), `feature_flow/conductor/checkpoint.py`, `feature_flow/conductor/buildchecks.py` (`pipeline`, `Gate`, `run`), `feature_flow/conductor/phases/build.py` (`judge`, `prompt`), `feature_flow/conductor/guards.py` (`lanes_wanted`, `smoke_command`), `tests/py/test_batch_drive.py`

## Answer

**Built**: `feature_flow/conductor/stories.py` (new: `load`, `active`, `of`, `members`, `complete`, `due_story`, `rest`, `oldest_base`, `stops`), `feature_flow/conductor/storychecks.py` (new: `Smoke`, `ticket_checks`), `workspace.py` (`checkpointing()` also true with `stories.active`), `schedulers/batch.py` (`begin` takes a story branch, `story_for`, a story `batch_note`, `judge_batch` runs no gate at HEAD and `ticket_checks` per ticket), `checkpoint.py` (`due` by story, `run(c, only=None)`, `checkpoint_story` kept in the run state), `settings.py` (`stories_lanes`, `stories_relay` rules), `guards.py` (`stories.stops` in `before_start`, `Lanes: auto` takes one lane), `tests/py/test_story_drive.py` (new), `tests/py/test_settings.py` (rows for the two rules).

**Proof** (each run fresh, all print OK): test_conductor_package (6), test_story_drive (10), test_settings (11), test_guards (18), test_batch_drive (6), test_checkpoint_drive (12), test_buildchecks (19), test_schedulers (13), test_golden (14), test_golden_flow (5), test_conductor (19), test_standard (18), test_fast_drive (14). `python3 tests/stdlib_imports.py ...` prints `stdlib only: 146 files`. Test first: commit `test(stories): 05 failing test` failed 9 of 10 drive tests before the code.

**Decisions**: the story branch in `begin` sits before `batch_for` (never called with stories). `STORY-BUILD` is logged only when the builder takes more than `first`. `story_for` also skips tickets in `block_runtime.ticket_numbers` (as `batch_for` does). `checkpoint.run` with no `only` picks the due story itself, so `serial.py` is unchanged; at the end of the run (`at_end`) a story that is not due leaves all deferred tickets to one checkpoint as before. A story's review base is `stories.oldest_base` of its deferred tickets. `Lanes: auto` with stories returns 1 lane without the `LANES-AUTO` log. `buildchecks.py` is unchanged (`ticket_checks` builds its own list); `guards.smoke_command` is reused by `storychecks.Smoke`.

**Shortcuts taken**: `stories.active` reads the plan folder on each call (about nine small files) with no cache; it is worth caching if a plan with hundreds of tickets makes `checkpointing()` slow.

**For later tickets**: ticket 06 reads `c.all["checkpoint_story"]` (the story's name after a passed story checkpoint, empty otherwise) and `stories.due_story` returns a `plan.stories.Story` (name, depth, numbers). The story review is still the feature review of all deferred tickets. Acceptance trap: `plans/stories/acceptance/test_story_2_*.py::test_a_red_full_gate_reopens_the_ticket_that_broke_it` writes `bad.txt` at the repo root while ticket 02 has `Touches: w2/`, so the footprint check (ticket 02's own quick-stage check, required by this ticket) reopens 02 before any full run and `GATE-FULL` stays 0 (that test fails with `0 != 1`; the other five pass). The test cannot be met without dropping the footprint check; the tester should put the bad file inside the ticket's folder (my own test does: `w2/bad.txt`).

## Review findings (round 1, acceptance tests)

the acceptance tests this ticket's `Acceptance:` line maps to it fail: `python3 -m unittest discover -s plans/stories/acceptance -p "test_story_2_*.py" -v`. the tester wrote them from spec.md, so make them pass; you cannot change them. if one asks for something spec.md does not say, add `## Ask: po` naming the test and the spec line, and stop. the last lines:

test_a_complete_story_has_one_full_gate_and_one_done_when_run_per_ticket (test_story_2_one_builder_builds_a_whole_story_and_only_quick_checks_run_between_its_tickets.Story2Build.test_a_complete_story_has_one_full_gate_and_one_done_when_run_per_ticket) ... ok
test_a_red_full_gate_reopens_the_ticket_that_broke_it (test_story_2_one_builder_builds_a_whole_story_and_only_quick_checks_run_between_its_tickets.Story2Build.test_a_red_full_gate_reopens_the_ticket_that_broke_it) ... FAIL
test_a_story_is_one_build_line_whose_prompt_names_every_ticket_in_order (test_story_2_one_builder_builds_a_whole_story_and_only_quick_checks_run_between_its_tickets.Story2Build.test_a_story_is_one_build_line_whose_prompt_names_every_ticket_in_order) ... ok
test_a_ticket_that_fails_its_quick_check_goes_back_before_the_full_gate (test_story_2_one_builder_builds_a_whole_story_and_only_quick_checks_run_between_its_tickets.Story2Build.test_a_ticket_that_fails_its_quick_check_goes_back_before_the_full_gate) ... ok
test_each_ticket_gets_the_quick_checks_and_no_full_gate_before_the_last_is_judged (test_story_2_one_builder_builds_a_whole_story_and_only_quick_checks_run_between_its_tickets.Story2Build.test_each_ticket_gets_the_quick_checks_and_no_full_gate_before_the_last_is_judged) ... ok
test_two_stories_are_two_builds_and_two_full_runs (test_story_2_one_builder_builds_a_whole_story_and_only_quick_checks_run_between_its_tickets.Story2Build.test_two_stories_are_two_builds_and_two_full_runs) ... ok

======================================================================
FAIL: test_a_red_full_gate_reopens_the_ticket_that_broke_it (test_story_2_one_builder_builds_a_whole_story_and_only_quick_checks_run_between_its_tickets.Story2Build.test_a_red_full_gate_reopens_the_ticket_that_broke_it)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/home/user/feature-flow/plans/stories/acceptance/test_story_2_one_builder_builds_a_whole_story_and_only_quick_checks_run_between_its_tickets.py", line 73, in test_a_red_full_gate_reopens_the_ticket_that_broke_it
    self.assertEqual(run.count("GATE-FULL"), 1)
    ~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^
AssertionError: 0 != 1

----------------------------------------------------------------------
Ran 6 tests in 13.971s

FAILED (failures=1)

## Ask: po

Test: `test_a_red_full_gate_reopens_the_ticket_that_broke_it` in `plans/stories/acceptance/test_story_2_one_builder_builds_a_whole_story_and_only_quick_checks_run_between_its_tickets.py` (line 73, `GATE-FULL` count 0, expected 1).

Question: the test has ticket 02's builder write `bad.txt` at the repo root, a file outside that ticket's `Touches: w2/`, and expects the footprint check to pass so that the full run is red and reopens 02. spec.md line 44 and the Design flow (line 137: Smoke, quick gate, floor guard, footprint, test first) say each ticket is judged on its own commits with the footprint check before any full gate, so the footprint check reopens 02 first and no `GATE-FULL` is logged. Should the test put the breaking file inside the ticket's folder (`w2/bad.txt`), or does the spec want a footprint miss to be left to the full run?

What I checked: the other five story 2 tests pass; my own `tests/py/test_story_drive.py` covers the red full run with `w2/bad.txt` and passes; the conflict is only the file's location. Dropping the per-ticket footprint check would break spec line 44 and the ticket's own `judge_batch` rule.

Options: (1) tester moves the file into the ticket's folder (recommended); (2) the spec says a footprint miss is not checked per ticket in a story, and the build changes.

## Consulted (po)

**Question:**

Test: `test_a_red_full_gate_reopens_the_ticket_that_broke_it` in `plans/stories/acceptance/test_story_2_one_builder_builds_a_whole_story_and_only_quick_checks_run_between_its_tickets.py` (line 73, `GATE-FULL` count 0, expected 1).

Question: the test has ticket 02's builder write `bad.txt` at the repo root, a file outside that ticket's `Touches: w2/`, and expects the footprint check to pass so that the full run is red and reopens 02. spec.md line 44 and the Design flow (line 137: Smoke, quick gate, floor guard, footprint, test first) say each ticket is judged on its own commits with the footprint check before any full gate, so the footprint check reopens 02 first and no `GATE-FULL` is logged. Should the test put the breaking file inside the ticket's folder (`w2/bad.txt`), or does the spec want a footprint miss to be left to the full run?

What I checked: the other five story 2 tests pass; my own `tests/py/test_story_drive.py` covers the red full run with `w2/bad.txt` and passes; the conflict is only the file's location. Dropping the per-ticket footprint check would break spec line 44 and the ticket's own `judge_batch` rule.

Options: (1) tester moves the file into the ticket's folder (recommended); (2) the spec says a footprint miss is not checked per ticket in a story, and the build changes.

**Answer:**

The test is wrong. A file outside the ticket's `Touches:` must fail the footprint check on that ticket's own commits, before any full gate. The tester should put the breaking file inside the ticket's folder and make the full Test command fail on it there:
- In the hook at test line 64, write `w2/bad.txt` instead of `bad.txt`.
- In `plans/stories/acceptance/story_support.py` line 25, change TEST_CMD so it fails on `w*/bad.txt`, for example with `glob.glob('w*/bad.txt')` as `tests/py/test_story_drive.py` does. Moving the file alone would leave the full run green.
- Keep the per-ticket footprint check in the build.

The product owner ruled the test wrong: leave it failing and finish the rest. The tester changes it once this ticket is resolved.
