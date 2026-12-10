# Prove the bar end to end

Type: task
Status: resolved
Blocked by: 03, 06, 07, 09, 10, 11, 12, 13, 14
Test first: no
Level: 1

The acceptance ticket. It changes no file: it runs the map's bar and records the results in the Answer.

Run the acceptance tests (`python3 -m unittest discover -s plans/dynamic-flow/acceptance -v`, which the tester wrote from spec.md before the first ticket) and `bash tests/run.sh`, and record in the Answer: each command's last line, each story's result (stories 1 to 10, with bar cases 1 to 7 named), and each failing test with its cause. Show that the golden recordings and the trusted runner are unchanged since 0.49.0 (`git diff --stat 814d790 -- tests/py/golden scripts/flow-trust.py` prints nothing). If anything fails, do not fix it here: record it. Once every ticket is resolved, the conductor runs the acceptance tests itself and turns each failure into a fix ticket.

## Not in this ticket

- Any change to the code, the tests, the docs or `plans/dynamic-flow/acceptance/`: the tickets before this one, and the fix tickets the conductor adds.

## Done when

- `bash tests/run.sh` prints `0 failed` and exits 0.
- The golden runs pass (`python3 -m unittest discover -s tests/py -p "test_golden.py"` prints `OK`), and the recordings and `scripts/flow-trust.py` match 814d790 (the check below exits 0 and prints nothing).
- The Answer records the acceptance run's last line and each story's result.

```check
# The conductor runs this block before review.
$ bash tests/run.sh
prints , 0 failed
$ python3 -m unittest discover -s tests/py -p "test_golden.py"
prints OK
$ git diff --exit-code --stat 814d790 -- tests/py/golden scripts/flow-trust.py
exit 0
```

## Reference

- map.md § Destination (the bar), spec.md § Goal and the bar, § Stories, § Acceptance tests

## Answer

### Built

No file changed (only this Status and Answer, and a line in map.md).

### Proof

- `bash tests/run.sh`: last line `467 passed, 0 failed`, exit 0.
- `python3 -m unittest discover -s tests/py -p "test_golden.py"`: `Ran 14 tests`, `OK`.
- `git diff --exit-code --stat 814d790 -- tests/py/golden scripts/flow-trust.py`: exit 0, prints nothing.
- Acceptance run (`python3 -m unittest discover -s plans/dynamic-flow/acceptance -v`): last lines `Ran 76 tests in 277.741s` / `FAILED (failures=3, errors=1)`.

Stories (every story file passed in full; bar case in brackets):
- 1 a plan without a flow runs as before [bar 1]: 3 of 3 ok
- 2 facts send a ticket to an extra review [bar 2]: 4 of 4 ok
- 3 a fresh role decides after two failures [bar 3]: 5 of 5 ok
- 4 an unattended run takes the default [bar 4]: 4 of 4 ok
- 5 a run proposes a change to its own flow [bar 5]: 6 of 6 ok
- 6 a flow that skips the floor is refused [bar 6]: 7 of 7 ok
- 7 the book over MCP [bar 7]: 7 of 7 ok
- 8 agents write through the MCP only with the run's token: 6 of 6 ok
- 9 the user sees routes and changes: 7 of 7 ok
- 10 the planner proposes a tailored flow: 4 of 4 ok

Failing tests (all in the edge-case and interface files, none in a story file), not fixed here:
1. `test_interfaces.PythonInterfaces.test_the_book_module_serves_and_renders_one_source` (ERROR): line 85 does `chapter["id"] for chapter in chapters` and gets `TypeError: string indices must be integers`: the book module's chapters are strings, the test expects dicts with an `id`.
2. `test_edge_cases.BlocksCommands.test_blocks_diff` (FAIL): a flow with an invalid mode (`'not-a-mode'`) is refused with exit 1 (schema issue printed as JSON); the test expects exit 2.
3. `test_edge_cases.Boundaries.test_a_route_to_stop_ends_the_boundary_and_every_next_repeats_it` (FAIL, line 123): `next` exits 2 with empty output where the test expects exit 1.
4. `test_edge_cases.Proposals.test_an_invalid_proposal_is_refused_as_forbidden` (FAIL): the proposal (drops the template's `floor-guard` step) is refused as `REFUSED forbidden <hash>: Block Flow must keep the built-in careful template intact`; the test expects the message `invalid Block Flow at <path>: ...`.

### Decisions

Recorded failures instead of fixing them, as the ticket says. The run.sh and acceptance runs overlapped in time; both passed or failed independently of that.

### Shortcuts taken

none

### For later tickets

The conductor turns the four failures above into fix tickets. Failures 2 to 4 may be the tests' expectation (exit code or wording) rather than the code: the architect or tester decides.

