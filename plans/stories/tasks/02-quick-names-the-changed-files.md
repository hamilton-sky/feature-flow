# Let a Quick command name the files a ticket changed, and run test first through it

Type: task
Status: resolved
Blocked by: —
Test first: yes
Level: 3
Story: cheaper-checks
Floor: allow flow-edit
Builder: backend
Acceptance: python3 -m unittest discover -s plans/stories/acceptance -p "test_story_4_*.py" -v
Touches: feature_flow/verify/quick.py, feature_flow/verify/gate.py, feature_flow/verify/proof.py, feature_flow/conductor/buildchecks.py, tests/shard.py, tests/py/test_quick_fill.py, tests/py/test_gate.py, tests/py/test_proof.py, tests/py/test_quick_gate_drive.py, tests/py/test_shard.py, tests/py/test_buildchecks.py, tests/py/test_quick_gate.py, tests/py/test_quick_gate_mode.py

Today `Quick:` is one fixed command. Give it two placeholders the conductor fills, so a plan can run only the test files a ticket touched (spec.md, Story 4, Decisions on Quick).

- `feature_flow/verify/quick.py` (new), standard library only: `fill(command, changed)` returns the command with `{changed}` (every path in `changed`) and `{changed:GLOB}` (the paths matching GLOB, matched as `tickets.matches_sensitive` does: `*` crosses folders) replaced by the paths, space separated, each quoted for the host shell (`shlex.quote`; `subprocess.list2cmdline` on Windows). Only paths that exist in the working folder count. It returns `None` when any placeholder in the command matches nothing, and the command unchanged when it has no placeholder. `changed` may be `None` (nothing known): then a command with a placeholder gives `None`.
- `gate.run` in `feature_flow/verify/gate.py`: when `quick` is true and the Quick value has a placeholder, fill it from the `changed` argument it already takes. On `None`, leave Quick out of the commands to run, print one line `gate: Quick skipped: no changed file matches <the placeholder>`, and do not put Test in its place; Build, Lint and the `Check <path>:` commands still run. A Quick value with no placeholder behaves as it does now. The gate with `quick` false never reads Quick.
- `proof.test_first` in `feature_flow/verify/proof.py` gets an optional `fill` argument, a function from a candidate commit's sha to the command to run there or `None`; with it the command differs per commit (the files that commit changed, from git), and a commit it gives `None` for is not run. `TestFirst` in `feature_flow/conductor/buildchecks.py` passes it when the Quick value has a placeholder. The result: at least one candidate ran Quick and none failed, so the check fails with a note that the Quick command passes without the production change, and the whole Test command is not run; every candidate skipped, so the Test command runs as it does now; a candidate where Quick failed, so the check passes with the note naming the Quick command. A Quick value with no placeholder keeps today's try-Quick-then-Test order.
- `tests/shard.py` gets `only <path>...`: it runs just the named files of `tests/py` (paths or file names), each in the same process, exits 0 when they pass, and exits 2 with a message naming a path that is not a `test_*.py` file of `tests/py`. It is what this repo's Quick will call: `python3 tests/shard.py only {changed:tests/py/test_*.py}`.
- Tests, each failing first: `tests/py/test_quick_fill.py` (new: no placeholder, `{changed}`, a glob, no match, a missing file, a name with a space, `None` changed), `tests/py/test_gate.py` (a quick gate with a placeholder runs only the matching files and runs Build and Lint; the skip line; a gate without `quick` ignores it), `tests/py/test_proof.py` (test first with `fill`: red at one candidate, green so failing, all skipped so Test), `tests/py/test_quick_gate_drive.py` (a ticket with `Test first: yes` whose Quick has a placeholder: the Test command's marker is never written), `tests/py/test_shard.py` (`only` runs just the named file and rejects an unknown one).

`buildchecks.py` is 368 lines and the size test fails a conductor module at 400: this ticket adds at most 12 lines there (the `fill` argument in `TestFirst`), and puts anything longer in `feature_flow/verify/quick.py` (new). The conductor size test (`tests/py/test_conductor_package.py`, every conductor module under 400 lines) must stay green; its limits are not changed.

## Not in this ticket

- Choosing Quick at a story's checks, and running Smoke after each ticket: ticket 05.
- The planner guide's and docs' wording about `Quick:` (it says the planner never invents one): ticket 07.
- Any change to `Workspace.has_quick` or `Workspace.gate_quick`, which already accept a value with braces.

## Done when

- `test_quick_fill.py` and `test_gate.py` print `OK` (run one at a time with `python3 -m unittest discover -s tests/py -p "<file>"`), and `python3 tests/shard.py only tests/py/test_quick_fill.py` exits 0 and prints `OK`.
- `test_proof.py`, `test_quick_gate_drive.py` and `test_shard.py` print `OK`.
- `test_buildchecks.py` (pins `Gate.run`, `TestFirst.run` and the pipeline), `test_quick_gate.py` and `test_quick_gate_mode.py` print `OK`. Grep for the callers of `gate.run`, `proof.test_first` and `TestFirst`: those three files, `test_gate.py`, `test_proof.py` and `test_quick_gate_drive.py` (all in Touches) are the tests that pin them; `scripts/gate.py` only calls `gate.run` with no Quick placeholder and is unchanged.
- `test_conductor_package.py` prints `OK`.

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_quick_fill.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_gate.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_proof.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_quick_gate_drive.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_shard.py"
prints OK
$ python3 tests/shard.py only tests/py/test_quick_fill.py
exit 0
prints OK
$ python3 -m unittest discover -s tests/py -p "test_buildchecks.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_quick_gate.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_quick_gate_mode.py"
prints OK
```

## Reference

- spec.md § Story 4, Decisions (How Quick names files, Test first with a placeholder Quick), Interfaces
- `feature_flow/verify/gate.py` (`run`, `command`, `KEYS`), `feature_flow/verify/proof.py` (`test_first`, `_candidates`, `_red`), `feature_flow/conductor/buildchecks.py` (`Gate`, `TestFirst`), `feature_flow/plan/tickets.py` (`matches_sensitive`), `tests/shard.py` (`one`, `main`)

## Answer

**Built**: `feature_flow/verify/quick.py` (new: `has`, `unmatched`, `fill(command, changed, root=None)`); `gate.run` fills Quick from `changed` (skip line, Test does not replace a skipped Quick); `proof.py` gets `SKIPPED`, `quick_filler(command, plan_dir)` and `test_first(..., fill=None)`; `TestFirst` in `buildchecks.py` passes `fill` (same 368 lines); `tests/shard.py only`; tests in `test_quick_fill.py` (new), `test_gate.py`, `test_proof.py`, `test_quick_gate_drive.py`, `test_shard.py`. The failing tests were committed alone first (`test(stories): 02 failing test`).

**Proof** (each run fresh, all printed OK): `test_quick_fill.py` 10 tests; `test_gate.py` 29; `test_proof.py` 53; `test_quick_gate_drive.py` 3; `test_shard.py` 9; `test_buildchecks.py` 19; `test_quick_gate.py` 7; `test_quick_gate_mode.py` 7; `test_conductor_package.py` 6; `python3 tests/shard.py only tests/py/test_quick_fill.py` exit 0, `Ran 10 tests ... OK`. Also OK: `test_timeout`, `test_no_chdir`, `test_recovery`, `test_resume`, `test_layout`, `test_stdlib_imports`, and the story 4 acceptance file (11 tests).

**Decisions**: `fill` takes an optional `root` keyword (where paths must exist; gate passes its `cwd`, test first the repo top). `test_first` returns `(False, proof.SKIPPED)` when every candidate was skipped; `TestFirst` then runs the Test command, and with a placeholder Quick that ran and passed it fails without running Test (note says "the Quick command"). A Quick with no placeholder keeps the Quick-then-Test order. The skip line names the first unmatched placeholder.

**Shortcuts taken**: test first checks file existence at HEAD, not at the candidate commit, so a test file the later code deleted is not named. It stops working for a ticket that removes its own new test file; upgrade by reading the file list from the commit's tree. `batch.py` and `lane.py` call `checks.gate` with no `changed`, so a placeholder Quick is skipped there (ticket 05 decides what they pass).


**Review fixes** (round 1, floor guard): `tests/py/test_quick_fill.py`: removed the `skipIf(os.name == "nt")`; the space-name test now builds its expected text with the host's own quoting function (`list2cmdline` on Windows, `shlex.quote` elsewhere), so it runs on every platform. `tests/py/test_shard.py`: renamed the helper `only` to `run_only` so the guard no longer reads `.only(`. Re-proved: `test_quick_fill.py` 10 tests OK, `test_shard.py` 9 tests OK, `python3 tests/shard.py only tests/py/test_quick_fill.py` exit 0, OK.

**For later tickets**: ticket 05 and 03: a gate called without `changed` skips a placeholder Quick (prints the skip line and runs no Test in its place). Ticket 07 writes the Quick line `python3 tests/shard.py only {changed:tests/py/test_*.py}`.

## Review findings (round 1, floor guard)

floor guard: the diff weakens the bar instead of meeting it
skip: tests/py/test_quick_fill.py: @unittest.skipIf(os.name == "nt", "the expected quoting is the POSIX shell's")
skip: tests/py/test_shard.py: code, out = self.only("-v", "tests/py/test_quick_fill.py")
skip: tests/py/test_shard.py: code, out = self.only("test_quick_fill.py")
skip: tests/py/test_shard.py: code, out = self.only("tests/py/test_quick_fill.py", bad)
skip: tests/py/test_shard.py: self.assertEqual(self.only()[0], 2)
if a finding is intended, the ticket needs a line like: Floor: allow <category>
