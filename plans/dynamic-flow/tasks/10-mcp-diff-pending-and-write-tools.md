# Add blocks diff and pending, and the MCP write tools behind --write and the run's token

Type: task
Status: claimed
Blocked by: 11, 13
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Builder: backend
Reviewer: security
Acceptance: python3 -m unittest discover -s plans/dynamic-flow/acceptance -p "test_story_8_*.py" -v
Touches: feature_flow/commands/block_mcp.py, feature_flow/commands/block_mcp_write.py, feature_flow/commands/block_mcp_schemas.py, feature_flow/commands/block_api.py, feature_flow/commands/blocks.py, tests/py/test_blocks_mcp.py, tests/py/test_blocks_write.py

spec.md § Stories (Story 8) and § Interfaces (`feature-flow blocks` CLI, MCP tools).

**Two read commands, CLI and MCP** (`feature_flow/commands/block_api.py`, `blocks.py`, `block_mcp.py`):

- `blocks diff FILE|-` and `blocks_diff {flow}`: validate the flow as `blocks validate` does, then `block_ratchet.classify(mode_flow(flow["flow"]), flow)` → `{"mode", "class", "changes"}`; a flow whose `flow` is not a mode is the error `no_template`; an invalid flow prints the validation result and exits 1, as `validate` does.
- `blocks pending FEATURE` and `blocks_pending {feature}`: from `block_progress.collect`'s `pending`, `{"decisions": [...], "change": null | {...}}` with who may answer each (a role, or `user`) and, for a waiting change, the `--approve` and `--discard` commands. Evidence reads stay scoped to the server's repository, as `progress` is.
- Both MCP tools are listed only with `--write` (the brief puts them behind it), with `readOnlyHint` true and an output schema in `block_mcp_schemas.py`; without `--write` each is `unknown_tool`. They need no session or trust argument.

**Tools behind `feature-flow blocks mcp --write`** (new flag on the `mcp` subcommand; without it, `list_tools` is exactly the read set and the five names below are `unknown_tool`). `blocks_diff` and `blocks_pending` above are two of the five; the three write tools go in `feature_flow/commands/block_mcp_write.py` (new); each has `readOnlyHint` false, `destructiveHint` false and `openWorldHint` false:

- `blocks_save_draft {feature, flow}`: a plain feature name (`feature_flow/infra/state.py`'s `plain_feature`), an existing `.feature-flow/state/draft/<feature>/` folder, and a flow that validates (floor included); then writes `flow.json` there (canonical JSON, a trailing newline) and returns `{"saved": true, "path"}`. Otherwise an error result (`invalid_feature`, `no_draft`, `invalid_flow` with the issues) and nothing written. It never writes anywhere else.
- `blocks_propose {feature, proposal, session, trust}`: writes the proposal to `.feature-flow/state/propose-<feature>.json` and runs the trusted runner's `propose <that file>` exactly as the CLI does (`_RUNNER_LOADER`, `_RUNNER_PIN`, the `scripts_folder` runner), with `FLOW_SESSION` and `FLOW_TRUST` set from the arguments in the child's environment only. Returns `{"class", "digest", "outcome", "lines", "trust"}` (`trust` from the runner's `TRUST` line). It has no approval argument and never runs `approval=` or `discard=`.
- `blocks_decide {feature, step, role, pick, reason, session, trust, lane?}`: refuses an `ask_human` step (`user_decision`) and a `role` other than the pending step's `by` (`wrong_role`), from `collect`'s `pending`; otherwise writes `DECIDE: <pick> <reason>` to `.feature-flow/state/flow-decide-<feature>.txt` and runs the trusted runner's `decide <step> <file> [lane]`. Returns `{"step", "pick", "lines", "trust"}`.
- A runner refusal because of the session or the trust token is the error `session_refused`, with nothing changed; any other `STOP` is the error `stopped` with the line.

Update `tests/py/test_blocks_mcp.py`'s pinned tool set and argument lists for the `--write` set (and nothing else in it). Add `tests/py/test_blocks_write.py` (new), skipping without the `mcp` extra as `test_blocks_mcp.py` does: the CLI `diff` and `pending` and their MCP twins agree; without `--write` none of the five tools is listed and each is `unknown_tool`; with it `blocks_diff` and `blocks_pending` are listed; with it, `blocks_save_draft` writes a valid flow into the draft folder and refuses an invalid one, a missing draft folder and a name with a slash, writing nothing; `blocks_propose` with a wrong session returns `session_refused` and the run is unchanged, and with the right one returns the class and `pending` for a scope change, which stays waiting; `blocks_decide` refuses an `ask_human` and a wrong role, and records a valid pick for a pending `decide`.

## Not in this ticket

- The book's MCP tools (`blocks_book`, `blocks_page`): the book's ticket.
- Approving a change through MCP: never (spec.md § Scope).

## Done when

- `python3 -m unittest discover -s tests/py -p "test_blocks_write.py" -v` prints `OK`.
- `python3 -m unittest discover -s tests/py -p "test_blocks_mcp.py" -v` prints `OK`.
- `feature-flow blocks diff` of the careful template is `none` (the check below prints `"class": "none"`).
- `bash tests/run.sh` passes (the gate runs it).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_blocks_write.py" -v
prints OK
$ python3 -m unittest discover -s tests/py -p "test_blocks_mcp.py" -v
prints OK
$ python3 -c "import json, subprocess, sys; f = subprocess.run([sys.executable, '-m', 'feature_flow', 'blocks', 'mode', 'careful'], capture_output=True, text=True).stdout; print(subprocess.run([sys.executable, '-m', 'feature_flow', 'blocks', 'diff', '-'], input=f, capture_output=True, text=True).stdout)"
prints "class": "none"
```

## Reference

- spec.md § Stories (Story 8), § Interfaces, § Decisions (MCP write gating), § Edge cases
- `feature_flow/commands/block_mcp.py` (`_server`, `operations`, `call_tool`), `feature_flow/commands/blocks.py` (`_add_check`, `_trusted_check`, `_RUNNER_LOADER`), `tests/py/test_blocks_mcp.py`

## Answer

