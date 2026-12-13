# Add feature-flow drive: the loop, the wakes and the handoff file

Type: task
Status: resolved
Blocked by: 01
Test first: yes
Level: 3
Floor: allow flow-edit
Builder: backend
Reviewer: security
Acceptance: python3 -m unittest discover -s plans/thin-orchestrator/acceptance -p "test_story_[12]_*.py" -v
Touches: feature_flow/commands/drive.py, feature_flow/command.py, tests/py/test_drive.py

Add the command that runs the routine loop by itself and wakes the orchestrator only when it must (spec.md, Stories 1 and 2, Happy path, Edge cases, Design, Interfaces "Command", "Output", "Handoff file"). It starts agents through the launchers of ticket 01 (`feature_flow/commands/launch.py`, new there).

- New module `feature_flow/commands/drive.py` (new) with `main(argv)`, and `drive` in `feature_flow/command.py` (`COMMANDS`, the `USAGE` line `feature-flow drive <feature> [--launcher claude|codex|fake:<script>]`, and a branch calling `drive.main`).
- Checks before any conductor call, each an exit 2 with the reason on stderr: the feature is a plain name (`state.plain_feature`), the working folder is the top of a git repo, `FLOW_TRUST` and `FLOW_SESSION` are set, `FLOW_TRUSTED` is not `1`, `--launcher` and `FLOW_MODELS` are valid (`launch.get`, `launch.models`), and `doctor.scripts_folder(top, require_package=True)` holds `flow-trust.py`.
- Each conductor call is `[sys.executable, "-I", "-c", blocks._RUNNER_LOADER, <flow-trust.py>, blocks._RUNNER_PIN, <args>]`, as `blocks._propose` builds it, with `FLOW_TRUST` set to the last digest. The first output line must be `TRUST <digest>`; keep it. A first line that is not, or a `STOP` first line, is `WAKE stop` with that text, keeping the last good digest. Pass `--after-build <ticket> <sha>` on the `next` after a `BUILD`. Echo each line acted on. Print and remember a `FLOW-EDIT` line, and carry on.
- The lines and what `drive` does, as spec.md's Happy path and Edge cases give them: `BUILD`, `REVIEW` (one reviewer, `pair` with both started at once and both replies saved into the one file, `all`), `ASK <role>` (`flow-<role>`, or `flow-advisor` for tester and reviewer), `TEST`, `DECIDE`, and `RETRY` after `verdict`. Scouts first for `BUILD`, `REVIEW` and `ASK`: the conductor's `scouts` command prints one `SCOUT <k> <agent> <file>` line per scout; for each, take its prompt from `scout-prompt <k>` and launch `<agent>`, all at once, and save each reply into its `<file>`. `NONE` means no scouts. A scout gets the text `scout-prompt <k>` printed after its `TRUST` line. Every other agent gets only `Read <path> in full (its sha256 is <sha>) and follow it as your whole prompt.` from the `PROMPT-FILE` lines. Replies go to `.feature-flow/state/flow-review-<feature>.txt`, `flow-ask-<feature>.txt` and `flow-decide-<feature>.txt`.
- The wakes, each ending the run with `TRUST <digest>` and then exactly one `WAKE <reason>: <what to do>` line, exit 0: `done` (DONE), `handoff` (HANDOFF), `ask-user` (`ASK-HUMAN`, or a STOP whose reason has "asks you"), `replan` (a STOP whose reason names `replan-prompt`), `stop` (any other STOP), `lanes` (a lane word or `WAIT`), `unknown` (any other line), `launcher` (the launcher raised `OSError`).
- The handoff file `.feature-flow/state/handoff-<feature>.md` in the shape spec.md's Interfaces gives, written owner-only through a temporary file and a rename. Its `## Resume` section is rewritten after every conductor call; the whole file at each wake, before the `WAKE` line is printed. The ticket table is the output of `flow-status.py <feature>` from the same scripts folder; the follow-ups are `plans/<feature>/followups.md` (`FLOW_DIR` honoured), else `none`.
- Tests in `tests/py/test_drive.py` (new): a fixture repo set up as `tests/py/test_trust_drive.py` sets one up (`Drive.setUp`), the run started through the pinned loader with `FLOW_TRUST=new`, then `python3 -m feature_flow drive f --launcher fake:<script>` from the fixture. The fake script reads a scenario file the test writes and acts per agent name: the builder resolves and commits its ticket (or writes `## Ask: po` or `## Ask: user` into it), the reviewer ends `REVIEW: PASS` or `REVIEW: FAIL`, the po ends `ANSWER: GIVEN` or `ANSWER: USER`. Cover the bar's cases for this ticket: DONE with one `WAKE done` line; a FAIL rebuilt (the builder started twice for ticket 01) and still one `WAKE`; a po question answered with one `WAKE`; a user question giving one `WAKE ask-user`; a builder that never resolves giving one `WAKE stop`; each with a fresh handoff file holding the wake and the latest digest. Also: the agents' environment has no `FLOW_SESSION` and no `FLOW_TRUST`; each usage error exits 2 and makes no conductor call; the classification of STOP texts and lines into reasons, as a unit test of the function that does it.

