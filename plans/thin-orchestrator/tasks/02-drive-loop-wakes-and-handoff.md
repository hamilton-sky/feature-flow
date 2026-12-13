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
