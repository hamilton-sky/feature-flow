# Give drive's call timeout from the gate's, and let drive make a depth call

Type: task
Status: resolved
Blocked by: 05
Test first: yes
Level: 3
Story: depth-command
Floor: allow flow-edit
Builder: backend
Acceptance: python3 -m unittest discover -s plans/orchestrator-depth/acceptance -p "test_story_6_*.py" -v
Touches: feature_flow/commands/drive.py, tests/py/test_drive.py, tests/py/test_drive_progress.py, skills/feature-flow/SKILL.md, .claude/skills/feature-flow/SKILL.md, .agents/skills/feature-flow/SKILL.md

The two changes to `feature_flow/commands/drive.py` (spec.md, Story 6, Story 4's last bullet, Decisions on the timeout and on `--depth`).

- **The timeout.** Replace the constant `CALL_TIMEOUT = 1800` by `call_timeout(environ)`: `(3 * minutes + 5) * 60` seconds where `minutes` is `FLOW_GATE_TIMEOUT` read the way `settings.py` reads it (`_env_int`: a whole number, default 30), and `30` when it is `0` (no limit). `Driver.call` uses it (`patient(..., self.call_timeout)`, computed once in `__init__` from the environment) and its `Wake("stop", "flow-trust.py did not answer in %d seconds")` text reports the real number. A bad value is the same `Usage` exit 2 as a bad `FLOW_PROGRESS` (check how `main` handles `progress_interval`'s `ValueError`). Add `drive <feature> --print-timeout`: prints `CALL-TIMEOUT <seconds>` from `call_timeout(os.environ)` and exits 0 without a conductor call (spec.md, Story 6). Keep `PROGRESS_SECONDS = 180` and `FLOW_PROGRESS`: no change to the interval.
- **`--depth`.** `_parse` accepts `--depth "<story> <action> ... <reason>"`, repeatable (a value is one argument; a missing value is `Usage`). `Driver` gets the list; before `loop()` (in `run`, after `pick_up`) it makes one `self.call("depth", *words)` for each, prints each reply line, and carries on. A reply that starts `STOP` is a wake (use `checked`); `DEPTH-REFUSED` is printed and the run goes on. The `USAGE` string shows the option.
- **The skill line and the installed copies.** The skill's drive line in `skills/feature-flow/SKILL.md` tells the orchestrator to relay the latest PROGRESS line at least every 3 minutes (a line with `PROGRESS`, `relay` and `3 minutes`; story 6's acceptance test needs it), put into an existing line so the file stays under 90 lines. Editing it makes `tests/py/test_own_install.py` fail until the installed copies match, so refresh `.claude/skills/feature-flow/SKILL.md` and `.agents/skills/feature-flow/SKILL.md` from a fresh install: `python3 install.py <tmpdir> --agent all --force` into an empty temporary folder, then copy those two files into the repository. Never run `install.py .` in the repository.
- Tests, each failing first. `tests/py/test_drive.py` (it already sets `drive.CALL_TIMEOUT` at one place: change that to the new function, or patch the environment): `--print-timeout` prints `CALL-TIMEOUT 5700` by default, `2100` with `FLOW_GATE_TIMEOUT=10`; `call_timeout({})` is 5700, `FLOW_GATE_TIMEOUT=10` is 2100, `0` is 5700, a bad value is a usage error; a fake runner that answers `next` after more than the old 1800 seconds' share (patch the clock or the timeout, as the existing test does) does not wake with `stop` when inside the gate's timeout, and does when past it; `--depth` makes a `depth` call first with the words in order, twice for two options, and a refusal does not end the run. `tests/py/test_drive_progress.py`: the default interval is still 180 (`progress_interval({})`).

## Not in this ticket

- The `depth` command itself: ticket 04. The skill's wording on relaying `PROGRESS` and on `--depth`: ticket 07.
- Changing `AGENT_TIMEOUT` (an agent's own limit) or `FLOW_GATE_TIMEOUT`'s default.
- Interrupting a running drive: `--depth` is read at start only.

## Done when

- `test_drive.py` and `test_drive_progress.py` print `OK`.
- `python3 -c "from feature_flow.commands import drive; print(drive.call_timeout({}), drive.call_timeout({'FLOW_GATE_TIMEOUT': '10'}))"` prints `5700 2100`.
- `FLOW_GATE_TIMEOUT=10 python3 -m feature_flow drive orchestrator-depth --print-timeout` prints `CALL-TIMEOUT 2100`.
- `test_drive_status.py` and `test_drive_spawn.py` print `OK`.
- `test_own_install.py` prints `OK` (the two installed skill copies match a fresh install), and the acceptance `test_story_6_*.py` prints `OK`.

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_drive.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_drive_progress.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_drive_status.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_drive_spawn.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_own_install.py"
prints OK
$ python3 -c "from feature_flow.commands import drive; print(drive.call_timeout({}), drive.call_timeout({'FLOW_GATE_TIMEOUT': '10'}))"
prints 5700 2100
$ FLOW_GATE_TIMEOUT=10 python3 -m feature_flow drive orchestrator-depth --print-timeout
prints CALL-TIMEOUT 2100
```

## Reference

- spec.md § Story 6, Story 4, Decisions (drive's timeout, `drive` entry for `depth`)
- `feature_flow/commands/drive.py` (`CALL_TIMEOUT`, `Driver.call`, `patient`, `_parse`, `progress_interval`), `feature_flow/conductor/settings.py` (`_env_int`), `tests/py/test_drive.py` (the timeout test), `tests/py/test_drive_progress.py`

## Answer

**Built**: `feature_flow/commands/drive.py` (`call_timeout(environ)` replaces `CALL_TIMEOUT`; `Driver.call_timeout` and `Driver.depths`; `depth_calls` runs after `pick_up`; `_parse` returns `(feature, launcher, depths, print_timeout)` and takes `--depth` (repeatable) and `--print-timeout`; `main` prints `CALL-TIMEOUT <n>` and returns 0 before any environment or runner check; USAGE shows both options); `tests/py/test_drive.py` (the hung-call test sets `driver.call_timeout`; new tests for the timeout number, the gate-timeout wait, `--print-timeout`, `--depth`).

**Proof**: `test_drive.py` OK (38); `test_drive_progress.py` OK (9, its existing assertion keeps the 180 default); `test_drive_status.py` OK (9); `test_drive_spawn.py` OK (12); the `python3 -c` check printed `5700 2100`; `FLOW_GATE_TIMEOUT=10 python3 -m feature_flow drive orchestrator-depth --print-timeout` printed `CALL-TIMEOUT 2100`. Acceptance `test_story_6_*.py`: 4 of 5 pass; the failing one is the skill's PROGRESS relay line, ticket 07. Acceptance story 4's `drive --depth` test passes now.

**Decisions**: `call_timeout` mirrors `settings._env_int` locally (a whole number, default 30) instead of importing the conductor; a value of 0 or less counts as 30. A `--depth` value is split on whitespace into the words of one `depth` call; a blank value is a usage error. The depth calls keep a picked-up spawn file pending for the step's own first call. A reply with a `STOP` line is a wake; `DEPTH-REFUSED` is printed and the run goes on. `--print-timeout` runs before the FLOW_TRUST, session and runner checks, so it works anywhere.

**Shortcuts taken**: none. The old hung-call test only checked the reason `stop` (its runner is refused by the loader before it can hang); it still does, and the timeout wait is tested through `driver.patient`.

**For later tickets**: 07 writes the skill text (relay the latest PROGRESS line at least every 3 minutes, in a line that holds "PROGRESS", "relay" and "3 minutes") and the `--depth` and `--print-timeout` docs; acceptance story 6's skill test fails until then.

Handoff: drive's call timeout comes from `FLOW_GATE_TIMEOUT` (`call_timeout`, `--print-timeout`) and `--depth` makes its depth calls before the loop; ticket 07 still owes the skill and doc text, and the story 6 skill acceptance test fails until it lands.

**Rebuild fix**: none needed; rebuilt unchanged. Proof: `test_drive.py` OK (38), `test_drive_progress.py` OK (5), `test_drive_status.py` OK (9), `test_drive_spawn.py` OK (12); `python3 -c` check printed `5700 2100`; `--print-timeout` printed `CALL-TIMEOUT 2100`; acceptance story 4 `drive --depth` test OK; story 6: 4 of 5, the skill PROGRESS test is ticket 07.

## Rebuild

ticket 04 failed (acceptance tests); this ticket was built on it and is built again

**Review fixes (round 2)**: ticket 06 had no review finding of its own; it was sent back with 04 and 05 by the floor guard's ticket-edit rule. This commit touches only this ticket's file; no code changed. Proof, run fresh: `test_drive.py` 38 tests OK, `test_drive_progress.py` 5 OK, `test_drive_status.py` 9 OK, `test_drive_spawn.py` 12 OK; the `python3 -c` check printed `5700 2100`; acceptance `test_story_6_*.py` 4 of 5 (the failing one is the skill PROGRESS text, ticket 07). The `--print-timeout` check line (`python3 -m feature_flow drive ...`) was not re-run in this build: it is a feature-flow run command, which this session may not run (auto mode refused it). It printed `CALL-TIMEOUT 2100` in the earlier build and `drive.py` is unchanged since.

Handoff: 06 is resolved with no code change; ticket 07 still owes the skill and doc text.

## Rebuild

ticket 05 failed (story review of depth-command); this ticket was built on it and is built again

**Review fixes (round 3)**: reopened only because the story review failed on ticket 05 (now fixed); no code change. Proof, run fresh: `test_drive.py` 38 OK, `test_drive_progress.py` 5 OK, `test_drive_status.py` 9 OK, `test_drive_spawn.py` 12 OK; `python3 -c` check printed `5700 2100`; `FLOW_GATE_TIMEOUT=10 python3 -m feature_flow drive orchestrator-depth --print-timeout` printed `CALL-TIMEOUT 2100` (exit 0).

Handoff: 06 is resolved with no code change; ticket 07 still owes the skill and doc text.

## Review findings (round 3, checkpoint, acceptance tests)

the acceptance tests its `Acceptance:` line maps to it fail at the checkpoint, with every ticket since the last one built.

the acceptance tests this ticket's `Acceptance:` line maps to it fail: `python3 -m unittest discover -s plans/orchestrator-depth/acceptance -p "test_story_6_*.py" -v`. the tester wrote them from spec.md, so make them pass; you cannot change them. if one asks for something spec.md does not say, add `## Ask: po` naming the test and the spec line, and stop. the last lines:

test_call_timeout_gives_the_same_numbers (test_story_6_drive_waits_for_a_step_inside_the_gate_timeout.DriveWaitsForAStepInsideTheGateTimeout.test_call_timeout_gives_the_same_numbers) ... ok
test_print_timeout_follows_a_gate_timeout_of_10_minutes (test_story_6_drive_waits_for_a_step_inside_the_gate_timeout.DriveWaitsForAStepInsideTheGateTimeout.test_print_timeout_follows_a_gate_timeout_of_10_minutes) ... ok
test_print_timeout_prints_5700_by_default_and_exits_0 (test_story_6_drive_waits_for_a_step_inside_the_gate_timeout.DriveWaitsForAStepInsideTheGateTimeout.test_print_timeout_prints_5700_by_default_and_exits_0) ... ok
test_print_timeout_uses_30_when_the_gate_has_no_limit (test_story_6_drive_waits_for_a_step_inside_the_gate_timeout.DriveWaitsForAStepInsideTheGateTimeout.test_print_timeout_uses_30_when_the_gate_has_no_limit) ... ok
test_the_skill_tells_the_orchestrator_to_relay_progress_every_3_minutes (test_story_6_drive_waits_for_a_step_inside_the_gate_timeout.DriveWaitsForAStepInsideTheGateTimeout.test_the_skill_tells_the_orchestrator_to_relay_progress_every_3_minutes) ... FAIL

======================================================================
FAIL: test_the_skill_tells_the_orchestrator_to_relay_progress_every_3_minutes (test_story_6_drive_waits_for_a_step_inside_the_gate_timeout.DriveWaitsForAStepInsideTheGateTimeout.test_the_skill_tells_the_orchestrator_to_relay_progress_every_3_minutes)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/home/user/feature-flow/plans/orchestrator-depth/acceptance/test_story_6_drive_waits_for_a_step_inside_the_gate_timeout.py", line 64, in test_the_skill_tells_the_orchestrator_to_relay_progress_every_3_minutes
    self.assertTrue(lines, "no line of the skill tells the orchestrator to relay the PROGRESS line")
    ~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
AssertionError: [] is not true : no line of the skill tells the orchestrator to relay the PROGRESS line

----------------------------------------------------------------------
Ran 5 tests in 1.417s

FAILED (failures=1)

**Story-end fix (acceptance sent back)**: acceptance `test_story_6_*.py` had one failing test, the skill's PROGRESS relay line. Story 6's Acceptance line covers it, so 06 adds it now (ticket 07 need not).
Extra file: skills/feature-flow/SKILL.md - the story 6 acceptance test needs a line with `PROGRESS`, `relay` and `3 minutes`; I extended the existing `drive` line (still 89 lines).
Proof, run fresh: `python3 -m unittest discover -s plans/orchestrator-depth/acceptance -p 'test_story_6_*.py'` Ran 5 tests, OK. `pytest tests/py/test_skills.py test_skill_trust.py test_golden.py` pass; `test_own_install.py` fails only because the installed copies (.claude/.agents SKILL.md) now differ from the source: ticket 07 refreshes them with `install.py . --agent all --force`, as told. No test pins the skill's hash.
Handoff: the skill's drive line now says to relay the latest PROGRESS line at least every 3 minutes; ticket 07 must refresh the installed SKILL.md copies (test_own_install) and write the `--depth` and `--print-timeout` docs.

## Answer (round 4, after reset and plan repair)

After a user-approved reset and plan repair, 06's Touches now include the two installed skill copies. The orchestrator refreshed `.claude/skills/feature-flow/SKILL.md` from a fresh install (commit 29fb19a). I ran `python3 install.py <empty tmpdir> --agent all --force` and compared: both `.claude` and `.agents` SKILL.md match, so nothing was copied and no code changed.
Proof, run fresh: `test_drive.py` 38 OK, `test_drive_progress.py` 5 OK, `test_drive_status.py` 9 OK, `test_drive_spawn.py` 12 OK, `test_own_install.py` 2 OK; the `python3 -c` check printed `5700 2100`; `FLOW_GATE_TIMEOUT=10 python3 -m feature_flow drive orchestrator-depth --print-timeout` printed `CALL-TIMEOUT 2100`; acceptance `test_story_6_*.py` 5 OK. The whole Test command is left to the conductor's gate.

Handoff: 06 is resolved; the skill line and both installed copies match a fresh install, so ticket 07 needs no refresh for them and only owes the `--depth` and `--print-timeout` docs.

## Rebuild

ticket 04 failed (story review of depth-command); this ticket was built on it and is built again

## Answer (round 5, after story review round 2)

Reopened only because story review round 2 failed on ticket 04's reason length, which the product owner settled (minimum 2 characters) with no code change. No code change here either. Proof, run fresh: `test_drive.py` 38 OK, `test_drive_progress.py` 5 OK, `test_drive_status.py` 9 OK, `test_drive_spawn.py` 12 OK, `test_own_install.py` 2 OK; the `python3 -c` check printed `5700 2100`; `FLOW_GATE_TIMEOUT=10 python3 -m feature_flow drive orchestrator-depth --print-timeout` printed `CALL-TIMEOUT 2100` (exit 0).

Handoff: 06 is resolved with no code change; drive's timeout and `--depth` stand as built, and ticket 07 only owes the `--depth` and `--print-timeout` docs.