## Not in this ticket

- The progress line, its log, and the wake lines in that log: ticket 03.
- The eval's wake count: ticket 03.
- The skill and the docs telling the orchestrator to use `drive`: ticket 04.
- The subagent fallback (`FLOW_LAUNCHER`, `--launcher subagent`, `WAKE spawn`): ticket 06, after ticket 03.
- Lanes in `drive`: dropped (spec.md, Decisions); a lane word is `WAKE lanes`.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_drive.py"` prints `OK`, with the DONE, FAIL-rebuilt, po, user-question and STOP runs above.
- `python3 -m feature_flow --help` lists `feature-flow drive <feature>`.
- The trusted-run and blocks tests still pass: the checks below print `OK`.

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_drive.py"
prints OK
$ python3 -m feature_flow --help
prints feature-flow drive <feature>
$ python3 -m unittest discover -s tests/py -p "test_trust_drive.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_blocks_cli.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_layout.py"
prints OK
```

## Reference

- spec.md § Stories 1 and 2, Happy path, Edge cases, Design, Decisions, Interfaces
- `feature_flow/commands/blocks.py` (`_RUNNER_LOADER`, `_RUNNER_PIN`, `_propose`, `_trusted_check`), `feature_flow/commands/doctor.py` (`scripts_folder`)
- `skills/feature-flow/SKILL.md` § The loop (read-only: what each line means and what the session does)
- `feature_flow/conductor/phases/ask.py` (`hand_out`, `ask_user`: the po routing and the "asks you" stop), `feature_flow/conductor/scouts.py` (the `SCOUT` lines)
- `tests/py/test_trust_drive.py`, `tests/py/helpers.py` (fixtures)

## Answer

**Built**: `feature_flow/commands/drive.py` (new, 330 lines: `main`, `wake_for`, `Driver`), `feature_flow/command.py` (`drive` in `COMMANDS`, a USAGE line, one help sentence, a lazy-import branch), `tests/py/test_drive.py` (new, 19 tests; committed alone first as `test(thin-orchestrator): 02 failing test`, 14 failures and 5 errors at that commit).

**Proof**:
- `python3 -m unittest discover -s tests/py -p "test_drive.py"`: `Ran 19 tests ... OK` (DONE, FAIL-rebuilt, po, user question, builder that never resolves, env scrub, prompt shape, 6 usage errors, help, classification).
- `python3 -m feature_flow --help | grep "feature-flow drive"`: `feature-flow drive <feature> [--launcher claude|codex|fake:<script>]`.
- `test_trust_drive.py` `Ran 11 tests OK`; `test_blocks_cli.py` `Ran 7 tests OK`; `test_layout.py` `Ran 7 tests OK`.
- Acceptance `python3 -m unittest discover -s plans/thin-orchestrator/acceptance -p "test_story_[12]_*.py"`: `Ran 12 tests OK`.
- Smoke command: no output, exit 0. The whole Test command: left to the conductor's gate.

**Decisions**:
- Agents of one step (scouts, both reviewers of a `pair`) run as separate processes started together by `Popen` with their prompt and output in temp files, not as threads: `tests/run.sh` allows only a fixed list of stdlib imports and `concurrent`/`threading` are not on it, and that file is not mine to change. The launcher's `command()` and `reply()` are used; a reply file the launcher wrote (Codex `-o`) wins over stdout. `launcher.run` is therefore not called by drive.
- When flow-trust.py's first line is not `TRUST` (a runner STOP), drive echoes the text, keeps the last good digest in the handoff file, and prints no `TRUST` line before the `WAKE stop` (the acceptance edge-case test requires this; the ticket text says every wake has one). A STOP printed after a `TRUST` line gets the `TRUST` line.
- `Where the run stands` runs `scripts/flow-status.py <feature>` from the scripts folder; where that file is absent (the fixture, a personal install) it runs `python3 -m feature_flow status <feature>`, which prints the same table.
- `--launcher` defaults to `claude`; `FLOW_LAUNCHER` and `subagent` are ticket 06's. `FLOW_PROGRESS` is not read (ticket 03).
- Only the first non-`FLOW-EDIT` line after `TRUST` of a `next` is acted on.
- Handoff is created after the first conductor call (Last wake `WAKE none yet`) and its Resume section is rewritten after each later call; the whole file is rewritten at the wake.

**Shortcuts taken**: a launcher that cannot start is detected only from `OSError`/`ValueError` while building or starting the command, so a CLI that starts and then fails is judged by the conductor from its (empty) reply, as the spec says. `scouts` and `prompt file` run before the launcher is tried, so those two conductor calls precede a `WAKE launcher`. Worth tightening only if a field run shows the extra calls matter.

**For later tickets**: ticket 03 adds the progress timer around `start_all`, `call` and the loop (`Driver` has no step name yet) and the progress log and wake lines in it; `drive.py` is at 330 of 700 lines. Ticket 06's pending spawn step fits in `start_all` (replace the `Popen` with a spawn wake) and `Driver.call`. `Driver.finish` is the one place a wake is printed and written.

**Review fixes** (round 1, quality review; the spec review passed):
- 1 (major): `stands()` now runs `flow-status.py` with `-I` and an environment without `FLOW_SESSION` and `FLOW_TRUST`; the fallback is `python3 -I -c` importing the running package by path, not `-m` from the cwd. Test `Hardening.test_the_status_table_script_runs_isolated_without_the_session_or_trust` plants a script that records its environment (failed first, passes now). I did not take the table from a pinned flow-trust.py call: the conductor has no such command.
- 2: `proc.wait(timeout=AGENT_TIMEOUT)` (module constant, 3600 s) ends in `WAKE launcher`; the `finally` kills every agent still running. Test `test_a_hung_agent_ends_in_a_launcher_wake_and_is_killed`. No new FLOW_ variable: the limit is a constant, not documented as a setting.
- 3: `followups()` resolves the path and reads it only when it stays under the repo top (covers `FLOW_DIR` absolute or with `..`, and a symlink pointing out). Test `test_followups_outside_the_repo_are_not_read`.
- 4: `write_resume` counts the substitution and rebuilds the whole file when the `## Resume` section is gone. Test `test_a_damaged_resume_section_is_rebuilt`.
- 5: not changed, as the reviewer said it is the spec's design. For the architect in a later ticket: the handoff file holds `FLOW_SESSION` and same-uid agents can read `.feature-flow/state/`.
- 6: `tests/py/timings.json` not refreshed and long lines not reflowed: neither is in `Touches:`/the ticket, and no check fails. test_drive.py now has 23 tests, about 114 s.

