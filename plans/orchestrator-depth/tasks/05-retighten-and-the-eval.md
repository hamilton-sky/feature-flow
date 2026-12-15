# Put a failing lightened story back to its planned depth, and count depth in the eval

Type: task
Status: resolved
Blocked by: 04
Test first: yes
Level: 3
Story: depth-command
Floor: allow flow-edit
Builder: backend
Acceptance: python3 -m unittest discover -s plans/orchestrator-depth/acceptance -p "test_story_5_*.py" -v
Touches: feature_flow/conductor/depth.py, feature_flow/conductor/stories.py, feature_flow/conductor/checkpoint.py, feature_flow/conductor/schedulers/batch.py, feature_flow/conductor/phases/final.py, feature_flow/commands/eval_counts.py, feature_flow/commands/evaluate.py, tests/py/test_depth.py, tests/py/test_evaluate.py

The re-tighten and the eval (spec.md, Story 5).

- **`depth.retighten(c, story, source)`** (in `depth.py`): when the story's depth in force differs from its planned one, set the `story_depth` pair back to the planned depth and log `DEPTH <story> <from>-><to> re-tighten: <source>`; when it is already the planned depth, do nothing and log nothing. `source` is one of `quick check`, `full run`, `story review`, `acceptance`.
- **Where it is called**, one call each, with the story of the failing ticket: a story ticket's quick check or other per-ticket check failing (`BatchScheduler.judge_batch`'s failure branch, and the send-back of a story ticket built alone in `Build.judge`); the story-end full run, Done when or ticket acceptance failing (`checkpoint.run`'s three `reopen` paths); a failing story review (`stories.failed`); the final acceptance failing (`feature_flow/conductor/phases/final.py`, where `ACCEPT-FAIL` is logged): every story whose depth differs from its planned one. A failure outside a story changes nothing.
- **The eval.** `eval_counts.counts` (events only) gains `depth_retightens` (the `DEPTH` events whose reason starts `re-tighten:`) and `level3_stories` (the `STORY-LEVEL3` events). `evaluate.py` adds `depth_changes` to `totals`: a list of `{story, from, to, reason}` read from the `DEPTH` events' detail (`<story> <from>-><to> <reason>`), in log order, re-tightens included; `[]` and zeros for a run without any. `eval_counts.line` shows `depth changes N (re-tightened M), stories with a level 3 ticket K` when any is non zero, and the line for a run with none is what it is today. Read what the log keeps: `report.py`'s row is `(ticket, event, detail)`; check how `evaluate.py` splits an event name from its detail before relying on the detail text.
- Tests, each failing first. `tests/py/test_depth.py` (new in ticket 04, extended here): a story lightened to `light` whose quick check fails is `strict` again with the `DEPTH ... re-tighten: quick check` line, and is rebuilt; the same for a red full run, a failing story review and a failing final acceptance; a story that was never lightened logs no `DEPTH`. `tests/py/test_evaluate.py`: `totals` holds `depth_changes`, `depth_retightens`, `level3_stories` from a log with those events, and none of them changes another total for a log without them.

`depth.py` stays under 400 lines; `checkpoint.py` (177) and `batch.py` (227) get at most a call each.

## Not in this ticket

- Rebuilding onward from the failing ticket: ticket 03 (this ticket adds one call beside its changes).
- The `depth` command and the floor: ticket 04. `drive --depth`: ticket 06.
- Other eval fields, the report command or `docs/` (ticket 07).

## Done when

- `test_depth.py` and `test_evaluate.py` print `OK`, with a re-tighten test for each of the four sources.
- `test_story_drive.py`, `test_story_review.py` and `test_checkpoint_drive.py` print `OK` (the calls change nothing for a story that was not lightened).
- `test_conductor_package.py` prints `OK`.

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_depth.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_evaluate.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_story_drive.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_story_review.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_checkpoint_drive.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
```

## Reference

- spec.md § Story 5, Design (log events)
- `feature_flow/commands/eval_counts.py`, `feature_flow/commands/evaluate.py` (the run counts), `feature_flow/commands/report.py` (log rows), `feature_flow/conductor/phases/final.py`, `tests/py/test_evaluate.py`

## Answer

**Built**: `depth.py` (`retighten`, `retighten_ticket`, `retighten_all`); calls in `stories.failed` (story review), `checkpoint.run` (its three reopen paths, source `full run`), `schedulers/batch.py` `judge_batch` failure branch (`quick check`); `eval_counts.py` (`counts` gains `depth_retightens`, `level3_stories`; new `depth_changes(rows)`; `line` adds the depth part), `evaluate.py` (totals `depth_changes`, counts fed with event and detail); tests `tests/py/test_depth.py` (`Retighten`: one test per source, plus never lightened and the planned-depth target) and `tests/py/test_evaluate.py` (existing counts expectations extended, `DepthTotalsTests`).
Extra file: feature_flow/conductor/schedulers/end.py - the `ACCEPT-FAIL` log line lives there (`check_acceptance`), not in `phases/final.py`, so the final-acceptance call is one line there.

**Proof**: `test_depth.py` OK (17); `test_evaluate.py` OK (21); `test_story_drive.py` OK (16); `test_story_review.py` OK (16); `test_checkpoint_drive.py` OK (12); `test_conductor_package.py` OK (6); `test_golden.py` OK (14); acceptance `test_story_5_*.py` OK (8); Smoke passed.

**Decisions**: the re-tighten sets the `story_depth` pair to the planned depth and does nothing when equal or when the story has no planned depth. Per-ticket failures in a story all log source `quick check`, any of the three checkpoint reopen paths `full run`. `eval_counts.counts` takes each event as its name or `name detail` (evaluate passes both) so a re-tighten can be told from a change. A failure outside a story changes nothing (`retighten_ticket` returns for a ticket with no story).

**Shortcuts taken**: the send-back of a story ticket built alone in `Build.judge` (`phases/build.py`) does not call re-tighten: build.py is outside `Touches:`, and only one extra file is allowed (used for `end.py`). A story ticket built alone (after a reopen) that fails there keeps its lighter depth until another failure source fires; the story review and the story-end run still re-tighten. Worth a call there if the plan allows build.py.

**For later tickets**: 06 only needs `depth.run` for `drive --depth` (no change to re-tighten). 07 documents the `depth_changes`, `depth_retightens` and `level3_stories` totals and the `DEPTH ... re-tighten: <source>` line.

Handoff: re-tighten is in at the story review, the story-end run, the story's quick check and the final acceptance, and the eval counts depth; the `Build.judge` send-back of a story ticket built alone is not covered (build.py is outside Touches). Ticket 06 adds `drive --depth` and the call timeout; nothing here changes for it.

**Rebuild fix**: in `schedulers/batch.py` `judge_batch`, the re-tighten with source `quick check` now runs only when the failure's source starts with `gate` (the quick check). A footprint, floor guard, Done when or batch failure is not a quick check and, as spec.md Story 5 lists the sources, no longer re-tightens or logs a false `quick check` source. New test `test_a_footprint_failure_is_not_a_quick_check_failure_and_does_not_re_tighten` in `tests/py/test_depth.py` (test commit first, failed on the old code). Proof: `test_depth.py` OK (18), `test_evaluate.py` OK (21), `test_story_drive.py` OK (16), `test_story_review.py` OK (16), `test_checkpoint_drive.py` OK (12), `test_conductor_package.py` OK (6), `test_golden.py` OK (14), acceptance story 4 (12), 5 (8) OK; Smoke passed. This narrows the ticket's text ("or other per-ticket check") to the spec's list; a human may widen it.

## Rebuild

ticket 04 failed (acceptance tests); this ticket was built on it and is built again

## Review findings (round 1, floor guard)

floor guard: the diff weakens the bar instead of meeting it
ticket-edit: plans/orchestrator-depth/tasks/06-drive-timeout-and-depth.md: only your own ticket, map.md and learnings.md may change
if a finding is intended, the ticket needs a line like: Floor: allow <category>

**Review fixes (round 2)**: the floor-guard finding (`ticket-edit` on ticket 06's file) came from an earlier rebuild committing ticket 06 after this ticket's fix commit e3b2356, so one range held two ticket files. This commit touches only this ticket's file; no code changed. Proof, run fresh: `test_depth.py` 18 tests OK, `test_evaluate.py` 21 OK, `test_story_drive.py` 16 OK, `test_story_review.py` 16 OK, `test_checkpoint_drive.py` 12 OK, `test_conductor_package.py` 6 OK.

Handoff: 05 is resolved with no code change; 06 follows in its own commit.

## Review findings (round 2, checkpoint, story review of depth-command)

FEATURE (story depth-command, tickets 04, 05, 06)
- tickets met: 04, 06 | NOT MET: 05: "Where it is called ... the send-back of a story ticket built alone in `Build.judge`". No retighten call exists on that path.

1. major feature_flow/conductor/phases/build.py (ticket 05): `Build.judge` has two `ws.send_back(source, report, kind="check")` paths for a story ticket built alone: after `buildchecks.walk` fails, and after the level 3 `Gate`, `DoneWhen` and `TicketAcceptance` run fails. Neither calls `depth.retighten_ticket`. A lightened story whose ticket fails its own quick check on the non-batch path stays lightened. Add `depth.retighten_ticket(ws, ws.ticket(), "quick check")` before the send-back on the `walk` failure path, and a test in `test_depth.py` for a story ticket built alone. The ticket's Touches do not include `phases/build.py`; it may be named as an Extra file or Touches widened. (no rule)
2. minor feature_flow/conductor/depth.py (ticket 04): the ticket says the reason is "at least 3 characters"; code and USAGE accept 2 (`len(reason) < 2`). Make it 3, or settle the number with the spec. (no rule)
3. minor feature_flow/conductor/depth.py and feature_flow/commands/eval_counts.py (tickets 04, 05): the eval counts a re-tighten by reason text starting `re-tighten:`; a caller's `depth s lighten re-tighten: x` reason is counted as a re-tighten. Reject a reason that starts with `re-tighten:`, or count from a distinct marker. (no rule)
4. minor feature_flow/conductor/depth.py (ticket 04): `floor` uses `stories.level3` (declared Level: 3 included) while `effective` uses only `storylevel.of_story` (recorded). Use one source for both. (no rule)
5. minor feature_flow/conductor/schedulers/batch.py (ticket 05): the re-tighten guard is a string-prefix match `failure[0].startswith("gate")`. Name the source constants or comment why Done when and acceptance failures are excluded. (no rule)

STATUS: fail
EVIDENCE: `python3 -m unittest discover -s tests/py -p "test_depth.py"` printed "Ran 18 tests ... OK". `grep -n retighten feature_flow/conductor/phases/build.py` and `git diff 792e590..HEAD --stat` show no change to `phases/build.py`.
REVIEW: FAIL

=== SECOND REVIEWER ===
FEATURE (story depth-command, diff 792e590..HEAD, tickets 04, 05, 06)
- tickets met: 04, 05, 06. NOT MET: none.

1. major feature_flow/conductor/depth.py (ticket 04, interacts with ticket 01's stories.begin_review): on a story with a level 3 ticket, `depth <story> lighten` from strict is accepted and logged as `DEPTH s1 strict->light ...`, but `effective()` forces light or lightest on such a story back to strict, so the review still runs strict and the lightening does nothing, yet it counts in `depth_changes`, and a later failure logs a spurious re-tighten. `test_a_level_3_story_never_goes_to_lightest` checks only printed lines. Fix: refuse any lightening of a story with a level 3 ticket, naming a floor such as `level-3-story`, since Story 1 says such a story is always reviewed at strict; test the actual review depth. (no rule)
2. minor feature_flow/conductor/depth.py (ticket 04): reason minimum is 2 in code and USAGE; the ticket says 3. (no rule)
3. minor feature_flow/commands/drive.py (ticket 06): `call_timeout` treats a negative `FLOW_GATE_TIMEOUT` like 0 (30). Harmless. (no rule)

STATUS: fail
EVIDENCE: ran Done when commands for 04-06 and acceptance stories 4-6: test_story_4 OK (12), test_story_5 OK (8), test_story_6 1 failure (skill wording owed by ticket 07). `FLOW_GATE_TIMEOUT=10 python3 -m feature_flow drive orchestrator-depth --print-timeout` printed `CALL-TIMEOUT 2100`.
REVIEW: FAIL

## Ask: po

Round 2 finding 1 (second reviewer) asks to refuse any lightening of a story with a level 3 ticket (floor `level-3-story`), because `effective()` forces such a story to strict. The acceptance test `plans/orchestrator-depth/acceptance/test_story_4_the_orchestrator_changes_depth_inside_the_floor.py::test_a_story_with_a_level_3_ticket_never_goes_below_light` demands the opposite: on a level 3 story at strict, `depth s1 lighten` must print `DEPTH s1 strict->light one step` (exit 0), and only the next step (light->lightest) is refused with a floor. Spec Story 4 says "a story with a level 3 ticket never goes below `light`"; spec Story 1 says such a story is "reviewed at `strict`" whatever commands.md says. The two conflict, and acceptance tests may not be changed.

What I checked: depth.py `floor`/`effective`, the acceptance test lines 68-79, spec lines 34 and 59.

Options:
1. Keep the acceptance behaviour (lighten to `light` accepted for a level 3 story) and make `effective()` honour it: a level 3 story's review runs at the depth in force down to `light`, never lightest. Then Story 1's "light in commands.md is reviewed strict" applies only to the planned depth, not to an orchestrator change. Needs the spec line 34 reading settled.
2. Refuse the lightening (the reviewer's fix): needs the acceptance test for story 4 changed by the tester, and Story 4's "never below light" reworded.
3. Keep the code as is, but do not log or count the no-op change (log it as `no effect`): the lightening is refused with `no effect now`-style wording; also breaks the acceptance test's first assertion.

The other fixes (build.py quick-check re-tighten with `Extra file: feature_flow/conductor/phases/build.py`, reason minimum, `re-tighten:` reason rejection, the `gate` constant) are not started; they wait for the answer.

## Consulted (po)

**Question:**

Round 2 finding 1 (second reviewer) asks to refuse any lightening of a story with a level 3 ticket (floor `level-3-story`), because `effective()` forces such a story to strict. The acceptance test `plans/orchestrator-depth/acceptance/test_story_4_the_orchestrator_changes_depth_inside_the_floor.py::test_a_story_with_a_level_3_ticket_never_goes_below_light` demands the opposite: on a level 3 story at strict, `depth s1 lighten` must print `DEPTH s1 strict->light one step` (exit 0), and only the next step (light->lightest) is refused with a floor. Spec Story 4 says "a story with a level 3 ticket never goes below `light`"; spec Story 1 says such a story is "reviewed at `strict`" whatever commands.md says. The two conflict, and acceptance tests may not be changed.

What I checked: depth.py `floor`/`effective`, the acceptance test lines 68-79, spec lines 34 and 59.

Options:
1. Keep the acceptance behaviour (lighten to `light` accepted for a level 3 story) and make `effective()` honour it: a level 3 story's review runs at the depth in force down to `light`, never lightest. Then Story 1's "light in commands.md is reviewed strict" applies only to the planned depth, not to an orchestrator change. Needs the spec line 34 reading settled.
2. Refuse the lightening (the reviewer's fix): needs the acceptance test for story 4 changed by the tester, and Story 4's "never below light" reworded.
3. Keep the code as is, but do not log or count the no-op change (log it as `no effect`): the lightening is refused with `no effect now`-style wording; also breaks the acceptance test's first assertion.

The other fixes (build.py quick-check re-tighten with `Extra file: feature_flow/conductor/phases/build.py`, reason minimum, `re-tighten:` reason rejection, the `gate` constant) are not started; they wait for the answer.

**Answer:**

Option 1, and the code is wrong. Keep the acceptance behaviour: `depth s1 lighten` on a level 3 story at `strict` prints `DEPTH s1 strict->light one step` and exits 0. Only light->lightest is refused, with a `floor` named.

Make `effective()` follow this order:
- No `depth` call on the story: the planned depth, raised to `strict` if the story has a level 3 ticket (Story 1's rule, planned depth only).
- An orchestrator `depth` entry on the story: that depth, clamped so a level 3 story is never below `light`. A story with no level 3 ticket has no clamp beyond the safety floor.

Details for the builder:
- `from` in the log must be the depth in force. For a level 3 story planned `light` or `lightest` with no `depth` call that is `strict`; a first `lighten` reads `strict->light`, and `add` from `light` goes back to `strict`.
- The change must be real: the story review must actually run at `light` (one reviewer) after the change, so the logged DEPTH line is true in the eval. Test the real review depth.
- Re-tighten returns to the planned depth as `effective()` computes it (`strict` for a level 3 story). Story 5 unchanged.
- Reviewer's round 2 finding 1: decline it. Do not refuse the lightening, and do not log a `no effect` variant.
- Proceed with the other fixes: quick-check re-tighten in Build.judge with the extra file build.py, reason minimum, `re-tighten:` reason rejection, `gate` constant.

## Answer (round 3)

**Built**: `feature_flow/conductor/depth.py` (`planned` raises light/lightest to strict for a level 3 story; `current`/`effective` are one function: the orchestrator's depth clamped to at least `light` for a level 3 story, else the planned one; `floor` and these now use the one source `stories.level3`; reason starting `re-tighten:` is refused; constant `QUICK_CHECK`), `feature_flow/conductor/schedulers/batch.py` (uses `depth.QUICK_CHECK` instead of the bare `"gate"`), `feature_flow/conductor/phases/build.py` (quick-check re-tighten in `Build.judge`), `tests/py/test_depth.py`.
Extra file: feature_flow/conductor/phases/build.py - `Build.judge` send-back of a story ticket built alone needs the `depth.retighten_ticket(..., "quick check")` call (round 2 finding 1).

**Proof** (run fresh): `test_depth.py` 23 tests OK (test commit c8e477e failed first on 4); `test_evaluate.py` 21 OK; `test_story_drive.py` 16 OK; `test_story_review.py` 16 OK; `test_checkpoint_drive.py` 12 OK; `test_conductor_package.py` 6 OK; `test_golden.py` 14 OK; acceptance `test_story_[45]_*.py` 20 OK; Smoke parse OK; depth.py 147 lines, build.py 161.

**Decisions**: PO ruling (option 1, code wrong): no `depth` call -> planned depth raised to strict for a level 3 story; with a `depth` entry -> that depth, never below `light` for a level 3 story. `from` in the log is the depth in force (a level 3 story planned light reads `strict->light` on the first lighten). Re-tighten returns to `planned()` (strict for a level 3 story). Tests check the real review (not `... pair`, no second reviewer in the prompt). The build.py call is guarded by the same `depth.QUICK_CHECK` prefix as batch.py, so a footprint or other failure is not logged as a quick check. The reason minimum stays 2: acceptance tests use `r1`-style reasons, so 3 would break them.

**Shortcuts taken**: none.

**Review fixes**: finding 1 (build.py quick-check re-tighten): done, with a test for a story ticket built alone. Finding 2 (reason minimum 3): kept at 2, acceptance tests use two-character reasons. Finding 3 (`re-tighten:` reason): refused with a Stop. Finding 4 (one level 3 source): `stories.level3` for `floor`, `planned`, `current`. Finding 5 (the `gate` prefix): named constant `depth.QUICK_CHECK`. Second reviewer's finding 1 (refuse any lightening of a level 3 story): declined, per the PO ruling: acceptance story 4 and the PO require `strict->light` accepted for a level 3 story, only light->lightest refused; the change is made real instead.

**For later tickets**: none.

Handoff: re-tighten covers every source including the story ticket built alone; a level 3 story can be lightened to `light` and is then really reviewed by one reviewer. Ticket 06 and 07 are unaffected.

## Rebuild

ticket 04 failed (story review of depth-command); this ticket was built on it and is built again

## Answer (round 4)

**Built**: no code change. The ticket was reopened only because story review round 2 failed on ticket 04's reason length (minimum 2 or 3 characters), which the product owner settled at 2 with no code change. Ticket 05's code is as built in round 3.

**Proof** (run fresh): `test_depth.py` 23 tests OK; `test_evaluate.py` 21 OK; `test_story_drive.py` 16 OK; `test_story_review.py` 16 OK; `test_checkpoint_drive.py` 12 OK; `test_conductor_package.py` 6 OK. The whole suite is left to the conductor's gate.

**Decisions**: none new. **Shortcuts taken**: none. **For later tickets**: none.

Handoff: 05 is resolved with no code change; re-tighten covers every source and the eval counts depth, and ticket 04's reason minimum stands at 2 as the PO settled.
