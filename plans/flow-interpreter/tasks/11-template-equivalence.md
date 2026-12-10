# Prove each mode's template as flow.json equals the same session without it

Type: task
Status: open
Blocked by: 05, 06, 07, 08, 09
Test first: no
Level: 2
Floor: allow skip
Touches: tests/py/test_golden_flow.py (new)

The first half of the bar: with `flow.json` = `mode_flow_v3(<mode>)` committed and approved, the conductor prints the same lines as without it, for each mode. `tests/py/test_golden.py` plays whole sessions through the CLI (`Session`, scenarios per mode, `compare`). Add `tests/py/test_golden_flow.py` (new) that, for the scenario of each of the five modes (the golden scenarios already cover serial, fast/small, lanes with careful, feature with checkpoints and the failing feature review; `explore` and `fix` need only their short session), plays the session twice in fresh repos, once as the recording does and once with `plans/f/flow.json` written from `mode_flow_v3(<the scenario's mode>)` and committed with the plan (and the commands.md `Mode:` line the scenario sets), run through `FLOW_TRUSTED=1` as the golden scenarios already are, and asserts that the two recordings are equal in the calls section (command, exit code, stdout) and in the log events once the `BLOCK-STEP` lines are removed. It imports the harness from `test_golden` (no copy). A difference is a bug in the interpreter, not in the test: fix it in the ticket that owns the code only by stopping for a re-plan, never by editing a recording or loosening the comparison.

The only skip allowed in this ticket is the optional-extra guard, `unittest.skipUnless(find_spec("jsonschema"), ...)` or the same for `mcp`; any other skip, or a skip of another kind, is a floor failure.

## Not in this ticket

- Changing `tests/py/golden/` or `tests/py/test_golden.py`.
- The acceptance suite of `plans/flow-interpreter/acceptance/`: the conductor runs it itself.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_golden_flow.py"` prints `OK`.
- `python3 -m unittest discover -s tests/py -p "test_golden.py"` prints `OK` (recordings unchanged).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_golden_flow.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_golden.py"
prints OK
```

## Reference

- spec.md, Story 1
- `tests/py/test_golden.py` (`Session`, `Golden`, `compare`; read-only), `tests/py/helpers.py` (`Repo`), `tests/py/golden/` (read-only)

## Answer

