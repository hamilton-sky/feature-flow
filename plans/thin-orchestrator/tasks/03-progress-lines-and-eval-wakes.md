# Print progress lines while drive works, count the wakes in the eval, and add the drive_status tool

Type: task
Status: open
Blocked by: 02
Test first: yes
Level: 3
Floor: allow flow-edit
Builder: backend
Acceptance: python3 -m unittest discover -s plans/thin-orchestrator/acceptance -p "test_story_[457]_*.py" -v
Touches: feature_flow/commands/drive.py, feature_flow/commands/evaluate.py, feature_flow/commands/block_api.py, feature_flow/commands/block_mcp.py, feature_flow/commands/block_mcp_schemas.py, tests/py/test_drive_progress.py, tests/py/test_evaluate.py, tests/py/test_drive_status.py, tests/py/test_blocks_mcp.py

Give `drive` its progress line and its log, and let the eval read the wakes from that log (spec.md, Stories 4 and 5, Interfaces "Progress line", "Progress log", "Eval"). Then add the read-only `drive_status` tool to the block MCP server (spec.md, Story 7, Interfaces "Status tool", Decisions). All three share one file format: `drive` writes `.feature-flow/state/progress-<feature>.log`, the eval and `drive_status` read it.

- In `feature_flow/commands/drive.py` (new in ticket 02): add `progress_interval(environ)`, which returns the interval from `FLOW_PROGRESS` (seconds, `180` when unset, `0` off) and raises `ValueError` naming a value that is not a whole number; `drive` calls it once at the start and turns the error into an exit 2 naming it, with the other usage checks. While `drive` waits on a conductor call or an agent, a background timer prints `PROGRESS <feature> ticket <NN|-> <step> <M> min` every interval, and appends `<UTC ISO time> PROGRESS ...` to the progress log. `<step>` and the ticket are the ones `drive` is in (spec.md's list); `<M>` counts whole minutes since that step began. The timer stops before the `WAKE` line, so no progress line comes after it.
- Each `WAKE` line is also appended to the progress log as `<UTC ISO time> WAKE <reason>: ...`. The log is appended to, never rewritten, across runs of `drive`.
- In `feature_flow/commands/evaluate.py`: `wakes(folder, feature)` returns `{"total": N, "by_reason": {...}}` from the `WAKE` lines of the progress log in the state folder, or `None` when the log is missing; `build()` puts it in the record as `"wakes"`.
- In `feature_flow/commands/block_api.py`: `drive_status(top, feature)`, after `read_evidence`. `not_git_repo` when `top` is None and `invalid_feature` unless `state.plain_feature(feature)`, both as `BlockCommandError`. It reads the last 64 KiB of the progress log and the handoff file under `top/.feature-flow/state/`, each only when it is a regular file and not a symlink (else as missing), and returns the shape spec.md's Interfaces gives. It drops the handoff file's `## Resume` section and replaces the token it read from that line with `<session>` in every string it returns. It writes nothing and calls nothing.
- In `feature_flow/commands/block_mcp.py`: register it as a read-only tool named exactly `drive_status` (input `feature`, required), offered with and without `--write`. The loop that names each tool `blocks_<action>` keeps this one name as given. Its output schema goes in `OUTPUT_SCHEMAS` in `feature_flow/commands/block_mcp_schemas.py`.
- Tests in `tests/py/test_drive_status.py` (new), calling `block_api.drive_status` directly so they run without the `mcp` extra: a log with `PROGRESS` and `WAKE` lines and a handoff file with a known token give the latest of each, and the token and `FLOW_SESSION=` are nowhere in `json.dumps` of the result; no files give `[]`, `null`, `null`; `../x` and `a/b` raise `invalid_feature`; a symlinked log is treated as missing; the state folder's files are unchanged after the call. In `tests/py/test_blocks_mcp.py`, `test_discovery_and_catalog_flow_parity` expects `drive_status` beside the `blocks_*` tools (read-only, input `feature`), and one call over stdio returns the same result as the direct call.
- Tests in `tests/py/test_drive_progress.py` (new): a fixture run as in `tests/py/test_drive.py`, with a fake builder that sleeps about 3 seconds and `FLOW_PROGRESS=1`, shows at least two `PROGRESS` lines naming ticket `01` and the step `build`, the same lines in the log, and the `WAKE` line last in both; `FLOW_PROGRESS=0` gives no `PROGRESS` line; a bad `FLOW_PROGRESS` exits 2; `progress_interval({})` returns `180`, `progress_interval({"FLOW_PROGRESS": "0"})` returns `0`, and `"abc"` raises `ValueError`. In `tests/py/test_evaluate.py`: a progress log with an `ask-user` and a `done` wake gives `{"total": 2, "by_reason": {"ask-user": 1, "done": 1}}`, and no log gives `None`.

## Not in this ticket

- The loop, the wakes themselves and the handoff file: ticket 02.
- Documenting `FLOW_PROGRESS`, the eval field and `drive_status`: ticket 04.
- A `drive_status` CLI command or a status tool that writes, proposes or takes a session: not asked for; the tool is MCP-only and read-only.
- The subagent fallback and `WAKE spawn`: ticket 06, after this one.
- Any change to the conductor's own log (`flow-<feature>.log`): the progress log is `drive`'s.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_drive_progress.py"` prints `OK`.
- `python3 -m unittest discover -s tests/py -p "test_evaluate.py"` prints `OK`, with the wake count tests.
- `python3 -m unittest discover -s tests/py -p "test_drive_status.py"` and `python3 -m unittest discover -s tests/py -p "test_blocks_mcp.py"` each print `OK`.
- The drive tests still pass: `python3 -m unittest discover -s tests/py -p "test_drive.py"` prints `OK`.
- The layout rules still hold (drive.py and evaluate.py stay under 700 lines): `python3 -m unittest discover -s tests/py -p "test_layout.py"` prints `OK`.

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_drive_progress.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_evaluate.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_drive.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_drive_status.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_blocks_mcp.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_layout.py"
prints OK
```

## Reference

- spec.md § Stories 4, 5 and 7, Interfaces (Progress line, Progress log, Eval, Status tool), Edge cases, Decisions
- `feature_flow/commands/block_api.py` (`read_evidence`, `BlockCommandError`), `feature_flow/commands/block_mcp.py` (`_server`, its `operations` table), `feature_flow/plan/block_progress.py` (`collect`, for the plain-name check)
- `feature_flow/commands/evaluate.py` (`build`, `driver`), `feature_flow/infra/state.py` (`STATE_DIR`, `file_path`)

## Answer
