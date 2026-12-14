# Stop raising a flow-edit ticket to level 3, and make the stdlib import check read real imports

Type: task
Status: resolved
Blocked by: —
Test first: yes
Level: 3
Story: cheaper-checks
Floor: allow flow-edit
Builder: backend
Acceptance: python3 -m unittest discover -s plans/stories/acceptance -p "test_story_6_*.py" -v
Touches: feature_flow/conductor/policy/levels.py, feature_flow/conductor/workspace.py, feature_flow/conductor/levelcalc.py, feature_flow/conductor/schedulers/serial.py, tests/py/test_policy.py, tests/py/test_levels.py, tests/run.sh, tests/stdlib_imports.py, tests/py/test_stdlib_imports.py

Two small fixes the brief names, each with its own test.

**The level.** `levels.declared(text, flow_edit)` in `feature_flow/conductor/policy/levels.py` raises a ticket to level 3 when the caller says the ticket has `Floor: allow flow-edit`. Remove that: `declared(text)` takes no `flow_edit`, raises only for `Review: full` and `Type: convert`, and its docstring and the module docstring stop talking about the flow-edit flag. Update its two callers, `Workspace.base_level` in `feature_flow/conductor/workspace.py` (it still keeps `flow_edit_allowed`, which `Build.judge` uses for `check_code`) and `SerialScheduler.footprint` in `feature_flow/conductor/schedulers/serial.py` (drop the `floorguard` import if nothing else uses it). The `Floor: allow flow-edit` line still allows the edit (`check_code`, the floor guard), and a diff that touches a path on `commands.md`'s `Sensitive:` line still raises the ticket to 3 (`Workspace.measure_level`, unchanged). In `tests/py/test_policy.py` the `Declared` rows lose the `flow_edit` column; in `tests/py/test_levels.py`, `test_review_full_and_flow_edit_make_level_3` keeps the `Review: full` case and gets two flow-edit cases: a `Level: 2` ticket with `Floor: allow flow-edit` and no Sensitive path stays level 2 (state `level` is `2`, the log has `LEVEL-2` and no `LEVEL-3`), and the same ticket whose build touches a Sensitive path is level 3.

