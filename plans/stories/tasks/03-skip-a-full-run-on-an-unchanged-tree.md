# Skip a full gate run on an unchanged tree, and count it in the eval

Type: task
Status: open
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

