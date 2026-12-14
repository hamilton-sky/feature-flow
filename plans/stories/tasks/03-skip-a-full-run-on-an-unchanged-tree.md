# Skip a full gate run on an unchanged tree, and count it in the eval

Type: task
Status: resolved
Blocked by: 02
Test first: yes
Level: 3
Story: cheaper-checks
Floor: allow flow-edit
Builder: backend
Acceptance: python3 -m unittest discover -s plans/stories/acceptance -p "test_story_5_*.py" -v
Touches: feature_flow/conductor/buildchecks.py, feature_flow/conductor/gateskip.py, feature_flow/conductor/phases/test.py, feature_flow/commands/evaluate.py, feature_flow/commands/eval_counts.py, tests/py/test_gate_skip.py, tests/py/test_evaluate.py, tests/py/test_tester_drive.py, tests/py/test_checkpoint_drive.py, tests/py/golden/, tests/py/test_buildchecks.py, tests/py/test_gate.py, tests/py/test_quick_gate.py, tests/py/test_gate_note.py, tests/py/test_standard.py, tests/py/test_conductor.py, tests/py/test_ticket_acceptance.py, tests/py/test_interpreter_ticket.py, tests/py/test_report.py

The conductor ran the whole suite three times in a row on one commit. Make a full run that has already passed at this exact tree not run again (spec.md, Story 5, Story 7, Decisions on the unchanged-tree skip). This is a correctness boundary: a skip on a tree that changed lets a red change through, so every negative case below needs a test.

- The gate-skip code lives in `feature_flow/conductor/gateskip.py` (new): `key(c, changed)` (the `<commit> <digest>` pair), `record(c, changed)`, `clear(c)` and `unchanged(c, changed)` (true when the key matches and the tree is clean). `buildchecks.py` is 368 lines and the size test fails a conductor module at 400, so ticket 02 plus this ticket may grow `buildchecks.py` by at most 8 lines here: only the calls into `gateskip`. The size test (`tests/py/test_conductor_package.py`) is not changed.
- In `gateskip.py`, called from `buildchecks.py`, after a full gate run passes, record in the run state a key `gate_green` holding `<commit> <digest>`: the commit is `git.head` of the workspace's folder, the digest is a sha256 of the `commands.md` text (as `Gate` reads it, in the workspace's folder) and the sorted `changed` list the run was given (empty when none). A failed full run clears the key. A quick run never touches it. Record it beside `record_gate`, in the state view the workspace already has (`c.st`), so a lane has its own.
- `Gate.run`, when it is not quick: before running, compute the same pair now; when the key matches and `git.changes(cwd=<folder>)` is empty (clean tree, untracked files included), do not run the gate: log `GATE-SKIP-UNCHANGED <first 12 characters of the commit>`, call `record_gate(c, True, False, <commit>)` so the reviewers' `gate_note` still says the whole Test command passed at that commit, and return `(None, "", [])`. No `GATE-FULL` or `GATE-PASS` line is logged for a skipped run.
- `Test.judge` in `feature_flow/conductor/phases/test.py` runs the gate through the same path instead of calling `checks.gate` directly, so the tester's gate and the checkpoint's gate at one commit are one suite. Keep its `TEST-GATE-PASS`, `TEST-GATE-FAIL` and the note it builds from a failure; a skipped run counts as passed.
- Tests in `tests/py/test_gate_skip.py` (new), each against a real `Repo` and a Test command that appends a line to a file outside the tree (so a run can be counted): a second full run at the same commit is skipped and logged and the counter file has one line; a new commit, an untracked file, a change to `commands.md`, a different `changed` list, and a failed run in between each make the next run happen; a quick run does not satisfy a full run; the tester's gate followed by the checkpoint's at one commit runs the suite once. Update `tests/py/test_tester_drive.py`, `tests/py/test_checkpoint_drive.py` and `tests/py/golden/` only where an existing run now skips a repeat.
- `feature_flow/commands/eval_counts.py` (new) holds the new counts, so `evaluate.py` (680 lines; `tests/py/test_layout.py` fails a module at 700) gains at most 6 lines: `counts(events)` returns `stories` (the number of `STORY-DONE` events), `full_runs_skipped` (`GATE-SKIP-UNCHANGED`) and `quick_checks` (`GATE-QUICK`), each 0 when the log has none, and `line(counts)` returns `  stories N, quick checks N, full runs skipped as unchanged N`, or an empty string when all three are 0. `run_summary` in `evaluate.py` adds `counts(...)` to its totals and `render` adds `line(...)` when it is not empty, so an existing run's text is as before. `tests/py/test_evaluate.py` feeds a log with the three events and checks the totals and the line, and a log without them.

