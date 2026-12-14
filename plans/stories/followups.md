# Follow-ups: stories

What the run left for later: minor findings of passing reviews, the findings a level 2 ticket passed with after 2 review rounds, and Done when checks this host could not pass. Each is a candidate for a cleanup ticket.

## 01-flow-edit-level-and-stdlib-check (left for later)

- 1. minor tests/py/timings.json: no entry for the new test_stdlib_imports; CONTRIBUTING.md asks for a refresh after adding a test file. shard.py handles a missing entry (it balances the file by size), so nothing breaks - run `python3 tests/shard.py time` in a later ticket or at the end (no rule beyond CONTRIBUTING.md's refresh line). (pair review)
- 2. minor tests/py/test_stdlib_imports.py: the ALLOWED list is copied from tests/stdlib_imports.py, so the two can drift (an import added to the helper's list is not tested). Import ALLOWED from the helper instead (no rule). (pair review)
- 3. minor tests/stdlib_imports.py: a nonexistent path argument is reported as "cannot parse" and a path that is a non-.py file is read as Python; both fail closed, so no hole. Acceptable as is (no rule). (pair review)
- 4. minor feature_flow/conductor/workspace.py: methods are bound by class-attribute assignment (`base_level = levelcalc.base_level`), a style used nowhere else in the conductor; it works and keeps the "looked up on the class" behaviour, and the comment explains it (no rule). (pair review)

## 02-quick-names-the-changed-files (left for later)

- 1. minor feature_flow/verify/proof.py (quick_filler): the "path exists" check in quick.fill runs against the working tree (HEAD) before the candidate commit is checked out, not against that commit. A file the candidate deleted and a later commit re-added would be run at a commit where it is absent; `shard.py only` then exits 2, which _red counts as red, a false pass of test first. Rare; either check existence at the candidate or treat exit 2 as not red. (no rule) (pair review)
- 2. minor feature_flow/verify/quick.py (_quote): on Windows `subprocess.list2cmdline` does not escape cmd.exe metacharacters (`&`, `%`, `^`), so a committed file named like `tests/py/test_x&calc.py` matching the glob would inject a command into the gate shell. Hostile input probed: changed-file names from git (quoted by shlex.quote on POSIX, safe; newline names safe via -z), the glob (from commands.md, trusted), `only` arguments (validated to be a test_*.py in tests/py, symlinks resolved away). The spec fixes list2cmdline, so only the Windows case is open. (no rule) (pair review)
- 3. minor feature_flow/verify/gate.py: with `quick` and a placeholder, changed=None (nothing known) skips Quick and does not run Test, so Build/Lint-less gates run nothing and exit 0. This is what the spec says; make sure the callers that pass quick=True always pass a changed list. (no rule) (pair review)
- 4. minor feature_flow/verify/gate.py and quick.py: `unmatched` then `fill` each run `_paths` (os.path.exists per path) twice, and the docstring line added to gate.run is over 120 columns. Cosmetic; have `fill` return None through a single pass. (no rule) (pair review)
- 5. minor tests/shard.py (only): a name that is not an existing file falls back to `HERE / Path(name).name`, so `feature_flow/test_quick_fill.py` silently runs tests/py/test_quick_fill.py. Harmless; reject a name with a folder part that is not tests/py. (no rule) (pair review)

## 03-skip-a-full-run-on-an-unchanged-tree (left for later)

- 1. minor feature_flow/conductor/gateskip.py: the clean-tree check uses git.changes, which ignores gitignored files, so a change to an ignored file the Test command reads (config, fixtures) does not force a rerun - note it in the module docstring or the spec's Risks; no code change needed now. (no rule) (pair review)
- 2. minor feature_flow/conductor/buildchecks.py: a skipped run does not set c.gate_passed, so a Done when check that repeats a gate part reruns it after a skip; this errs on the safe side, so leave it unless the eval shows the cost. (no rule) (pair review)

## 04-story-grouping-and-lint (left for later)

- 1. minor feature_flow/plan/stories.py: `Gate: off unsafe ` with trailing whitespace, or a `Gate:` value starting with `<` (an unfilled placeholder), is reported as a non-"off unsafe" gate. This is strict but safe, and the message is accurate enough. If you want it lenient, strip the value before comparing. (no rule) (pair review)
- 2. minor feature_flow/plan/stories.py: `read` is called by `problems` and again by each caller, so ticket 05 will parse twice. This is harmless. (no rule) (pair review)

## 05-one-build-per-story (left for later)

- 1. minor feature_flow/conductor/stories.py: `active(c)` rebuilds the whole ticket graph from disk on every call, and it now runs inside `Workspace.checkpointing()`, which is called often - cache the graph for the call, or read it once per begin or judge. (no rule) (pair review)
- 2. minor feature_flow/conductor/checkpoint.py: `run(c)` called at_end with a due story checks only that story's deferred tickets. Deferred tickets of other, incomplete stories wait for a later run. This is harmless as written, because `due` fires again after the head moves, but it is not stated anywhere - add a one-line comment, or a test. (no rule) (pair review)
- 3. minor feature_flow/conductor/storychecks.py: `Smoke.run` reads the folder through `getattr(c, "folder", None)`, which hides a missing attribute - use `c.folder` if it always exists. (no rule) (pair review)

## 06-story-review-depth (left for later)

- 1. minor feature_flow/conductor/stories.py:53: the `due_story` condition is a single line of 152 characters, against the roughly 120-character style of the surrounding code. Split the condition, for example by computing `closed = c.all.get("stories_closed", "").split()` first. (no rule) (pair review)
- 2. minor feature_flow/conductor/stories.py:163,185: `story_logged` is still reset in `passed` and `failed`, but nothing reads or sets it any more, because `STORY-DONE` moved to judge time. Remove both resets. (no rule) (pair review)
- 3. minor plans/stories/learnings.md: the first (06) entry says `STORY-DONE` is logged at record time, and the second (06) entry says the opposite. The code does the second. Delete the stale first entry so a later builder isn't misled. (no rule) (pair review)

## 07-docs-release-and-the-bar (left for later)

- 1. minor docs/limits.md: the new sentence "Since 0.55.0 it no longer makes the ticket level 3 by itself: ..." is followed by "the runner then prints `FLOW-EDIT <files>`". "then" now reads as following the Sensitive: advice instead of the flow-edit build - move the 0.55.0 sentence after the FLOW-EDIT clause. (no rule) (pair review)
- 2. minor CONTRIBUTING.md: the Quick line sits in its own bullet, not inside the `bash tests/run.sh` paragraph. It is acceptable and the Done when grep matches. (no rule) (pair review)

## feature review (left for later)

- 1. minor feature_flow/conductor/storychecks.py (ticket 05): `storychecks.Smoke` repeats the run-smoke-in-folder logic of `guards.run_smoke` / `guards.Smoke`. It differs in that it returns a send-back finding instead of raising Stop. Consider sharing the command and result handling later. (no rule) (feature review)
- 2. minor adapters/codex/feature-flow/SKILL.md and .agents/skills/feature-flow/SKILL.md (ticket 07): the architect's ruling to add the story sentences is not applied. The user deferred this to a follow-up PR, so I am not failing on it. (feature review)
