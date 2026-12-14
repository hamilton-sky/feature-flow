# Read a `Story:` grouping from the plan and lint it

Type: task
Status: resolved
Blocked by: —
Test first: yes
Level: 3
Story: story-builds
Floor: allow flow-edit
Builder: backend
Acceptance: python3 -m unittest discover -s plans/stories/acceptance -p "test_story_1_*.py" -v
Touches: feature_flow/plan/tickets.py, feature_flow/plan/stories.py, feature_flow/plan/lint.py, tests/py/test_stories_lint.py, tests/py/test_lint.py, tests/py/test_status.py

Add the grouping to the plan and check it (spec.md, Story 1, Interfaces, Decisions on where the depth is written). Nothing builds or reviews differently yet.

- `tickets.Graph` (`feature_flow/plan/tickets.py`) reads a header line `Story: <name>` in the first 20 lines like it reads `Level:`: `hasstory` and `story` (the first word of the value, as written), keyed by ticket number.
- `feature_flow/plan/stories.py` (new), standard library only and pure:
  - `DEPTHS = ("strict", "light", "lightest", "none")`.
  - `read(graph, commands_text)` returns the plan's stories as an ordered list of `Story(name, depth, numbers)`: one per distinct `Story:` name, ordered by first ticket number, `numbers` ascending; `depth` is the value of the `Story <name>:` line of `commands_text` (read with `tickets.commands_text_value(text, "Story " + name)`), `""` when there is none.
  - `problems(graph, commands_text)` returns one error line per problem, none for a plan without `Story:` lines and without `Story <name>:` lines, in this order:
    - a ticket's story has no depth line: `NN: Story <name> has no depth. add "Story <name>: strict|light|lightest|none" to commands.md`
    - a depth not in `DEPTHS`: `NN: Story <name> depth "<value>" must be strict, light, lightest or none` (once per story, on its first ticket)
    - a story with fewer than 3 or more than 5 tickets: `commands.md: Story <name> has <n> tickets, a story has 3 to 5`
    - a `Story <name>:` line with no ticket: `commands.md: Story <name> names no ticket`
    - a story whose ticket numbers are not consecutive: `NN: Story <name> tickets are not numbered one after another`
    - a story ticket blocked by a ticket with a higher number: `NN: Story <name> ticket is blocked by <m>, numbered after it`
    - when the plan has stories: a `Gate:` line other than `Gate: off unsafe`: `commands.md: a plan with stories sets its own gate. remove the Gate: line`; and a `Mode:` of `careful` or `fix`: `commands.md: stories need Mode: feature or small, not <mode>`.
  A story name must be lower case letters, digits and hyphens; another name is `NN: Story name "<name>" must be lower case letters, digits and hyphens`.
- `lint()` in `feature_flow/plan/lint.py` adds those errors to its own, so `flow-status.py <feature> --lint` prints them and exits 1 (and `plan-accept`, which runs the lint rules, refuses). `--check` is unchanged. A plan with no `Story:` line gets no new output.
- Tests, failing first: `tests/py/test_stories_lint.py` (new) builds small plans in a temp folder and runs `read` and `problems`, and the `--lint` command for the exit code and the lines: a good plan, each problem above, a plan with no story (no new lines, same exit), a resolved ticket counted in its story; `tests/py/test_lint.py` and `tests/py/test_status.py` only where the added field changes what they pin.

## Not in this ticket

- Building or reviewing a story: tickets 05 and 06 read `read(...)`.
- Showing a story column in `flow-status.py` or on the plan page.
- Stopping `FLOW_LANES` above 1, a `Lanes:` number or `FLOW_RELAY` with stories: that is a run-time stop, ticket 05.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_stories_lint.py"` prints `OK`.
- `python3 -m unittest discover -s tests/py -p "test_lint.py"` prints `OK`, and `python3 -m unittest discover -s tests/py -p "test_status.py"` prints `OK`.
- `python3 scripts/flow-status.py agent-contract --check` still prints `OK` (a finished plan without stories).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_stories_lint.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_lint.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_status.py"
prints OK
$ python3 scripts/flow-status.py agent-contract --check
prints OK
```

## Reference

- spec.md § Story 1, Interfaces, Decisions (Where a story's depth is written)
- `feature_flow/plan/tickets.py` (`Graph._read`, `commands_text_value`), `feature_flow/plan/lint.py` (`lint`, `plan_problems`), `tests/py/test_lint.py`

## Answer

**Built**: `feature_flow/plan/tickets.py` (Graph `hasstory`/`story`, first word as written), new `feature_flow/plan/stories.py` (`DEPTHS`, `Story`, `read`, `problems`), `feature_flow/plan/lint.py` (adds `stories.problems` to its errors), new `tests/py/test_stories_lint.py` (13 tests). `test_lint.py` and `test_status.py` needed no change.

**Proof**: `python3 -m unittest discover -s tests/py -p "test_stories_lint.py"` Ran 13 tests, OK; `test_lint.py` Ran 10, OK; `test_status.py` Ran 29, OK; `python3 scripts/flow-status.py agent-contract --check` printed `OK: 8 tickets, 0 ready now`; also test_levels, test_stdlib_imports, test_layout OK and the story_1 acceptance file Ran 10, OK. The test-only commit e7e93ba failed on the missing `feature_flow.plan.stories` import.

**Decisions**: error order is by category across the plan (name, depth, size, orphan depth line, numbering, blockers, gate/mode). A `Gate:` line is found by a line regex, so any value but `off unsafe` is an error. Mode is read as its first word, lower-cased.

**Shortcuts taken**: none.

**For later tickets**: `stories.read(graph, commands_text)` returns `Story(name, depth, numbers)` namedtuples; depth is `""` when missing. Only the lint calls `problems`; a plan with no `Story:` or `Story <name>:` line gets no new output.