## Not in this ticket

- Logging `STORY-DONE`: ticket 06 (this ticket only counts it).
- Skipping the per-ticket quick gate, test first or Done when checks: they are not full runs.
- Persisting a skip across a reset or a new run: the key lives in the run state, as `gate_at` does.

## Done when

- `test_gate_skip.py`, `test_evaluate.py` (it holds the `eval_counts` cases), `test_tester_drive.py`, `test_checkpoint_drive.py` and `test_gate_note.py` print `OK` (run one at a time with `python3 -m unittest discover -s tests/py -p "<file>"`); the reviewer's gate note is unchanged.
- Every test that counts suite runs or reads `GATE-FULL`, `GATE-PASS`, `TEST-GATE-*` or `gate_at` still passes: `test_buildchecks.py`, `test_golden.py`, `test_golden_flow.py`, `test_gate.py`, `test_quick_gate.py`, `test_standard.py`, `test_conductor.py`, `test_ticket_acceptance.py`, `test_interpreter_ticket.py` and `test_report.py` print `OK` (found by grepping `tests/py` for those events; they are in Touches so a run that now skips a repeat can be updated, and `golden/` with them).
- `test_conductor_package.py` prints `OK` (no conductor module reaches 400 lines) and `test_layout.py` prints `OK` (`feature_flow/commands/evaluate.py` stays under the 700 line limit; it is 680 now).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_layout.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_gate_skip.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_evaluate.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_tester_drive.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_checkpoint_drive.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_gate_note.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_buildchecks.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_golden.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_golden_flow.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_gate.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_quick_gate.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_standard.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_conductor.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_ticket_acceptance.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_interpreter_ticket.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_report.py"
prints OK
```

## Reference

- spec.md § Story 5, Story 7, Decisions (Unchanged-tree skip), Risks
- `feature_flow/conductor/buildchecks.py` (`record_gate`, `gate_note`, `Gate`), `feature_flow/conductor/phases/test.py` (`Test.judge`), `feature_flow/conductor/checkpoint.py` (`run`, `due`), `feature_flow/commands/evaluate.py` (`run_summary`, `render`), `tests/py/test_layout.py`, `feature_flow/infra/git.py` (`changes`, `head`)

## Answer

**Built**: `feature_flow/conductor/gateskip.py` (new: `key`, `record`, `clear`, `unchanged`), `feature_flow/conductor/buildchecks.py` (+8 lines, now 376: the skip before the run, `record`/`clear` after it, full runs only), `feature_flow/conductor/phases/test.py` (`Test.judge` runs `buildchecks.Gate(quick=False).run(ws)`; keeps `TEST-GATE-PASS`/`FAIL` and the failure note), `feature_flow/commands/eval_counts.py` (new: `counts`, `line`), `feature_flow/commands/evaluate.py` (+3 lines, now 683), `tests/py/test_gate_skip.py` (new, 11 tests), `tests/py/test_evaluate.py` (`CountsTests`), `tests/py/golden/` (8 files re-recorded). Test-only commit: `test(stories): 03 failing test`.

**Proof**: each run fresh with `python3 -m unittest discover -s tests/py -p "<file>"`: test_gate_skip 11 OK, test_evaluate 19 OK (then 19 OK after the line fix), test_tester_drive 16 OK, test_checkpoint_drive 12 OK, test_gate_note 9 OK, test_buildchecks 19 OK, test_gate 29 OK, test_quick_gate 7 OK, test_standard 18 OK, test_conductor 19 OK, test_ticket_acceptance 6 OK, test_interpreter_ticket 9 OK, test_report 9 OK, test_golden 14 OK (after `--record`), test_golden_flow 5 OK, test_conductor_package 6 OK, test_layout 7 OK. `plans/stories/acceptance` test_story_7: 4 OK. Smoke command and `tests/stdlib_imports.py` pass. The whole Test command: left to the conductor's gate.

**Decisions**: the digest is sha256 of the commands.md text, a separator and the sorted changed list. `unchanged` reads the key live, so a commit, an untracked or modified file, other commands text or another changed set all miss. `eval_counts.line` reads only its three keys, so `render` can pass the whole totals dict. `counts` takes event names. Golden re-recording changed only: the tester's gate now logs `GATE-FULL` and `GATE-PASS` (it goes through `Gate`) in 2 recordings, and the `gate_green` state key appears in 8, one `gate_at` key in 1.

**Shortcuts taken**: none.

**For later tickets**: the batch and lane gates (`schedulers/batch.py`, `lane.py`) call `checks.gate` directly and are not skipped. A skipped `Gate.run` does not set `c.gate_passed`, so a Done when check that would reuse it runs its command again. `tests/py/timings.json` has no `test_gate_skip` entry (outside Touches). No `test_story_5_*` acceptance file exists in the tree.

## Review findings (round 1, acceptance tests)

the acceptance tests this ticket's `Acceptance:` line maps to it fail: `python3 -m unittest discover -s plans/stories/acceptance -p "test_story_5_*.py" -v`. the tester wrote them from spec.md, so make them pass; you cannot change them. if one asks for something spec.md does not say, add `## Ask: po` naming the test and the spec line, and stop. the last lines:


