# Learnings: thin-orchestrator

Things a fresh worker would otherwise waste time rediscovering: a command that works, a
trap, a quirk of the environment. Append one or two lines, newest last, tagged with your
ticket number. Never edit or delete another line. Keep it short; a human prunes it.

- (NN) <what you found, and what to do about it>
- (01) Acceptance `values_after` stops only at `--` options, so the Codex argv keeps `-` (prompt) and `-o` before `--sandbox`; the story 3 acceptance runs in about 4 s: `python3 -m unittest discover -s plans/thin-orchestrator/acceptance -p "test_story_3_*.py"`.
- (01) tests/run.sh's stdlib-import check greps every line starting with `import ` or `from `, docstrings included: never start a docstring line with `from `.
- (02) tests/run.sh's stdlib-only import check has no `threading` or `concurrent`: start parallel agents as `subprocess.Popen` with temp-file stdin and stdout. A drive acceptance run (`test_story_[12]_*.py`) takes about 3 minutes.
- (02) `python3 -m unittest tests/py/test_x.py` cannot import feature_flow; use `python3 -m unittest discover -s tests/py -p test_x.py` (add `-k Class` to narrow).
(02) tests that replace Driver.call cannot reach a counter kept inside call(); keep loop limits in loop(). A drive.py docstring line starting with from/import trips tests/run.sh's import check.
(03) tests/py/test_drive_progress.py reuses test_drive's Fixture and takes about 65 s; drive waits are polled through Driver.patient, so a new wait should call it to get PROGRESS lines.
(06) drive_spawn.py docstring/test names follow the same import rule; a scouts step is its own spawn, so a build with scouts takes two spawn wakes before the builder runs. The local ugrep rejects tests/run.sh's import-check regex; read that check by eye.
(04) The block MCP server has twelve read tools (eleven `blocks_*` plus `drive_status`); docs said nine. Skill copies: edit `skills/` and `adapters/codex/`, then `python3 install.py /tmp/x --agent all` and copy the two SKILL.md back.
(07) The acceptance test test_a_killed_drive_... fails alone too (3 of 3 runs, round 2), not only in the full run. Cause: its first fake agent call is a scout, so the kill lands while drive is in the next conductor call (prompt file) and that detached step still holds the supervisor lock, so no resume digest can be trusted. Killing during the builder call (after the builder call is recorded) passes.
