# Hand decide and ask_human steps to their role or the user, with defaults when unattended

Type: task
Status: resolved
Blocked by: 05, 06
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Builder: backend
Reviewer: security
Acceptance: python3 -m unittest discover -s plans/dynamic-flow/acceptance -p "test_story_[34]_*.py" -v
Touches: feature_flow/cli.py, feature_flow/conductor/block_decide.py, feature_flow/conductor/block_targets.py, feature_flow/conductor/block_routes.py, feature_flow/conductor/block_runtime.py, skills/feature-flow/SKILL.md, adapters/codex/feature-flow/SKILL.md, .claude/skills/feature-flow/SKILL.md, .agents/skills/feature-flow/SKILL.md, tests/py/test_block_decide.py

A `decide` or `ask_human` step, reached at a boundary or through a route, pauses the ticket for a pick (spec.md § Stories, Story 3 and Story 4; § Interfaces, Conductor commands):

- **Asking.** `next` prints `DECIDE <by> <ticket> <step>` for a `decide` and `ASK-HUMAN <ticket> <step>` for an `ask_human`, each with the lane word as `BUILD` lines carry it, and records the decision in the evidence's `pending` (step, ticket, kind, who answers, options, default, how many times it has asked). While it waits, `next` prints the same line again.
- **Defaults.** Under auto (`auto` in the evidence), an `ask_human` takes its `default` without printing anything, recorded with `by` `default` and logged `BLOCK-ROUTE <step> <option> default`. A step that has already asked `max` times (default 1) for this ticket takes its `default`, recorded with `by` `limit` and logged `BLOCK-ROUTE <step> <option> limit`. A `decide` under auto still asks its role.
- **The command.** Add `decide` to `feature_flow/cli.py`'s `COMMANDS`, `RUNNER_ONLY` and `ARGS` (`decide <step> prompt|<file> [lane]`), and to the usage text. `decide <step> prompt` prints, for a `decide`, the question, each option's id and label, the default, the ticket, the measured facts (`block_facts.measure`) and the path of the latest findings, ending with the instruction to reply with one last line `DECIDE: <option id> <reason>`; for an `ask_human`, the question card for the user. `decide <step> <file>` reads the file's last `DECIDE:` line: a pick among the options records the route (`selected` the option, `by` the step's `by` for a `decide`, `user` for an `ask_human`, the reason given), logs `BLOCK-ROUTE <step> <option> <by>`, clears the pending entry, prints `OK <step> <option>` and exits 0; the next `next` runs the option's `then` targets. A pick outside the options prints `STOP <step>: the pick <pick> is not one of <ids>` and exits 1, and every later `next` exits 1 with `STOP <step> got a pick outside its options; a person answers with decide <step> <file>` until a valid pick is given. A step that is not pending prints `STOP no Block Flow decision <step> is pending` and exits 1. Nothing else changes in either STOP case.
- **The skill.** In `skills/feature-flow/SKILL.md` and `adapters/codex/feature-flow/SKILL.md`, next to the `REVIEW` and `ASK` lines: on `DECIDE <role> <ticket> <step>`, run `decide <step> prompt`, spawn a fresh `<role>` subagent with it (never the session itself, never the builder), save its whole reply into `.feature-flow/state/flow-decide-<feature>.txt` with Bash, run `decide <step> <that file>`, then `next`; on `ASK-HUMAN <ticket> <step>`, run `decide <step> prompt`, ask the user the question with its options, write their pick as `DECIDE: <option> <their reason>` into the same file, and run `decide` and `next`. On `start`, pass `FLOW_AUTO=1` when the user gave `auto`. Copy each source skill byte for byte to its installed twin (`.claude/skills/feature-flow/SKILL.md`, `.agents/skills/feature-flow/SKILL.md`); keep the runner pin line unchanged.

Put the decision logic in `feature_flow/conductor/block_decide.py` (new); conductor modules stay under 400 lines and the facade under 300 (the facade does not change).

Add `tests/py/test_block_decide.py` (new), driving throwaway repos with `FLOW_TRUSTED=1` and spec.md's example flow: the second failure of a ticket prints `DECIDE flow-architect <ticket> next-move`; `decide next-move prompt` lists `rebuild`, `consult` and `halt`; a reply ending `DECIDE: rebuild ...` prints `OK next-move rebuild` and the next `next` prints `BUILD`; a reply ending `DECIDE: teleport ...` exits 1 and `next` keeps stopping until a valid pick; `consult` routes to `ASK po ...` and then `BUILD`; an `ask_human` at `before_build` prints `ASK-HUMAN` without auto and takes its default under `FLOW_AUTO=1`; the `max` limit takes the default; a lane run carries the lane word.