**Review fixes** (round 2, quality review; the spec review passed):
- 1 (major): `Driver.run()` also catches `Exception` and `KeyboardInterrupt` and ends in `WAKE stop: drive failed: <Type>: <error>`; `finish()` writes the handoff in a try and, if that fails, still prints `TRUST` and the one `WAKE` line with `(handoff not written: ...)` appended. A SCOUT line with fewer than four fields is a `WAKE unknown`. Tests in `Failures` (error, interrupt, unwritable handoff, short SCOUT line).
- 2: `call()` passes `timeout=CALL_TIMEOUT` (1800 s) and a timeout is `WAKE stop`; `start_all` uses one deadline for the whole step (`AGENT_TIMEOUT` is now the step total). Tests: hung conductor call, two agents sharing one deadline.
- 3: `scouts()` refuses a SCOUT file that resolves outside the repo top with `WAKE stop`, before any agent starts. Test `test_a_scout_target_outside_the_repo_is_refused`.
- 4: `loop()` counts rounds and ends in `WAKE stop` after `MAX_CALLS` (2000). Test `test_the_loop_has_a_ceiling_on_conductor_calls`. Proof: test_drive.py `Ran 31 tests OK` (test commit 31a0f64 failed first); test_trust_drive 11 OK, test_blocks_cli 7 OK, test_layout 7 OK; Smoke exit 0; whole Test command left to the conductor's gate.

