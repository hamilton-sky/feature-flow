# Hand decide and ask_human steps to their role or the user, with defaults when unattended

Type: task
Status: open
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

