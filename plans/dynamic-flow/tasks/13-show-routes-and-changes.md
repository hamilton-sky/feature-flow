# Show routes, decisions and changes in progress, replay, the report, eval and the Flow tab

Type: task
Status: open
Blocked by: 07, 09, 11
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Acceptance: python3 -m unittest discover -s plans/dynamic-flow/acceptance -p "test_story_9_*.py" -v
Touches: feature_flow/plan/block_progress.py, feature_flow/plan/block_history.py, feature_flow/commands/block_mcp_schemas.py, feature_flow/commands/report.py, feature_flow/commands/evaluate.py, feature_flow/commands/eval_blocks.py, feature_flow/pages/flow_plan.py, tests/py/test_block_views_v2.py

Every view reads the version 2 evidence the run keeps (spec.md § Interfaces, Evidence) and shows it only when the evidence is version 2, so a run with version 1 evidence, or none, shows byte for byte what 0.49.0 showed (spec.md § Stories, Story 9).

- `feature_flow/plan/block_progress.py`'s `collect`: for version 2 evidence, add `routes`, `changes` and `pending` (as recorded) and `current_step` (the pending decision's or change's step, else the step of the latest route, else `null`); `next_action` names the waiting decision or change.
- `feature_flow/plan/block_history.py`'s `replay`: add one event per route (`kind` `route`) and per change (`kind` `change`), sorted with the others by `sequence`. In `feature_flow/commands/block_mcp_schemas.py`, add the two event variants to the replay events' `oneOf` and the new optional fields to the progress result, so `blocks_progress` and `blocks_replay` still pass their output schemas.
- `feature_flow/commands/report.py`: after the existing parts, a `Block Flow` part, only for version 2 evidence: one line per route, `route <step> -> <selected> by <by> (ticket <NN>)`, and one per change, `change <class> <digest12> <outcome>`.
- `eval`: `feature_flow/commands/evaluate.py` is at 663 of its 700 lines (`tests/py/test_layout.py`), so put the summary in `feature_flow/commands/eval_blocks.py` (new) and call it in one line where `eval.json` is assembled: a `block_flow` object, only for version 2 evidence, shaped as spec.md § Interfaces (Evidence) gives: `routes` `{total, by}` and `changes` `{total, by_outcome, by_class}`.
- The Flow section (`feature_flow/pages/flow_plan.py`'s `flow_markdown`, through the same labelled literal blocks): `Current step`; per pending decision `Decision`, `Ticket`, `Answered by`, `Options`, `Default`; per change `Change`, `Class`, `Outcome`, `Digest`, and for a waiting one the two commands that approve or discard it; per route `Route`, `Selected`, `By`, `Reason`, with the exact labels and meanings of spec.md Story 9. The replay and progress shapes are in spec.md § Interfaces (Evidence). `build_section` marks the step current while a decision or change waits.

Add `tests/py/test_block_views_v2.py` (new): from a recorded version 2 run (driven as the earlier Block Flow tests drive one, with a route, a pending decision and a refused and an adopted change), `blocks progress` and `blocks replay` show them in order and pass the MCP output schemas; `feature-flow report` prints the `Block Flow` lines; `--eval`'s `eval.json` has `block_flow`; the Flow section lists the pending decision and the waiting change with its commands; and from a version 1 run, each view's output equals what it was before this ticket (compare with the existing tests' expectations: `tests/py/test_block_progress.py`, `test_block_history.py`, `test_report.py`, `test_evaluate.py` and `test_flow_plan.py` pass unchanged).

- Ordering: the book's ticket (11) also edits `block_mcp_schemas.py`, so this ticket is built after it and adds its event variants and progress fields to the file as 11 left it.

## Not in this ticket

- `blocks pending` and the MCP's `blocks_pending`: the MCP tools' ticket, which reads `collect`'s `pending`.
- Approving from the page: not in scope (spec.md § Scope).

## Done when

- `python3 -m unittest discover -s tests/py -p "test_block_views_v2.py" -v` prints `OK`.
- The existing view tests pass unchanged (each check below prints `OK`).
- `bash tests/run.sh` passes (the gate runs it, with `tests/py/test_layout.py`'s line limits).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_block_views_v2.py" -v
prints OK
$ python3 -m unittest discover -s tests/py -p "test_block_progress.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_block_history.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_report.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_evaluate.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_flow_plan.py"
prints OK
```

## Reference

- spec.md § Stories (Story 9), § Interfaces (Evidence), § Decisions (Where views show version 2 data)
- `feature_flow/plan/block_progress.py` (`collect`), `feature_flow/plan/block_history.py` (`replay`), `feature_flow/commands/block_mcp_schemas.py` (`_EVENTS`, `OUTPUT_SCHEMAS`), `feature_flow/pages/flow_plan.py` (`build_section`, `flow_markdown`), `feature_flow/commands/evaluate.py`

## Answer