----------------------------------------------------------------------
Ran 0 tests in 0.000s

NO TESTS RAN

## Ask: po

The Acceptance line cannot pass: `python3 -m unittest discover -s plans/stories/acceptance -p "test_story_5_*.py" -v` prints `Ran 0 tests` and `NO TESTS RAN`, because no `test_story_5_*.py` file exists under `plans/stories/acceptance/`. The files there cover Stories 1, 2, 3, 4, 6 and 7 and `test_edge_cases.py`. The tester wrote none for Story 5 (spec.md, Story 5, the unchanged-tree skip), saying the spec named no interface for it. I cannot add or change acceptance tests, and I changed no code for this.

What I checked: the directory listing above, and the ticket's own tests (`tests/py/test_gate_skip.py`, 11 tests, and `CountsTests` in `tests/py/test_evaluate.py`), which cover every negative case the ticket lists. Story 7's acceptance test (4 tests) passes.

Question: how is Story 5 checked? Options:
1. The tester writes `test_story_5_*.py` now that `feature_flow/conductor/gateskip.py` exists (its interface is `key`, `record`, `clear`, `unchanged`), and the Acceptance line then runs real tests.
2. Story 5 is checked by the ticket's unit tests only, and the ticket's Acceptance line is dropped or replaced by the plan's owner.

## Consulted (po)

**Question:**

The Acceptance line cannot pass: `python3 -m unittest discover -s plans/stories/acceptance -p "test_story_5_*.py" -v` prints `Ran 0 tests` and `NO TESTS RAN`, because no `test_story_5_*.py` file exists under `plans/stories/acceptance/`. The files there cover Stories 1, 2, 3, 4, 6 and 7 and `test_edge_cases.py`. The tester wrote none for Story 5 (spec.md, Story 5, the unchanged-tree skip), saying the spec named no interface for it. I cannot add or change acceptance tests, and I changed no code for this.

What I checked: the directory listing above, and the ticket's own tests (`tests/py/test_gate_skip.py`, 11 tests, and `CountsTests` in `tests/py/test_evaluate.py`), which cover every negative case the ticket lists. Story 7's acceptance test (4 tests) passes.

Question: how is Story 5 checked? Options:
1. The tester writes `test_story_5_*.py` now that `feature_flow/conductor/gateskip.py` exists (its interface is `key`, `record`, `clear`, `unchanged`), and the Acceptance line then runs real tests.
2. Story 5 is checked by the ticket's unit tests only, and the ticket's Acceptance line is dropped or replaced by the plan's owner.

