# Give drive's call timeout from the gate's, and let drive make a depth call

Type: task
Status: open
Blocked by: 05
Test first: yes
Level: 3
Story: depth-command
Floor: allow flow-edit
Builder: backend
Acceptance: python3 -m unittest discover -s plans/orchestrator-depth/acceptance -p "test_story_6_*.py" -v
Touches: feature_flow/commands/drive.py, tests/py/test_drive.py, tests/py/test_drive_progress.py

The two changes to `feature_flow/commands/drive.py` (spec.md, Story 6, Story 4's last bullet, Decisions on the timeout and on `--depth`).

- **The timeout.** Replace the constant `CALL_TIMEOUT = 1800` by `call_timeout(environ)`: `(3 * minutes + 5) * 60` seconds where `minutes` is `FLOW_GATE_TIMEOUT` read the way `settings.py` reads it (`_env_int`: a whole number, default 30), and `30` when it is `0` (no limit). `Driver.call` uses it (`patient(..., self.call_timeout)`, computed once in `__init__` from the environment) and its `Wake("stop", "flow-trust.py did not answer in %d seconds")` text reports the real number. A bad value is the same `Usage` exit 2 as a bad `FLOW_PROGRESS` (check how `main` handles `progress_interval`'s `ValueError`). Add `drive <feature> --print-timeout`: prints `CALL-TIMEOUT <seconds>` from `call_timeout(os.environ)` and exits 0 without a conductor call (spec.md, Story 6). Keep `PROGRESS_SECONDS = 180` and `FLOW_PROGRESS`: no change to the interval.
- **`--depth`.** `_parse` accepts `--depth "<story> <action> ... <reason>"`, repeatable (a value is one argument; a missing value is `Usage`). `Driver` gets the list; before `loop()` (in `run`, after `pick_up`) it makes one `self.call("depth", *words)` for each, prints each reply line, and carries on. A reply that starts `STOP` is a wake (use `checked`); `DEPTH-REFUSED` is printed and the run goes on. The `USAGE` string shows the option.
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
$ python3 -c "from feature_flow.commands import drive; print(drive.call_timeout({}), drive.call_timeout({'FLOW_GATE_TIMEOUT': '10'}))"
prints 5700 2100
$ FLOW_GATE_TIMEOUT=10 python3 -m feature_flow drive orchestrator-depth --print-timeout
prints CALL-TIMEOUT 2100
```

## Reference

- spec.md § Story 6, Story 4, Decisions (drive's timeout, `drive` entry for `depth`)
- `feature_flow/commands/drive.py` (`CALL_TIMEOUT`, `Driver.call`, `patient`, `_parse`, `progress_interval`), `feature_flow/conductor/settings.py` (`_env_int`), `tests/py/test_drive.py` (the timeout test), `tests/py/test_drive_progress.py`

## Answer