## Review findings (round 1, pair review)

QUALITY
Range: 257e4c62..83ae2415 (END = HEAD, the ticket's last commit; no later commits skipped). Ticket read at 257e4c62 without its Answer. Level 3, so probed as a hostile caller. Inputs probed: feature name, --launcher value, FLOW_TRUST, FLOW_SESSION, FLOW_TRUSTED, FLOW_MODELS, FLOW_DIR, the cwd, the conductor's line text (role, step, scout target), agent reply text, the repo's scripts/ folder, and a pre-existing handoff file or followups.md (symlink). No commands.md Rules: line was found, so findings cite no rule.

1. major feature_flow/commands/drive.py (Driver.stands, lines 273-280): the repo's own scripts/flow-status.py, or `python3 -m feature_flow status` run with cwd = the repo top, is executed outside the pinned flow-trust.py loader. It is not run with `-I`, and it gets the full `self.environ`, which still holds FLOW_SESSION and the latest FLOW_TRUST. A builder agent can edit that file, or plant feature_flow/ in the repo top, which `-m` imports from cwd. The next `finish()` then runs that code with the session token and digest, and an agent that holds them can call the conductor directly. The loader pin, the stripped agent env (start_all) and `-I` on every conductor call exist to prevent exactly this. Change: run it with `env` minus launch.SESSION_VARIABLES, pass `-I` (and `-I -m` or an explicit script path with cwd outside the repo for the fallback). Better still, take the table from a pinned flow-trust.py call. Add a test that plants a flow-status.py which writes its environment and asserts it sees no FLOW_SESSION or FLOW_TRUST. (no rule)

2. minor feature_flow/commands/drive.py (start_all, lines 153-154): `proc.wait()` has no timeout, and only OSError/ValueError kills the children. A hung agent hangs drive forever with no WAKE and no handoff update. A KeyboardInterrupt or SIGTERM leaves started agents running, because the cleanup is not in `finally`. Add a bounded wait (or a documented FLOW_ limit) that ends in `WAKE launcher`, and kill the procs in `finally`. (no rule)

3. minor feature_flow/commands/drive.py (followups, lines 282-288): FLOW_DIR is joined to the top without a check, so an absolute or `..` value reads any `followups.md` outside the repo. `path.is_file()` also follows a symlink an agent planted at plans/<feature>/followups.md, so the target's content lands in the handoff file (mode 0600, not printed). Resolve the path and require it to stay under the top, or refuse symlinks as write_resume does for the handoff. (no rule)

4. minor feature_flow/commands/drive.py (write_resume, line 270): if the `## Resume` section has been edited or damaged, `re.sub` matches nothing and the file is silently rewritten unchanged. The handoff then carries a stale digest and the spec's "rewritten after every conductor call" is broken without a sign. If the substitution count is 0, rebuild the whole file. (no rule)

5. minor feature_flow/commands/drive.py (handoff, design): the handoff file holds FLOW_SESSION and sits in .feature-flow/state, which the same-uid builder agents can read. This is what spec.md's Interfaces asks for, so it is not a defect of this ticket, but it weakens the "agents have no session token" guarantee that the env-stripping tests check. Raise it with the architect for a later ticket (for example, leave the token out of the file and keep it only in the printed resume line). (no rule)

6. minor tests/py/test_drive.py: the 19 tests take about 119 s, mostly through full fixture runs. tests/py/timings.json has no entry for test_drive, which CONTRIBUTING.md says to refresh with `python3 tests/shard.py time`. Six lines in drive.py are 122-128 characters (22, 45, 49, 252, 270, 292). Neither fails a check. (no rule)

Not found: no shell=True, no user text on a command line except the pinned loader's args, the feature name is validated before use, the handoff is written through mkstemp (0600) plus os.replace, FLOW_TRUSTED=1 and missing FLOW_TRUST/FLOW_SESSION are refused before any conductor call, agents run with FLOW_SESSION and FLOW_TRUST removed, a non-TRUST first line never updates the digest and prints no TRUST line. drive.py is 348 lines (limit 700) and stdlib only. The conductor's gate and Done when checks pass at 83ae2415 (MET (conductor)); I did not judge scope or Done when.

STATUS: fail
EVIDENCE: `python3 -m unittest discover -s tests/py -p "test_drive.py"` printed "Ran 19 tests in 119.373s" and "OK"; `sed -n 273,280p feature_flow/commands/drive.py` shows subprocess.run(argv, ... env=self.environ) with argv = [sys.executable, <repo scripts/flow-status.py>, feature], no -I and no stripping of FLOW_SESSION/FLOW_TRUST.
REVIEW: FAIL
Review of ticket 02 (thin-orchestrator), spec pass. Range 257e4c62..83ae2415 (END = 83ae241, the ticket's last commit; HEAD equals END, so no later commits were skipped). The Answer section was not read.

SPEC
- python3 -m unittest discover -s tests/py -p "test_drive.py" prints OK: MET - I ran it. 19 tests ran in 118.7s and it printed OK. The DONE, FAIL-rebuilt, po, user-question and STOP runs are tests at test_drive.py lines 188-212. Lines 218 and 225 cover the agent environment and the prompt-file prompts, lines 247-262 cover the usage errors, and lines 285-307 are the classification unit tests.
- python3 -m feature_flow --help lists feature-flow drive <feature>: MET - the output line 20 is "feature-flow drive <feature> [--launcher claude|codex|fake:<script>]".
- trusted-run and blocks tests still pass: MET - I ran test_trust_drive.py (11 tests, OK), test_blocks_cli.py (7 tests, OK) and test_layout.py (7 tests, OK).
- gate: MET (conductor) - the conductor's gate ran bash tests/run.sh at 83ae2415de56 and it passed. I did not run it again.
- scope: OK - the five changed files outside tasks/ are feature_flow/command.py, feature_flow/commands/drive.py and tests/py/test_drive.py, which the ticket's Touches line lists, plus plans/thin-orchestrator/learnings.md and map.md, which are the author's own notes (one line each). Nothing falls under "Not in this ticket": there is no progress line or log, no spawn or subagent launcher, and lanes only wake.
- test first: OK - commit d2b4b89 adds only tests/py/test_drive.py, and the conductor saw it fail. The tests import the not-yet-existing command, so they fail without the production change.

Security focus (trust boundaries, authorization, sensitive data), checked against the code:
- Every conductor call goes through [sys.executable, -I, -c, blocks._RUNNER_LOADER, flow-trust.py, blocks._RUNNER_PIN, ...] with FLOW_TRUST set to the last digest. It does not import the conductor and does not run start, reset, resume, propose or the other orchestrator-only commands.
- Agents are started with FLOW_SESSION and FLOW_TRUST removed (launch.SESSION_VARIABLES), and a test covers this.
- The handoff file is written through mkstemp (mode 0600) and os.replace in the state folder. The resume line carries the token, which the spec decision (option A) and map.md accept. The Resume section is rewritten after each conductor call and the whole file at the wake, before the WAKE line.
- A non-TRUST first line or a STOP is a stop wake that keeps the last good digest. In that case no TRUST line is printed, which map.md records. This is a reading choice; it is unverified against spec Output, which says TRUST then WAKE.
- Usage checks exit 2 before any conductor call. FLOW_TRUSTED=1, a missing FLOW_TRUST or FLOW_SESSION, and bad --launcher, FLOW_MODELS, feature name, cwd and flow-trust.py are covered. I saw no tests for "not at the top of a git repo" or "flow-trust.py missing"; both checks exist in the code.
- wake_for classified REVIEW ... pair, BUILD, REVIEW all, STOP "asks you", STOP replan-prompt and FLOW-EDIT as expected when I ran it. The lane word is a number, and a pair never carries a lane (phases/review.py), so a lane plus pair line cannot slip past the lane check.

Non-blocking observations (not failures, no rule):
- The handoff writer's stands() runs flow-status.py from the scripts folder with the full environment, FLOW_SESSION and FLOW_TRUST included. flow-trust.py's pin does not cover that script. The ticket requires running it, so I did not count this against the ticket. Passing it an environment without those two variables would be safer (no rule).
- SCOUT target paths from the conductor line are written as given, with no check that they lie under .feature-flow/state/. The conductor is the trusted source, so this is low risk (no rule).
- The CONTRIBUTING.md note about refreshing tests/py/timings.json after adding a test file is not done. This belongs to the quality pass.

No rules file applies: there is no commands.md Rules: line for this feature. I found no commands.md for thin-orchestrator, so each finding above is "(no rule)". No LEVEL raise: the ticket is already level 3.

STATUS: done
EVIDENCE: python3 -m unittest discover -s tests/py -p "test_drive.py" printed "Ran 19 tests in 118.692s OK"; python3 -m feature_flow --help | grep -n 'feature-flow drive <feature>' printed line 20; test_trust_drive.py, test_blocks_cli.py and test_layout.py each printed OK (11, 7 and 7 tests).
REVIEW: PASS

## Review findings (round 2, pair review)

QUALITY
Range reviewed: 257e4c62..19973c1c (the ticket's newest commit; HEAD is the same). Ticket read at 257e4c62 without its Answer. No commands.md Rules: line, so every finding is (no rule).
Level 3 inputs probed as a hostile caller: feature name, --launcher, FLOW_TRUST, FLOW_SESSION, FLOW_TRUSTED, FLOW_MODELS, FLOW_DIR, conductor lines (SCOUT, PROMPT-FILE, ASK, DECIDE), agent replies, the handoff path.
Held up: the feature name is checked before use and passed as an argv item. FLOW_TRUSTED=1 is refused. The agents' environment drops FLOW_SESSION and FLOW_TRUST, and so does the flow-status child. The handoff file is written 0600 through mkstemp and os.replace, and a symlink at the handoff path is replaced, not followed. FLOW_DIR cannot take the follow-ups read outside the repo (is_relative_to). WAKE text is collapsed to one line. The session token lands only in the handoff Resume line, which the spec asks for, and the file is owner-only.
1. major feature_flow/commands/drive.py: Driver.run() catches only Wake, so any other failure ends the run with a Python traceback, no TRUST line, no WAKE line and no handoff rewrite, and the orchestrator is never told. Ways in: a malformed SCOUT line (`for _, k, agent, target in found` raises ValueError on fewer than 4 fields); a reply or reply-file write failing (target.write_text, path.write_text in agent_step and decide: OSError); write_handoff or write_atomic failing inside finish(); stands() calling subprocess.run with OSError uncaught; KeyboardInterrupt. This breaks "exactly one WAKE line, exit 0" for the failure cases, and a run that dies with no WAKE is the worst one for a wake-only-when-needed loop. Change: in run(), also catch Exception (and KeyboardInterrupt) and turn it into Wake("stop", "drive failed: <error>"), and make finish() write the handoff in a try, still printing TRUST and the WAKE line if the write fails. Parse SCOUT lines with a length check and make a short one an `unknown` wake. (no rule)
2. minor feature_flow/commands/drive.py: Driver.call() runs flow-trust.py with no timeout, so a hung conductor hangs drive forever, while the agents get AGENT_TIMEOUT. Also start_all waits on each process in turn with a 3600 s timeout each, so a step with several agents can run up to N times the limit. Add a timeout to call() that gives WAKE stop, and use one deadline for the whole step. (no rule)
3. minor feature_flow/commands/drive.py: scouts() writes each scout's reply to Path(target) with the path taken as-is from the conductor's SCOUT line and mkdir of its parent. The conductor is trusted, but a path outside the repo or state folder would be written without a check. Resolve it and refuse a target outside the top folder with a wake. (no rule)
4. minor feature_flow/commands/drive.py: loop() has no cap on rounds of its own; it relies on the conductor's run limit. If the conductor stops counting (for example an agent printing an empty reply forever), drive runs without bound. A hard ceiling on conductor calls, ending in WAKE stop, would cap cost. (no rule)

STATUS: fail
EVIDENCE: python3 -m unittest discover -s tests/py -p test_drive.py printed "Ran 23 tests ... OK" (the conductor also reports the Done when checks and the gate passing, MET (conductor)); finding 1 is from reading Driver.run, which has only `except Wake`.
REVIEW: FAIL
Range reviewed: 257e4c62decef3ef49d8ef19b09a51675e41ee43..19973c1c73244b95b7f36200c8d3a2d8c0e88334 (END is HEAD; no later commits). git status clean. I read the ticket from the base commit without its Answer, and I did not open the Answer.

SPEC
- `python3 -m unittest discover -s tests/py -p "test_drive.py"` prints OK, with the DONE, FAIL-rebuilt, po, user-question and STOP runs: MET (conductor). I also re-ran it and it printed "Ran 23 tests in 118.607s ... OK".
- `python3 -m feature_flow --help` lists `feature-flow drive <feature>`: MET. I re-ran it and it printed "feature-flow drive <feature> [--launcher claude|codex|fake:<script>]".
- The trusted-run and blocks tests still pass (test_trust_drive.py, test_blocks_cli.py, test_layout.py): MET (conductor). The gate ran the whole Test command at 19973c1c7324, which is END.
- scope: OK. Changed files are feature_flow/command.py, feature_flow/commands/drive.py and tests/py/test_drive.py, which are the ticket's Touches. The plan bookkeeping is plans/thin-orchestrator/{learnings,map}.md plus the ticket file. Nothing from `Not in this ticket` is present: no progress line or log, no eval wake count, no skill or docs change, no subagent fallback or `spawn`, and lanes are only a `WAKE lanes`.
- test first: OK. tests/py/test_drive.py was added in its own commit, d2b4b89, before the code. The conductor saw that commit fail the Test command, so the tests fail without drive.py.

Security focus (level 3, no raise needed)
- Trust boundary: conductor calls use `[sys.executable, "-I", "-c", blocks._RUNNER_LOADER, <flow-trust.py>, blocks._RUNNER_PIN, ...]`, the release pin, as the ticket requires. flow-trust.py is found through `doctor.scripts_folder(top, require_package=True)`, so it is not read from a pin in a file a builder can write. The digest is carried from each TRUST line, and `--after-build <ticket> <base sha>` is added only on the `next` after a BUILD, as the skill gives it.
- Session secrets: agents and the `flow-status` call run with FLOW_SESSION and FLOW_TRUST removed (`launch.SESSION_VARIABLES`). I checked this in `start_all` and `stands`, and the tests cover it. The session token appears only in the handoff `## Resume` line, which the plan approved (option A).
- Handoff file: it is written through `tempfile.mkstemp`, which gives mode 0600, then `os.replace`. A symlink at the handoff path is replaced and never followed. A damaged Resume section causes a full rebuild. Follow-ups are read only when the path resolves inside the repo, so FLOW_DIR cannot pull in an outside file.
- Untrusted output: a first line that is not TRUST, or a STOP first line, is `WAKE stop` with that text and the last good digest. drive never acts on the text after it. The `TRUST` line is not printed in that case, which matches the map note. FLOW-EDIT lines are printed and recorded, and the run carries on. A timeout, an OSError or a launcher that cannot start gives `WAKE launcher` or `WAKE stop`, and the children are killed in `finally`.
- Mapping: I checked `wake_for` against the conductor's emitted line shapes (BUILD, REVIEW with `pair` or `all`, ASK, DECIDE, TEST, lane words, WAIT). The lane and arity classification matches spec.md's table. I ran it on sample lines and the results were as expected.

Minor, not blocking, no rule:
- `scouts()` unpacks `line.split(None, 3)` into four names. A malformed `SCOUT` line would raise an uncaught ValueError, not a WAKE. The conductor is trusted after TRUST, so this is hardening only.
- `action()` prints an empty line when the conductor returns no non-FLOW-EDIT line. It then gives `WAKE unknown`, which is correct.
- The WAKE line carries the full text of a non-TRUST runner output on one line. That is what the spec asks for, and the orchestrator is told to report it and not act on it.

STATUS: done
EVIDENCE: python3 -m unittest discover -s tests/py -p "test_drive.py" printed "Ran 23 tests in 118.607s" and "OK"; python3 -m feature_flow --help | grep "drive <feature>" printed "feature-flow drive <feature> [--launcher claude|codex|fake:<script>]"; git status --short printed nothing
REVIEW: PASS