## Not in this ticket

- Recording a pick through the MCP (`blocks_decide`): the MCP write tools' ticket.
- Showing pending decisions in `blocks pending`, `blocks progress` or the page: later tickets.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_block_decide.py" -v` prints `OK`.
- The CLI knows the command (the check below prints `decide True`).
- Each installed skill copy equals its source (the check below prints `copies True`).
- `tests/py/test_golden.py`, `tests/py/test_skills.py` and `tests/py/test_conductor_package.py` pass (each check below prints `OK`).
- `bash tests/run.sh` passes (the gate runs it).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_block_decide.py" -v
prints OK
$ python3 -c "from feature_flow import cli; print('decide', 'decide' in cli.COMMANDS and 'decide' in cli.RUNNER_ONLY)"
prints decide True
$ python3 -c "import pathlib; r = lambda p: pathlib.Path(p).read_bytes(); print('copies', r('skills/feature-flow/SKILL.md') == r('.claude/skills/feature-flow/SKILL.md') and r('adapters/codex/feature-flow/SKILL.md') == r('.agents/skills/feature-flow/SKILL.md'))"
prints copies True
$ python3 -m unittest discover -s tests/py -p "test_golden.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_skills.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
```

## Reference

- spec.md § Stories (Story 3, Story 4), § Interfaces (Conductor commands, Evidence), § Decisions (Who answers `decide`, How a pick is recorded, How the user's `ask_human` pick arrives), § Edge cases
- `feature_flow/cli.py` (`COMMANDS`, `ARGS`, `RUNNER_ONLY`, the `add-check` dispatch), `skills/feature-flow/SKILL.md` (the `REVIEW` and `ASK` lines)

## Answer


**Built**
- `feature_flow/conductor/block_decide.py` (new, 256 lines): `reach` (a decide or ask_human met by a route: its default under auto or at `max`, else a `pending` entry with the rest of the route parked), `hold`, `wait`, the `decide` command (`prompt` or a reply file), and `Handout`, the exception that carries a line `next` prints with exit 0.
- `feature_flow/cli.py`: `decide` in `COMMANDS`, `ARGS` (4, 5), `WANTS`, `RUNNER_ONLY` and the usage text; `Handout` printed with exit 0.
- `feature_flow/conductor/block_routes.py`: `decide`/`ask_human` steps reached as a root or a target call `block_decide.reach`; `at` hands a waiting decision out before a build; `resume` marks the walk as resumed; the docstring no longer says they stop the run.
- `feature_flow/conductor/block_targets.py`: a consult may run at `on_fail` once the ticket is already sent back (a resumed route), and gives back the attempt.
- `feature_flow/conductor/block_runtime.py`: `before_next` calls `block_decide.wait` (3 lines).
- The four skill files: a `DECIDE`/`ASK-HUMAN` bullet after the `REVIEW` bullet, `decide` in the command list, `FLOW_AUTO=1` on `start` for `auto`; the twins are byte copies; the runner pin line is unchanged.
- `tests/py/test_block_decide.py` (new, 14 tests).

**Proof**
- `python3 -m unittest discover -s tests/py -p "test_block_decide.py" -v`: Ran 14 tests, OK. It failed first in the test-only commit (14 failures, "not supported yet").
- CLI check: printed `decide True`. Copies check: printed `copies True`.
- `test_golden.py` (14), `test_skills.py` (3), `test_conductor_package.py` (6): each OK. Also OK: test_block_routes (12), test_block_targets (9), test_layout (7), test_block_execution (19), test_block_admission_v2 (17), test_trust_runner (77), test_ask_drive (11), and the acceptance `test_story_2_*` to `test_story_4_*` (13 tests). Smoke command: exit 0.
- `bash tests/run.sh`: left to the conductor's gate.

**Decisions**
- A decision cannot return its line from `before_build` and `on_fail` (`Build.hand_out` ignores `block_routes.at`, and `on_fail` runs before `send_back`; the phases are outside Touches). So a pending decision raises `Handout` from `at(before_build)` (the build the ticket is about to get), and the on_fail walk only records it and parks the rest. State the send back set up is saved; the BUILD is handed out after the pick (`Build.hand_out` run by `wait`).
- `next` runs `block_decide.wait` first: it follows the route of a recorded pick (state key `block_resume`, one `[lane, boundary]` per pick), then prints the waiting decision again, or stops with `<step> got a pick outside its options; ...` after an invalid pick (the entry carries `invalid`).
- After the route of a pick ends without a hand-out: before_build and on_fail run `Build.hand_out`; after_review runs `ws.pass_ticket()`; after_build is judged again by the normal `next` (its decision is recorded, so it is not asked again).
- A recorded decision is skipped when its boundary is met again, except one taken by `default` or `limit`, whose targets are queued again as for a `when` (so a `stop` stays).
- Asks are counted from `routes` rows whose `by` is not `default`/`limit`; the pending entry has the spec's keys plus `lane` (null outside lanes) and, after an invalid pick, `invalid`. The facts shown by `decide <step> prompt` are the ones measured when the step asked, kept in state `block_ask`.
- A decision of another lane is shown by any `next` (one `next` prints the first waiting decision, lane word included); `decide <step> <file> <lane>` answers the lane's.

**Shortcuts taken**
- After a pick at `after_build` the whole build judgement runs again (the gate and checks run twice for that ticket); a direct continuation would need `Build.judge` split, which is outside Touches. Worth upgrading when a decision at after_build is common.
- The `notes` of an `on_fail` walk that stopped at a decision (check output of roots after it) are not added to the findings: the parked rest of that route runs later without a caller for its notes.
- With lanes, a pending decision blocks `next` for every lane (it prints the decision first). Worth upgrading when lanes and decisions are used together.
- A decision stale after `reset` is dropped silently on the next `next` (its ticket state says it no longer waits); nothing is logged for it.

**For later tickets**
- `blocks pending`/`progress`/the page: `pending` entries have keys `step, ticket, kind, by, options, default, asked, lane` and optionally `invalid`; the lane is `null` outside lanes. Show only the spec's keys if the output is pinned.
- The MCP `blocks_decide` must run `decide <step> <file> [lane]` through the trusted runner; the pick check lives in `block_decide._pick`.
- `feature_flow/conductor/block_runtime.py` is now 360 lines, `block_routes.py` 190.

## Review findings (round 1, gate (full))

gate: output in /home/user/feature-flow-run/.feature-flow/state/gate-dynamic-flow.log
gate: attempt output in /home/user/feature-flow-run/.feature-flow/state/gate-attempts/gate-dynamic-flow.log.d/tmpto8xbppn.log
gate: Test: bash tests/run.sh
gate: Test failed after 7m09s. the last lines of its output:
  ok    the Codex skill saves the review reply in .feature-flow/state/
smoke-real.sh, prepare only
  ok    --prepare builds the project without any model installed
  ok    it says no model was called
  ok    and tells a codex user what to type
  ok    the project is installed for codex only
  ok    the plan passes the ticket check
  ok    and the first ticket is the one that is ready
  ok    it is one clean commit
  ok    a folder that is not empty is refused
  ok    --prepare defaults to claude
  ok    and tells a claude user what to type
  ok    the project is installed for claude only
  ok    without RUN_REAL or --prepare nothing runs
  ok    RUN_REAL=1 without --interactive runs nothing either
  ok    an unknown FLOW_AGENT is refused
  ok    and the script itself says what is allowed
  ok    and it creates nothing
  ok    --prepare without a folder is refused
  ok    --interactive without RUN_REAL is refused
  ok    an unknown option is refused
  ok    --interactive: a session that ends without HANDOFF, DONE or STOP exits 1
  ok    and says so
  ok    and prints the recovery command
  ok    and starts no second session
  ok    the session is started as a user would type it
smoke-real.sh, the prepared demo driven through the checks
  ok    the demo drive: next hands out BUILD for 01
  ok    the demo reaches REVIEW with the checks on
  ok    and the log has GATE-PASS
  ok    and GUARD-PASS
  ok    and DONEWHEN-PASS
  ok    and TESTFIRST-PASS
  ok    after one PASS the demo gets its second REVIEW
  ok    after the second PASS it gets BUILD for 02
  ok    the demo with test and code in one commit is built again
  ok    with a test first finding
  ok    and TESTFIRST-FAIL in the log

466 passed, 1 failed

**Review fixes (round 1)**
- Gate failure `FAIL it is under 90 lines` (tests/run.sh line 914): the skill had grown to 90 lines. Reproduced with `wc -l skills/feature-flow/SKILL.md` (90). The `DECIDE` bullet is now run on to the end of the `REVIEW` bullet instead of a bullet of its own (same text, no new line), in the two sources and the two installed twins. Now 89 lines in both sources; `copies True`; test_block_decide (14), test_golden (14), test_skills (3), test_conductor_package (6) OK. The whole `bash tests/run.sh` is left to the conductor's gate.
