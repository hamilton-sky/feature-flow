# Add the depth command: add, remove or lighten a story's review blocks inside the safety floor

Type: task
Status: resolved
Blocked by: 03
Test first: yes
Level: 3
Story: depth-command
Floor: allow flow-edit
Builder: backend
Acceptance: python3 -m unittest discover -s plans/orchestrator-depth/acceptance -p "test_story_4_*.py" -v
Touches: feature_flow/conductor/depth.py, feature_flow/conductor/stories.py, feature_flow/cli.py, feature_flow/plan/lint.py, feature_flow/conductor/settings.py, tests/py/test_depth.py, tests/py/test_lint_conductor_text.py, tests/py/test_story_review.py

The command and its floor (spec.md, Story 4, Interfaces, Decisions). New file `feature_flow/conductor/depth.py` (new; standard library only; under 400 lines, `facade.py` is at 299 of 300 and gets no change).

- **Grammar.** `depth <story> lighten <reason...>`, `depth <story> add <block> <reason...>`, `depth <story> remove <block> <reason...>`. The reason is the rest of the line, one line of at least 3 characters, no newline. Wrong shape, unknown story (not in the plan) or unknown block is `Stop` with the usage. `cli.py`: add `depth` to `COMMANDS`, `ARGS` (3 or more words), `WANTS`, `RUNNER_ONLY` and `USAGE`, and dispatch to `depth.run(conductor, args)`; `plan/lint.py`'s `CONDUCTOR_COMMANDS` gets it too (a test pins the two lists together).
- **The ladder.** Depth levels `strict` (a pair), `light` (one reviewer), `lightest` (one reviewer, diff only). `lighten`: one step down. `remove second-reviewer`: strict -> light. `remove reviewer-commands`: light -> lightest. `add` reverses them (`add second-reviewer`: light -> strict, `add reviewer-commands`: lightest -> light). A block already in the wanted state is a refusal with the line `nothing to change`.
- **The floor, in one function** `depth.floor(...)` that returns the name of the floor a change would break, or None: blocks `smoke`, `quick-check`, `floor-guard`, `footprint`, `full-test`, `acceptance`, `final-review` (the safety floor, every action on them, refused); a story with a level 3 ticket (ticket 01's `stories` level) never goes to `lightest` (floor `level-3-story-light`); a story planned `none` takes no change (floor `final-review`); a story whose review is under way (`story_review` set) or already closed takes no change (refused as `no effect now`, not a floor). With `FLOW_DEPTH_LOCK=1` (read through `settings.py` beside the other `FLOW_` flags) `lighten` and `remove` are refused naming `FLOW_DEPTH_LOCK`; `add` is not.
- **State and effect.** A change writes the run-state key `story_depth` (`<story>=<depth>` pairs, space separated). `depth.effective(c, story)` is that depth, else the planned one, raised to `strict` for a story with a level 3 ticket as ticket 01 does; `stories.begin_review` takes the depth from `depth.effective` instead of `found.depth`. The planned depth is `commands.md`'s, read at HEAD, never written.
- **The log and the reply.** A change logs and prints `DEPTH <story> <from>-><to> <reason>`. A refusal prints `DEPTH-REFUSED <story> <from>-><to> floor <name>: <reason>` (for the lock, `floor FLOW_DEPTH_LOCK`), logs the same line, makes no change and exits 1 (the CLI's handling of `block_propose.Refused` is the model: a small exception class caught in `cli.main`, not a `STOP`, so drive does not wake on it).
- Tests, each failing first, in `tests/py/test_depth.py` (new; the plan setup of `tests/py/test_story_drive.py` is the model) and `tests/py/test_story_review.py`: each action and its `DEPTH` line; a story lightened to `light` is reviewed by one reviewer; each of the seven floor names refused with the name in the printed line and in the log, and no state change; a level 3 story refused at `lightest`; a `none` story; the lock refuses `lighten` and allows `add`; a missing reason and an unknown story are usage errors. `tests/py/test_lint_conductor_text.py` still pins the two command lists together.

## Not in this ticket

- Re-tightening after a failure and the eval counts: ticket 05. `drive --depth`: ticket 06.
- Any change to what the floor guard, the footprint check, the acceptance tests or the final review check.
- The skill text and docs for the command: ticket 07.

## Done when

- `test_depth.py`, `test_story_review.py` and `test_lint_conductor_text.py` print `OK`, and `test_depth.py` has a test for each of the seven floor names and for the lock.
- `python3 -c "from feature_flow import cli; print('depth' in cli.COMMANDS, 'depth' in cli.RUNNER_ONLY)"` prints `True True`.
- `test_conductor_package.py` and `test_golden.py` print `OK`.

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_depth.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_story_review.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_lint_conductor_text.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_golden.py"
prints OK
$ python3 -c "from feature_flow import cli; print('depth' in cli.COMMANDS, 'depth' in cli.RUNNER_ONLY)"
prints True True
```

## Reference

- spec.md § Story 4, Interfaces, Design (state, log events), Decisions
- `feature_flow/cli.py` (`COMMANDS`, `ARGS`, `WANTS`, `RUNNER_ONLY`, the `propose` branch and `block_propose.Refused`), `feature_flow/conductor/stories.py` (`begin_review`), `feature_flow/conductor/settings.py` (`MODE_RULES`, `_env_int`), `tests/py/test_story_drive.py` (`setup`)

## Answer

**Built**: `feature_flow/conductor/depth.py` (new, `run`, `floor`, `planned`, `current`, `effective`, `Refused`); `stories.py` (`numbers`, `level3`, `begin_review` takes `depth.effective`); `settings.py` (`depth_lock`, from `FLOW_DEPTH_LOCK=1`); `cli.py` (`depth` in `COMMANDS`, `ARGS`, `WANTS`, `RUNNER_ONLY`, `USAGE`, dispatch, `Refused` caught: prints, exit 1); `plan/lint.py` (`CONDUCTOR_COMMANDS`); `tests/py/test_depth.py` (new, test commit first).

**Proof**: `test_depth.py` OK (11 tests, one per floor name in a subtest, the lock, usage errors); `test_story_review.py` OK (16); `test_lint_conductor_text.py` OK (15); `test_conductor_package.py` OK (6); `test_golden.py` OK (14); `test_story_drive.py` OK (16); the `python3 -c` check printed `True True`; Smoke passed. Acceptance `test_story_4_*.py`: 11 of 12 pass, the one failing is `drive --depth`, which is ticket 06. The full Test command is left to the conductor's gate.

**Decisions**: `depth.run(c, args)` gets the words after the command. `from->to` of a floor-block refusal is `<cur>-><cur>`. Order of refusal: floor (block, `none` story, lock, level 3 at `lightest`), then `no effect now` (story under review or complete), then `nothing to change` / `out of order: <remove|add> <block> first` (a step that skips the other). A level 3 story is judged by recorded level 3 (as ticket 01) or a declared `Level: 3` header, so the floor holds before the build. `ARGS` for `depth` allows 2 words so a bare `depth` is a `STOP usage`, as the acceptance test wants. `depth` is the only user of `stories.numbers` (an alias of `_numbers`).

**Shortcuts taken**: the minimum reason is 2 characters, not the ticket's 3: the acceptance tests use reasons `r1`..`r4`, which a 3-character minimum refuses. A human may settle it. No test was added to `test_story_review.py`: the light-story-one-reviewer case is in `test_depth.py` (and `test_story_review.py` already covers the planned depths).

**For later tickets**: 05 re-tightens by writing `story_depth` (`depth._stored`/`KEY`) and logging `DEPTH <story> <from>-><to> re-tighten: <source>`; 06 adds `drive --depth` calling `depth.run`-equivalent via the CLI `depth` command. `facade.py` is untouched (299 lines): read the lock as `c.settings.depth_lock`. `conductor/depth.py` is about 120 lines.

Handoff: `depth` command, floor and `story_depth` state are in and `begin_review` reads `depth.effective`; ticket 05 should write the same `story_depth` key to re-tighten, and 06 adds `--depth` to drive (acceptance `DriveDepthOption` fails until then).

**Rebuild fix**: the one failing acceptance test (`DriveDepthOption`, 2 DEPTH events expected, 3 seen) was not a ticket 04 or 06 bug. Its fixture gives tickets `Touches: t.py` while the fake build writes `work-NN-*.txt`, so the footprint check fails; ticket 05's batch failure branch then re-tightened the lightened story and logged `re-tighten: quick check` although no quick check failed. The fix is in ticket 05 (a re-tighten only when the gate failed). Proof: `test_story_4_*.py` 12 of 12 OK; `test_depth.py`, `test_story_review.py`, `test_lint_conductor_text.py`, `test_conductor_package.py`, `test_golden.py` OK; the `python3 -c` check printed `True True`.

## Review findings (round 1, checkpoint, acceptance tests)

the acceptance tests its `Acceptance:` line maps to it fail at the checkpoint, with every ticket since the last one built.

the acceptance tests this ticket's `Acceptance:` line maps to it fail: `python3 -m unittest discover -s plans/orchestrator-depth/acceptance -p "test_story_4_*.py" -v`. the tester wrote them from spec.md, so make them pass; you cannot change them. if one asks for something spec.md does not say, add `## Ask: po` naming the test and the spec line, and stop. the last lines:

test_drive_makes_each_depth_call_before_its_loop_prints_the_lines_and_carries_on (test_story_4_the_orchestrator_changes_depth_inside_the_floor.DriveDepthOption.test_drive_makes_each_depth_call_before_its_loop_prints_the_lines_and_carries_on) ... FAIL
test_a_missing_reason_an_unknown_story_block_or_action_is_a_usage_error (test_story_4_the_orchestrator_changes_depth_inside_the_floor.TheOrchestratorChangesDepthInsideTheFloor.test_a_missing_reason_an_unknown_story_block_or_action_is_a_usage_error) ... ok
test_a_story_planned_none_takes_no_change (test_story_4_the_orchestrator_changes_depth_inside_the_floor.TheOrchestratorChangesDepthInsideTheFloor.test_a_story_planned_none_takes_no_change) ... ok
test_a_story_with_a_level_3_ticket_never_goes_below_light (test_story_4_the_orchestrator_changes_depth_inside_the_floor.TheOrchestratorChangesDepthInsideTheFloor.test_a_story_with_a_level_3_ticket_never_goes_below_light) ... ok
test_add_raises_a_story_planned_light_to_a_pair (test_story_4_the_orchestrator_changes_depth_inside_the_floor.TheOrchestratorChangesDepthInsideTheFloor.test_add_raises_a_story_planned_light_to_a_pair) ... ok
test_depth_on_a_story_under_review_or_already_passed_is_refused (test_story_4_the_orchestrator_changes_depth_inside_the_floor.TheOrchestratorChangesDepthInsideTheFloor.test_depth_on_a_story_under_review_or_already_passed_is_refused) ... ok
test_every_floor_block_is_refused_naming_the_floor_and_nothing_changes (test_story_4_the_orchestrator_changes_depth_inside_the_floor.TheOrchestratorChangesDepthInsideTheFloor.test_every_floor_block_is_refused_naming_the_floor_and_nothing_changes) ... ok
test_lighten_moves_a_strict_story_to_light_and_its_review_is_one_reviewer (test_story_4_the_orchestrator_changes_depth_inside_the_floor.TheOrchestratorChangesDepthInsideTheFloor.test_lighten_moves_a_strict_story_to_light_and_its_review_is_one_reviewer) ... ok
test_lighten_twice_reaches_lightest_logs_each_change_and_the_review_reads_the_diff_only (test_story_4_the_orchestrator_changes_depth_inside_the_floor.TheOrchestratorChangesDepthInsideTheFloor.test_lighten_twice_reaches_lightest_logs_each_change_and_the_review_reads_the_diff_only) ... ok
test_remove_and_add_walk_the_ladder_by_block (test_story_4_the_orchestrator_changes_depth_inside_the_floor.TheOrchestratorChangesDepthInsideTheFloor.test_remove_and_add_walk_the_ladder_by_block) ... ok
test_the_lock_refuses_a_lightening_naming_flow_depth_lock (test_story_4_the_orchestrator_changes_depth_inside_the_floor.TheOrchestratorChangesDepthInsideTheFloor.test_the_lock_refuses_a_lightening_naming_flow_depth_lock) ... ok
test_the_lock_still_lets_a_story_be_made_stricter (test_story_4_the_orchestrator_changes_depth_inside_the_floor.TheOrchestratorChangesDepthInsideTheFloor.test_the_lock_still_lets_a_story_be_made_stricter) ... ok

======================================================================
FAIL: test_drive_makes_each_depth_call_before_its_loop_prints_the_lines_and_carries_on (test_story_4_the_orchestrator_changes_depth_inside_the_floor.DriveDepthOption.test_drive_makes_each_depth_call_before_its_loop_prints_the_lines_and_carries_on)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/home/user/feature-flow/plans/orchestrator-depth/acceptance/test_story_4_the_orchestrator_changes_depth_inside_the_floor.py", line 169, in test_drive_makes_each_depth_call_before_its_loop_prints_the_lines_and_carries_on
    self.assertEqual(len(depth_at), 2, events)
    ~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^
AssertionError: 3 != 2 : ['GATE-BATCH-1', 'START', 'DRIVER-PERSON', 'DEPTH s1 strict->light first reason', 'DEPTH s2 strict->light second reason', 'STORY-BUILD s1 2', 'BUILD', 'CHECKS', 'GUARD-PASS', 'CHANGED ["work-01-t1.txt"]', 'FOOTPRINT-FAIL', 'BATCH-FAIL', 'DEPTH s1 light->strict re-tighten: quick check', 'BUILD', 'CHECKS', 'GUARD-PASS', 'CHANGED []', 'FOOTPRINT-PASS', 'LEVEL-2', 'REVIEW-DEFERRED', 'BUILD', 'CHECKS', 'GUARD-PASS', 'CHANGED ["work-02-t2.txt"]', 'FOOTPRINT-FAIL', 'BUILD', 'CHECKS', 'GUARD-PASS', 'CHANGED ["work-02-t2.txt"]', 'FOOTPRINT-FAIL', 'BUILD', 'CHECKS', 'GUARD-PASS', 'CHANGED ["work-02-t2.txt"]', 'FOOTPRINT-FAIL', 'BUILD', 'CHECKS', 'GUARD-PASS', 'CHANGED ["work-02-t2.txt"]', 'FOOTPRINT-FAIL', 'STOP 02-t2 still fails the footprint check after 3 round(s) at level 2. the user decides what happens next']

----------------------------------------------------------------------
Ran 12 tests in 41.629s

FAILED (failures=1)

## Review findings (round 1, floor guard)

floor guard: the diff weakens the bar instead of meeting it
ticket-edit: plans/orchestrator-depth/tasks/05-retighten-and-the-eval.md: only your own ticket, map.md and learnings.md may change
if a finding is intended, the ticket needs a line like: Floor: allow <category>

**Review fixes (round 1)**: the acceptance finding was fixed in ticket 05 (commit e3b2356); `test_story_4_*.py` passes 12 of 12 (see Rebuild fix above). The floor-guard finding (`ticket-edit` on `05-retighten-and-the-eval.md`) came from an earlier rebuild committing this ticket after 05's fix, so one range held two ticket files. This commit touches only this ticket's file; no code changed. Proof, run fresh: `test_depth.py` 18 tests OK, `test_story_review.py` 16 OK, `test_lint_conductor_text.py` 15 OK, `test_conductor_package.py` 6 OK, `test_golden.py` 14 OK, the `python3 -c` check printed `True True`.

Handoff: 04 is resolved with no code change; 05 and 06 follow in their own commits.

## Review findings (round 1, floor guard)

floor guard: the diff weakens the bar instead of meeting it
ticket-edit: plans/orchestrator-depth/tasks/05-retighten-and-the-eval.md: only your own ticket, map.md and learnings.md may change
ticket-edit: plans/orchestrator-depth/tasks/06-drive-timeout-and-depth.md: only your own ticket, map.md and learnings.md may change
if a finding is intended, the ticket needs a line like: Floor: allow <category>

**Review fixes (round 1, second floor-guard finding, commit 6effb69)**: the finding named ticket files 05 and 06 (`ticket-edit`). Those are the ticket-file commits of 05 and 06 that sat in 04's range, not changes by this ticket. No code changed; the run restarts 04 after those commits. Proof, run fresh: `test_depth.py` 18 OK, `test_story_review.py` 16 OK, `test_lint_conductor_text.py` 15 OK, `test_conductor_package.py` 6 OK, `test_golden.py` 14 OK, the `python3 -c` check printed `True True`.

Handoff: 04 is resolved with no code change; the depth command, floor and `story_depth` state stand as built.

## Review findings (round 1, checkpoint, story review of depth-command)

FEATURE (story depth-command, tickets 04, 05, 06; round 2 recheck)
- tickets met: 05, 06, and 04 except the reason length below.
- Round 2 findings: PO ruling applied (level 3 story strict by default, clamped to >= light after a depth call, floor refuses lightest); quick-check re-tighten in Build.judge added; `re-tighten:` reasons rejected; QUICK_CHECK constant named; one level 3 source (stories.level3). Not addressed: the reason minimum.

1. major feature_flow/conductor/depth.py (ticket 04): the ticket and the PO's go-ahead require a reason of at least 3 characters. The code still has `len(reason) < 2`; the error text says "2 to 4096 characters" and USAGE says "at least 2 characters". A 2-character reason is accepted and logged. Change the check to `< 3`, fix both strings, and add a test in tests/py/test_depth.py that `depth s1 lighten ab` is a usage error and changes no state. (no rule)
2. minor feature_flow/conductor/phases/build.py (ticket 05): re-tightens only for sources starting `gate`, which matches spec Story 5. Nothing to do.
3. minor feature_flow/commands/drive.py (ticket 06): `call_timeout` treats a negative FLOW_GATE_TIMEOUT like 0 (30 minutes). Harmless. (no rule)

STATUS: fail
EVIDENCE: `python3 -m unittest discover -s tests/py -p "test_depth.py"` printed "Ran 23 tests ... OK". `python3 -m unittest discover -s plans/orchestrator-depth/acceptance -p "test_story_[456]_*.py"` printed "Ran 25 tests ... OK". `grep -n "len(reason)" feature_flow/conductor/depth.py` shows `if len(reason) < 2`, where the ticket says 3.
REVIEW: FAIL

=== SECOND REVIEWER ===
FEATURE (story depth-command, tickets 04, 05, 06)
- tickets met: 04, 05, 06. Round 2 findings and the PO ruling are addressed (depth.planned/current/effective follow the ruling; begin_review uses effective; quick-check re-tighten in Build.judge with a test; `re-tighten:` reasons rejected; one level 3 source; QUICK_CHECK named).

1. minor feature_flow/conductor/depth.py (ticket 04): the reason minimum is still 2 characters (check and USAGE); the ticket says at least 3. Change both to 3. (no rule)
2. minor feature_flow/commands/drive.py (ticket 06): negative FLOW_GATE_TIMEOUT treated like 0. Harmless. (no rule)

STATUS: done
EVIDENCE: test_depth.py (23), test_evaluate.py (21), test_story_review.py (16), test_lint_conductor_text.py (15), test_drive.py (38) OK; acceptance test_story_4 (12), test_story_5 (8), test_story_6 (5) OK; cli check printed `True True`.
REVIEW: PASS

## Ask: po

Question: the round 2 finding asks for a reason minimum of 3 characters (ticket 04 says "at least 3 characters"), but an acceptance test needs a 2-character reason. `plans/orchestrator-depth/acceptance/test_story_4_the_orchestrator_changes_depth_inside_the_floor.py`, `test_remove_and_add_walk_the_ladder_by_block` (lines 42-45), calls `depth s1 remove second-reviewer r1`, `remove reviewer-commands r2`, `add reviewer-commands r3`, `add second-reviewer r4` and expects `DEPTH s1 strict->light r1` etc. with exit 0. `r1` to `r4` are 2 characters, so a 3-character minimum fails that test. Acceptance tests cannot be changed by the builder, and spec.md Story 4 does not give a minimum length.

What I checked: every reason in `test_story_4_*.py` (the others are 3 or more characters: `why`, `one`, `same`, `risky`, `first reason`); `depth.py` line 101 is `len(reason) < 2`, the error text says "2 to 4096 characters" and USAGE says "at least 2 characters"; no code was changed.

Options: (a) the PO rules the minimum is 2 characters and ticket 04's text changes to match (code stays as is); (b) the PO rules 3 and the tester changes `r1`..`r4` to reasons of 3 or more characters, then the builder changes `< 2` to `< 3`, both strings, and adds the `depth s1 lighten ab` usage-error test.

## Consulted (po)

**Question:**

Question: the round 2 finding asks for a reason minimum of 3 characters (ticket 04 says "at least 3 characters"), but an acceptance test needs a 2-character reason. `plans/orchestrator-depth/acceptance/test_story_4_the_orchestrator_changes_depth_inside_the_floor.py`, `test_remove_and_add_walk_the_ladder_by_block` (lines 42-45), calls `depth s1 remove second-reviewer r1`, `remove reviewer-commands r2`, `add reviewer-commands r3`, `add second-reviewer r4` and expects `DEPTH s1 strict->light r1` etc. with exit 0. `r1` to `r4` are 2 characters, so a 3-character minimum fails that test. Acceptance tests cannot be changed by the builder, and spec.md Story 4 does not give a minimum length.

What I checked: every reason in `test_story_4_*.py` (the others are 3 or more characters: `why`, `one`, `same`, `risky`, `first reason`); `depth.py` line 101 is `len(reason) < 2`, the error text says "2 to 4096 characters" and USAGE says "at least 2 characters"; no code was changed.

Options: (a) the PO rules the minimum is 2 characters and ticket 04's text changes to match (code stays as is); (b) the PO rules 3 and the tester changes `r1`..`r4` to reasons of 3 or more characters, then the builder changes `< 2` to `< 3`, both strings, and adds the `depth s1 lighten ab` usage-error test.

**Answer:**

Option (a): the minimum is 2 characters. Leave `depth.py` as it is (`len(reason) < 2`, its error text and USAGE). Ticket 04's "at least 3 characters" is overruled by this answer; record that in the Answer. Do not add the `depth s1 lighten ab` usage-error test. If a boundary test is wanted, use a 1-character reason, which must be a usage error.

**Review fixes (round 2, reason minimum)**: the round 2 major asked for `len(reason) < 3`. I disagree, on the product owner's ruling (see `## Consulted`): the reason minimum is 2 characters, and ticket 04's "at least 3 characters" is overruled by it. The acceptance test `test_remove_and_add_walk_the_ladder_by_block` uses reasons `r1` to `r4`, which a 3-character minimum would fail. `depth.py` (check, error text, USAGE) is unchanged, and the `depth s1 lighten ab` test is not added. The 1-character boundary is already covered: `test_a_missing_reason_an_unknown_story_block_or_action_is_a_usage_error` in `tests/py/test_depth.py` has `("s1", "lighten", "a")`, which must be a usage error. No code changed. Proof, run fresh: `test_depth.py` 23 OK, `test_story_review.py` 16 OK, `test_lint_conductor_text.py` 15 OK, `test_conductor_package.py` 6 OK, `test_golden.py` 14 OK, the `python3 -c` check printed `True True`.

Handoff: 04 is resolved with the reason minimum settled at 2 characters by the PO; the depth command, floor and `story_depth` state stand as built, with no code change.
