# Add the depth command: add, remove or lighten a story's review blocks inside the safety floor

Type: task
Status: open
Blocked by: 03
Test first: yes
Level: 3
Story: depth-command
Floor: allow flow-edit
Builder: backend
Acceptance: python3 -m unittest discover -s plans/orchestrator-depth/acceptance -p "test_story_4_*.py" -v
Touches: feature_flow/conductor/depth.py, feature_flow/conductor/stories.py, feature_flow/cli.py, feature_flow/plan/lint.py, feature_flow/conductor/settings.py, tests/py/test_depth.py, tests/py/test_lint_conductor_text.py, tests/py/test_story_review.py, feature_flow/conductor/buildchecks.py, feature_flow/conductor/checkpoint.py, tests/py/test_story_drive.py

The command and its floor (spec.md, Story 4, Interfaces, Decisions). New file `feature_flow/conductor/depth.py` (new; standard library only; under 400 lines, `facade.py` is at 299 of 300 and gets no change).

- **Grammar.** `depth <story> lighten <reason...>`, `depth <story> add <block> <reason...>`, `depth <story> remove <block> <reason...>`. The reason is the rest of the line, one line of at least 3 characters, no newline. Wrong shape, unknown story (not in the plan) or unknown block is `Stop` with the usage. `cli.py`: add `depth` to `COMMANDS`, `ARGS` (3 or more words), `WANTS`, `RUNNER_ONLY` and `USAGE`, and dispatch to `depth.run(conductor, args)`; `plan/lint.py`'s `CONDUCTOR_COMMANDS` gets it too (a test pins the two lists together).
- **The ladder.** Depth levels `strict` (a pair), `light` (one reviewer), `lightest` (one reviewer, diff only). `lighten`: one step down. `remove second-reviewer`: strict -> light. `remove reviewer-commands`: light -> lightest. `add` reverses them (`add second-reviewer`: light -> strict, `add reviewer-commands`: lightest -> light). A block already in the wanted state is a refusal with the line `nothing to change`.
- **The floor, in one function** `depth.floor(...)` that returns the name of the floor a change would break, or None: blocks `smoke`, `quick-check`, `floor-guard`, `footprint`, `full-test`, `acceptance`, `final-review` (the safety floor, every action on them, refused); a story with a level 3 ticket (ticket 01's `stories` level) never goes to `lightest` (floor `level-3-story-light`); a story planned `none` takes no change (floor `final-review`); a story whose review is under way (`story_review` set) or already closed takes no change (refused as `no effect now`, not a floor). With `FLOW_DEPTH_LOCK=1` (read through `settings.py` beside the other `FLOW_` flags) `lighten` and `remove` are refused naming `FLOW_DEPTH_LOCK`; `add` is not.
- **State and effect.** A change writes the run-state key `story_depth` (`<story>=<depth>` pairs, space separated). `depth.effective(c, story)` is that depth, else the planned one, raised to `strict` for a story with a level 3 ticket as ticket 01 does; `stories.begin_review` takes the depth from `depth.effective` instead of `found.depth`. The planned depth is `commands.md`'s, read at HEAD, never written.
- **The log and the reply.** A change logs and prints `DEPTH <story> <from>-><to> <reason>`. A refusal prints `DEPTH-REFUSED <story> <from>-><to> floor <name>: <reason>` (for the lock, `floor FLOW_DEPTH_LOCK`), logs the same line, makes no change and exits 1 (the CLI's handling of `block_propose.Refused` is the model: a small exception class caught in `cli.main`, not a `STOP`, so drive does not wake on it).
- Tests, each failing first, in `tests/py/test_depth.py` (new; the plan setup of `tests/py/test_story_drive.py` is the model) and `tests/py/test_story_review.py`: each action and its `DEPTH` line; a story lightened to `light` is reviewed by one reviewer; each of the seven floor names refused with the name in the printed line and in the log, and no state change; a level 3 story refused at `lightest`; a `none` story; the lock refuses `lighten` and allows `add`; a missing reason and an unknown story are usage errors. `tests/py/test_lint_conductor_text.py` still pins the two command lists together.
- **A reopened story ticket keeps its test-first pass** in `feature_flow/conductor/buildchecks.py` and `feature_flow/conductor/checkpoint.py`. When a story failure (story review fail, story-end full run fail, acceptance fail) or a footprint send-back reopens a story ticket whose test-first check already passed in this run, the rebuild keeps that pass instead of running test-first again from a new start. Today the new start is after the ticket's failing-test commit, so the check stops with `TESTFIRST-LOST-START`, and `resume` then counts later tickets' commits as the reopened ticket's. Log a stable line `TESTFIRST-KEPT <ticket>`. Test, failing first, in `tests/py/test_story_drive.py`: a reopened story ticket whose test-first passed earlier is not stopped by `TESTFIRST-LOST-START` and the log holds `TESTFIRST-KEPT`.

## Not in this ticket

- Re-tightening after a failure and the eval counts: ticket 05. `drive --depth`: ticket 06.
- Any change to what the floor guard, the footprint check, the acceptance tests or the final review check.
- The skill text and docs for the command: ticket 07.

## Done when

- `test_depth.py`, `test_story_review.py` and `test_lint_conductor_text.py` print `OK`, and `test_depth.py` has a test for each of the seven floor names and for the lock.
- `python3 -c "from feature_flow import cli; print('depth' in cli.COMMANDS, 'depth' in cli.RUNNER_ONLY)"` prints `True True`.
- A reopened story ticket whose test-first check passed earlier in this run is not stopped by `TESTFIRST-LOST-START`: the rebuild logs `TESTFIRST-KEPT`, and `test_story_drive.py` has a test for it and prints `OK`.
- `test_conductor_package.py` and `test_golden.py` print `OK`.

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_depth.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_story_review.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_lint_conductor_text.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_golden.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_story_drive.py"
prints OK
$ python3 -c "from feature_flow import cli; print('depth' in cli.COMMANDS, 'depth' in cli.RUNNER_ONLY)"
prints True True
```

## Reference

- spec.md § Story 4, Interfaces, Design (state, log events), Decisions
- `feature_flow/cli.py` (`COMMANDS`, `ARGS`, `WANTS`, `RUNNER_ONLY`, the `propose` branch and `block_propose.Refused`), `feature_flow/conductor/stories.py` (`begin_review`), `feature_flow/conductor/settings.py` (`MODE_RULES`, `_env_int`), `tests/py/test_story_drive.py` (`setup`)

## Answer