**Answer:**

Option 1. Story 5 is checked by acceptance tests, so the Acceptance line stays as written. The tester writes `plans/stories/acceptance/test_story_5_*.py` from spec.md. The builder changes no code and does not drop or reword the Acceptance line. Ticket 03 stays open until that file exists and passes.

The tests drive the observable behaviour in a throwaway repo, as the spec's Acceptance tests section says (a plan of `Story:` tickets, reading the conductor lines and the run log). They do not import `gateskip`. They cover:
- a second full run at the same clean commit with the same `commands.md` and changed set logs `GATE-SKIP-UNCHANGED <12 chars>` and no `GATE-FULL`, and the reviewer's gate note still says the whole Test command passed;
- a new commit, a dirty tree, a changed `commands.md` or a failed run in between each make the next full run happen;
- the tester's gate and the checkpoint's gate at one commit run the suite once.

Option 2 would drop a check the spec promises (Story 5 and the map's bar line "a second full run on an unchanged tree is skipped and logged"). That would be a scope cut, and it is not mine to approve. The ticket's unit tests stay as extra coverage.

The product owner ruled the test wrong: leave it failing and finish the rest. The tester changes it once this ticket is resolved.

## Answer (final, after the po ruling)

**Po ruling**: the missing `test_story_5_*.py` acceptance tests are the tester's to write; the po ruled the Acceptance test wrong (see `plans/stories/decisions.md`), so it is left failing here (Ran 0 tests) and goes back to the tester once this ticket is resolved. I changed no code for it and did not touch the Acceptance line.

**Proof (re-run fresh)**: every file of the check block run one at a time with `python3 -m unittest discover -s tests/py -p "<file>"` printed OK: test_conductor_package 6, test_layout 7, test_gate_skip 11, test_evaluate 19, test_tester_drive 16, test_checkpoint_drive 12, test_gate_note 9, test_buildchecks 19, test_golden 14, test_golden_flow 5, test_gate 29, test_quick_gate 7, test_standard 18, test_conductor 19, test_ticket_acceptance 6, test_interpreter_ticket 9, test_report 9. The earlier Built, Decisions, Shortcuts and For later tickets text stands.

## Review findings (round 2, pair review)

Reviewed 505c56acad72..8749feacee12 (END is HEAD, nothing later skipped). Ticket read without its Answer. Level 3 probe: inputs probed were the gate_green key (commit, commands.md text, changed list), the working tree state (tracked, untracked, ignored), the quick/full flag, a failed or aborted run, and the evals event names.

QUALITY
1. major feature_flow/conductor/gateskip.py (record, called from buildchecks.py Gate.run): a passing full run is recorded without checking that the tree was clean. A full run on a dirty tree (an uncommitted or untracked change the suite passed with) writes gate_green as "<HEAD> <digest>". If the dirty change is then discarded (git checkout/clean), the tree is clean at that HEAD with the same key, so the next full run is skipped and logged GATE-SKIP-UNCHANGED, and the reviewers' gate note says the whole Test command passed at a commit whose clean tree was never run. This is the red-change-passes-through case the ticket calls the boundary. - In Gate.run, call gateskip.record only when git.changes(cwd=_folder(c)) is empty after the run (otherwise clear the key), and add a test: full run green on a dirty tree, discard the change, next full run must run. (no rule)
2. minor feature_flow/commands/evaluate.py render: eval_counts.line(t) is computed twice - assign it once (this costs no extra line). (no rule)
3. minor feature_flow/conductor/buildchecks.py Gate.run: git.head is called twice on the skip path; read it once. (no rule)

Checked and fine: key covers commit + commands.md text + sorted changed; a failed full run clears it; a quick run never records or clears it; Test.judge now goes through Gate.run, with TEST-GATE-PASS/FAIL and the failure note kept; skipped runs return (None, "", []) and record_gate keeps the gate note; eval_counts keys default to 0 and line ignores other totals keys; buildchecks.py grew 8 net lines as the ticket allows.

STATUS: fail
EVIDENCE: git diff --stat 505c56a..8749fea and git diff of feature_flow/ read in full; reasoned from gateskip.record (no clean-tree check before writing gate_green) and gateskip.unchanged. Done when checks: MET (conductor) (17 checks passed; whole Test command passed at 8749feacee12). Story 5 acceptance file missing: not counted, per the product owner's ruling.
REVIEW: FAIL


SPEC
- test_gate_skip, test_evaluate, test_tester_drive, test_checkpoint_drive, test_gate_note print OK: MET - ran each one at a time; 11, 19, 16, 12, 9 tests, all OK; gate note unchanged (test_gate_note OK).
- test_buildchecks, test_golden, test_golden_flow, test_gate, test_quick_gate, test_standard, test_conductor, test_ticket_acceptance, test_interpreter_ticket, test_report print OK: MET - ran each one at a time, all OK.
- test_conductor_package and test_layout print OK: MET - both OK; buildchecks.py is 376 lines (368 + 8, within the allowance), evaluate.py 683 (+3, under 700).
- Acceptance line (test_story_5_*.py, Ran 0 tests): not counted; the product owner ruled it goes back to the tester (decisions.md, Consulted). Not a failure here.
- code vs ticket: gateskip.py key/record/clear/unchanged as specified; Gate.run skips on a matching key and clean tree (git.changes), logs GATE-SKIP-UNCHANGED + 12 chars, calls record_gate(c, True, False, commit), returns (None, "", []); full pass records, full fail clears, quick untouched; Test.judge goes through Gate(quick=False) and keeps TEST-GATE-PASS/FAIL and the failure note; eval_counts.counts/line as specified, evaluate.py wired in 3 lines. No defects found at level 3: every negative case (new commit, untracked, modified tracked, commands.md change, changed list, failed run, quick run, tester then checkpoint) has a test in test_gate_skip.py.
- scope: OK - code and tests all in Touches; goldens updated for the repeat/new log lines; plans/stories decisions.md, learnings.md, map.md are flow bookkeeping. Range stops at 8749fea (ticket's last commit = HEAD), nothing later skipped.
- test first: OK - 7cdd25c adds the failing test (conductor saw it fail); test_gate_skip.py would fail without gateskip.py/Gate.run change.

LEVEL: 3 (already level 3, no raise)
STATUS: done
EVIDENCE: for f in <the 17 Done when test files>; python3 -m unittest discover -s tests/py -p "$f.py" printed OK for all 17 (e.g. test_gate_skip: Ran 11 tests OK); git status clean.
REVIEW: PASS

## Answer (round 2 fixes)

**Review fixes**:
1. major (dirty-tree record): `gateskip.record` now writes `gate_green` only when `git.changes(cwd=<folder>)` is empty after the run, else it clears the key. Tests `test_a_green_run_on_a_dirty_tree_is_not_recorded_so_the_clean_tree_runs` (green run with an untracked file, file discarded, next full run runs, no `GATE-SKIP-UNCHANGED`) and `test_a_dirty_green_run_clears_an_older_key` added in `tests/py/test_gate_skip.py`; both failed before the fix (test-only commit `test(stories): 03 failing test`).
2. minor: `evaluate.render` computes `eval_counts.line(t)` once (684 lines, under 700).
3. minor: `Gate.run` reads `git.head` once on the skip path (`buildchecks.py` 377 lines, under 400). `key` returns an empty string when there is no head, and `unchanged` treats an empty key as no match.
4. minor, not done: `gate_passed` on a skip. It holds the set of gate parts that passed, which a skip does not know, so setting it would not be simple and could let a Done when check wrongly reuse a run. Left as before.

**Proof (fresh, one file at a time, all OK)**: test_gate_skip 13, test_evaluate 19, test_tester_drive 16, test_checkpoint_drive 12, test_gate_note 9, test_buildchecks 19, test_golden 14, test_golden_flow 5, test_gate 29, test_quick_gate 7, test_standard 18, test_conductor 19, test_ticket_acceptance 6, test_interpreter_ticket 9, test_report 9, test_conductor_package 6, test_layout 7; `tests/stdlib_imports.py` passes. The whole Test command: left to the conductor's gate. The Story 5 acceptance file stays with the tester per the po ruling.
