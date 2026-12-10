# Show routes, decisions and changes in progress, replay, the report, eval and the Flow tab

Type: task
Status: resolved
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

**Built**: `feature_flow/plan/block_progress.py` (`_flow_view`: `routes`, `changes`, `pending` = `{decisions, change}`, `current_step`, and a `next_action` naming the waiting decision or change, version 2 only), `feature_flow/plan/block_history.py` (route and change events), `feature_flow/commands/block_mcp_schemas.py` (route/change event variants; progress `version` now 1 or 2; the four new progress fields optional via a new `*optional` argument of `_history`), `feature_flow/commands/report.py` (`block_flow`, the `Block Flow` part), `feature_flow/commands/eval_blocks.py` (new), `feature_flow/commands/evaluate.py` (one line plus the import: 663 to 664 lines), `feature_flow/pages/flow_plan.py` (`Current step`, `Decision` blocks, `Change` blocks with the approve and discard commands for a waiting one, `Route` blocks; `build_section` is current while a decision or change waits), `tests/py/test_block_views_v2.py` (new, 6 tests, committed alone first).

**Proof**:
- `python3 -m unittest discover -s tests/py -p "test_block_views_v2.py" -v`: Ran 6 tests, OK (at the test-only commit it had 3 errors and 2 failures).
- `test_block_progress.py` (8), `test_block_history.py` (2), `test_report.py` (9), `test_evaluate.py` (14), `test_flow_plan.py` (7): each OK, unchanged. Also OK: `test_blocks_mcp.py`, `test_reality.py`, `test_layout.py`, `test_block_schemas_v2.py`, `test_block_decide.py`, `test_block_propose.py`, `test_block_execution.py`.
- `python3 -m unittest discover -s plans/dynamic-flow/acceptance -p "test_story_9_*.py"`: Ran 7 tests, OK.
- Smoke command: exit 0.
- `bash tests/run.sh`: left to the conductor's gate.

**Decisions**: `pending` in the views is `{"decisions", "change"}` as `blocks pending` prints it (the evidence keeps a flat list; `lane` is dropped). A change record has no step, so `current_step` is the first pending decision's step, else the latest route's step (a waiting change keeps the step the run is at), else null. The version 1 path adds no key anywhere, so its output is unchanged. The test builds version 2 evidence directly with `encode` and the `.trust` manifest (as `test_block_progress.py` does) instead of driving a run; the acceptance test for story 9 drives a real one and passes.

**Shortcuts taken**: none.

**For later tickets**: `collect` now carries `pending` as `{decisions, change}`; the `blocks pending` ticket can read it from there.

## Review findings (round 1, gate (full))

gate: output in /home/user/feature-flow-run/.feature-flow/state/gate-dynamic-flow.log
gate: attempt output in /home/user/feature-flow-run/.feature-flow/state/gate-attempts/gate-dynamic-flow.log.d/tmp_nq0irst.log
gate: Test: bash tests/run.sh
gate: Test failed after 7m04s. the last lines of its output:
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

## Answer (round 2)

**Review fixes**: gate finding `the conductor and Forkboard import only the standard library (from collections import Counter)`: `eval_blocks.py` no longer imports `collections`; a small `_count` helper counts with a dict. Reproduced by running the allowlist grep from `tests/run.sh` (empty output now). `test_block_views_v2.py`, `test_evaluate.py`, `test_layout.py`, `test_block_progress.py`, `test_block_history.py`, `test_report.py`, `test_flow_plan.py` and acceptance story 9 all print OK. `bash tests/run.sh`: left to the conductor's gate.