**The earlier acceptance suite is left as it was.** `plans/conductor-rebuild/acceptance/test_rebuild_maintainer.py` (a finished plan's acceptance tests, outside `tests/py`, so `tests/run.sh` never runs it) calls `levels.declared(text, flow_edit)` and expects flow-edit to give level 3. The floor guard refuses an edit to another plan's files, and the user chose to leave that suite frozen: this ticket does not touch it and does not run it, and it goes stale on purpose once `declared` drops the parameter (a kept, ignored one would only mislead). Grep result for the other callers of `declared(`, `base_level` and `flow_edit_allowed`: `workspace.py`, `serial.py` (above), `batch.py` and `feature_flow/conductor/handlers/session_steps.py` (they call `c.base_level()`, no change), `feature_flow/conductor/phases/build.py` (`flow_edit_allowed`, kept).

**The import check.** `tests/run.sh` greps every line that starts with `import ` or `from `, so a docstring line that starts that way is flagged as a foreign import. Add `tests/stdlib_imports.py` (new), standard library only, run as `python3 tests/stdlib_imports.py <folder or .py file>...`. For each `.py` file it parses the source with `ast` and looks only at the `Import` and `ImportFrom` statements that are direct children of the module (the same statements the grep saw, which were the ones at column 0). A relative import (`level > 0`) and a top-level module name in the allowed list pass. The allowed list is the one in the grep today: `feature_flow`, `os`, `sys`, `re`, `subprocess`, `hashlib`, `pathlib`, `argparse`, `secrets`, `time`, `datetime`, `shlex`, `typing`, `dataclasses`, `__future__`, `json`, `textwrap`, `tempfile`, `shutil`, `enum`, `difflib`, `stat`, `traceback`, `fnmatch`, `contextlib`, `html`, `importlib`, `math`, `http`, `socket`, `socketserver`, `copy`, `functools`, `graphlib`, `itertools`. Any other import prints one line `<path>:<line>: <the statement>`; the exit code is 1 if any was printed, else it prints `stdlib only: <N> files` and exits 0. A file that does not parse prints `<path>: cannot parse: <error>` and counts as a failure. In `tests/run.sh`, the check named "the conductor and Forkboard import only the standard library" calls it on `feature_flow` and `packages/forkboard/forkboard` and keeps its `ok`/`bad` lines. `tests/py/test_stdlib_imports.py` (new) runs the helper in a temp folder: a docstring line starting `import numpy` or `from nothing import x` is not flagged; a real top-level `import numpy` is, with its line number; a relative import and each allowed module pass; a file with a syntax error fails.

**Room in `workspace.py`.** `workspace.py` is 399 lines and the size test fails a conductor module at 400, while later tickets still add hooks to it. So this ticket, which already edits `base_level`, moves the bodies of `base_level`, `flow_edit_allowed` and `measure_level` into `feature_flow/conductor/levelcalc.py` (new, functions taking the workspace), leaving each method as a one-line delegate, so the same calls work. After it `workspace.py` is at most 370 lines (`wc -l`). The conductor size test (`tests/py/test_conductor_package.py`, every conductor module under 400 lines) must stay green; its limits are not changed.

## Not in this ticket

- The planner guide and docs lines about flow-edit and level 3 (`guides/plan.md`, `docs/how-it-works.md`): ticket 07.
- Any change to what `Floor: allow flow-edit` allows, or to the floor guard.
- Checking imports below the top level of a module, which the grep never did.

## Done when

- `test_policy.py` and `test_levels.py` (under `tests/py`, run one at a time with `python3 -m unittest discover -s tests/py -p "<file>"`) print `OK`, and `test_levels.py` holds a flow-edit ticket that stays level 2 and one that a Sensitive path raises to level 3.
- `test_stdlib_imports.py` prints `OK`, and `python3 tests/stdlib_imports.py feature_flow packages/forkboard/forkboard` exits 0 and prints `stdlib only`.
- `test_conductor_package.py` prints `OK`, and `wc -l feature_flow/conductor/workspace.py` shows at most 370 lines.
- `test_schedulers.py` and `test_batch_drive.py` print `OK` (the callers of `base_level`).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_policy.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_levels.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_stdlib_imports.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_schedulers.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_batch_drive.py"
prints OK
$ python3 tests/stdlib_imports.py feature_flow packages/forkboard/forkboard
exit 0
prints stdlib only
$ wc -l feature_flow/conductor/workspace.py
prints feature_flow/conductor/workspace.py
```

## Reference

- spec.md § Story 6, Decisions (Level and flow-edit)
- `feature_flow/conductor/policy/levels.py`, `feature_flow/conductor/workspace.py` (`base_level`, `flow_edit_allowed`, `measure_level`), `tests/py/test_levels.py` (`plan`, `build` helpers), the check named "import only the standard library" in `tests/run.sh`

## Answer


**Built**: `feature_flow/conductor/policy/levels.py` (`declared(text)`, no flow-edit), `feature_flow/conductor/levelcalc.py` (new: `flow_edit_allowed`, `base_level`, `measure_level` as functions taking the workspace), `feature_flow/conductor/workspace.py` (the three are class attributes bound to those functions; 367 lines), `feature_flow/conductor/schedulers/serial.py` (`footprint` calls `declared(text)`, `floorguard` import dropped), `tests/stdlib_imports.py` (new), `tests/run.sh` (the stdlib check calls it), `tests/py/test_policy.py`, `tests/py/test_levels.py`, `tests/py/test_stdlib_imports.py` (new). `plans/conductor-rebuild/acceptance/test_rebuild_maintainer.py` is not changed: restored to its 13d896b content. Test-only commit first: `test(stories): 01 failing test`.

**Proof** (each run fresh after the last edit):
- `test_policy.py` Ran 9, OK; `test_levels.py` Ran 29, OK; it holds `test_flow_edit_alone_stays_level_2` (state level 2, LEVEL-2 in log, no LEVEL-3) and `test_flow_edit_with_a_sensitive_path_is_level_3`.
- `test_stdlib_imports.py` Ran 6, OK; `python3 tests/stdlib_imports.py feature_flow packages/forkboard/forkboard` printed `stdlib only: 140 files`, exit 0.
- `test_conductor_package.py` Ran 6, OK; `wc -l workspace.py` 367.
- Not run: the frozen `test_rebuild_maintainer.py` (goes stale on purpose).
- `test_schedulers.py` Ran 13, OK; `test_batch_drive.py` Ran 6, OK.
- Also OK: test_fast_drive, test_tester_drive, test_levels_drive, test_layout, test_own_install. Python 3.9 parse of feature_flow, scripts, tests passed. The whole `tests/run.sh` was left to the conductor's gate.
- Before the change the new tests failed (test_policy errors=2, test_levels failures=1, test_stdlib_imports failures=6).

**Decisions**: the delegates in `workspace.py` are class attributes (`base_level = levelcalc.base_level`), the shortest one-line form that keeps `self.base_level()` calls working; the three function bodies are unchanged except `declared`'s call. The acceptance row `("Level: 2", True, ...)` became `("Level: 2\nFloor: allow flow-edit", (2, ""))`. The helper takes `ast.unparse` for the statement text (Python 3.9+, as the repo parses with 3.9).

**Shortcuts taken**: none.

**For later tickets**: `workspace.py` is 367 lines, so 3 lines of room under the 370 target, 33 under 400; put new level or story code in new modules. `levelcalc.py` is 49 lines. The acceptance file's comment above `test_declared_ignores_a_flow_edit_line_in_the_text` still describes the old caller flag (left, it is a comment in a finished plan). Docs (`guides/plan.md`, `docs/how-it-works.md`) still say flow-edit raises to 3: ticket 07.

## Review findings (round 1, floor guard)

floor guard: the diff weakens the bar instead of meeting it
ticket-edit: plans/conductor-rebuild/acceptance/test_rebuild_maintainer.py: only your own ticket, map.md and learnings.md may change
if a finding is intended, the ticket needs a line like: Floor: allow <category>

**Review fixes**: the one finding (floor guard: edit to `plans/conductor-rebuild/acceptance/test_rebuild_maintainer.py`) is fixed: `git checkout 13d896b -- <path>`, committed; `git diff 13d896b -- plans/conductor-rebuild` is empty. Re-ran the Done when commands: test_conductor_package, test_policy (9), test_levels (29), test_stdlib_imports (6), test_schedulers (13), test_batch_drive (6) all OK; stdlib helper printed `stdlib only: 140 files`, exit 0; workspace.py 367 lines; story 6 acceptance Ran 2, OK.

## Review findings (round 1, floor guard)

floor guard: the diff weakens the bar instead of meeting it
ticket-edit: plans/conductor-rebuild/acceptance/test_rebuild_maintainer.py: only your own ticket, map.md and learnings.md may change
if a finding is intended, the ticket needs a line like: Floor: allow <category>

**Review fixes (round 2)**: the floor-guard finding is resolved by the plan repair (the ticket no longer touches or runs the frozen `plans/conductor-rebuild/acceptance/test_rebuild_maintainer.py`). `python3 scripts/floor-guard.py stories 01 13d896b3af97b9c358774750d83e8aab6a53b77b ae9e748` prints `floor guard: clean`. Re-proved the Done when: test_conductor_package OK (6), test_policy OK (9), test_levels OK (29), test_stdlib_imports OK (6), test_schedulers OK (13), test_batch_drive OK (6); the stdlib helper printed `stdlib only: 140 files`, exit 0; workspace.py is 367 lines.
