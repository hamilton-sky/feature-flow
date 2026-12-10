# Write the five modes out fully as version 3 documents

Type: task
Status: resolved
Blocked by: 01
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Builder: backend
Touches: feature_flow/plan/block_modes_v3.py (new), tests/py/test_block_modes_v3.py (new)

`mode_flow_v3(mode)` returns the full document of a mode: the pre-plan steps, the run-level steps and the ticket steps, with the ids in spec.md, Design (Version 3 step ids). Build it from `block_modes.mode_flow(mode)` (import its helpers or call it and extend the copy; never edit `block_modes.py`, version 1 stays frozen):

- Every step of `mode_flow(mode)` keeps its id, type and inputs, except: `tickets.inputs.steps` and `build-approved.inputs.then` gain the new ids; the `explore` agent of the `explore` mode becomes a `brainstorm` block (`type: "explore"`) with the same id `explore`'s successors need (`go-no-go` needs it); step `version` is 1 for old blocks, 3 for new ones.
- New steps, with reasons: `brainstorm` before `plan` in `careful` (required) and `feature` (`offer: true`), none in `small` and `fix`; `plan-scouts` (a `scout`, `phase: "plan"`, `enabled: "by-mode"`) before `plan` in every mode but `fix`; `tester` (needs `base-gate` where there is one, else no `needs`) before `tickets` in every build mode; `acceptance-run` (`on_fail: "acceptance-fixes"`) and `acceptance-fixes` (`fix_tickets`, `source: "acceptance"`) after `tickets` and its end checkpoints; `feature-review-fixes` (`fix_tickets`, `source: "feature-review"`) after `feature-review` where the mode has one; `plan-repair` and `handoff` (`after_tickets: "by-mode"`) at run level in every build mode; ticket steps `build-scouts` (`phase: "build"`, `enabled: "by-mode"`, `"off"` semantics for `small` as the build reason says), `ticket-ask` (`consult`, `from: "agent"`) and `review-scouts` (`phase: "review"`), placed in the order spec.md gives (scouts before `build`, `ticket-ask` after the checks and before the review).
- `ValueError` for an unknown mode, with `mode_flow`'s message.

`tests/py/test_block_modes_v3.py` (new): each mode's document passes `validate_flow` (schema, graph, ticket 01's rules); for each mode every step of `mode_flow(mode)` is present in the version 3 document with the same inputs apart from the listed exceptions; the brainstorm rule per mode; ids unique; a plain `mode_flow(mode)` is byte for byte what it was (compare with the existing `tests/py/test_block_modes.py`, which must still pass).

The only skip allowed in this ticket is the optional-extra guard, `unittest.skipUnless(find_spec("jsonschema"), ...)` or the same for `mcp`; any other skip, or a skip of another kind, is a floor failure.

## Not in this ticket

- The floor rule over these documents (ticket 03: `validate_flow` for version 3 gets its floor layer there) and the interpreter that runs them (04).
- `mode_flow` (version 1): untouched.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_block_modes_v3.py"` prints `OK`.
- All five documents are valid version 3 flows (the check below prints `valid True`).
- `python3 -m unittest discover -s tests/py -p "test_block_modes.py"` prints `OK` (version 1 untouched).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_block_modes_v3.py"
prints OK
$ python3 -c "from feature_flow.plan.block_catalog import validate_flow; from feature_flow.plan.block_modes_v3 import mode_flow_v3; from feature_flow.plan.modes import ORDER; print('valid', all(validate_flow(mode_flow_v3(m))['valid'] for m in ORDER))"
prints valid True
$ python3 -m unittest discover -s tests/py -p "test_block_modes.py"
prints OK
```

## Reference

- spec.md, Design (Version 3 step ids), Story 7
- `feature_flow/plan/block_modes.py` (`mode_flow`, `_build_steps`, `_build_flow`, `_explore_flow`; read-only), `feature_flow/plan/modes.py` (`ORDER`)

## Answer

**Built**: `feature_flow/plan/block_modes_v3.py` (new, `mode_flow_v3(mode)`: deep copy of `mode_flow(mode)`, version 3, new steps added); `tests/py/test_block_modes_v3.py` (new, 14 tests). Test-only commit d07f4e2 came first and failed on the missing module. `block_modes.py` untouched.

**Proof**:
- `python3 -m unittest discover -s tests/py -p "test_block_modes_v3.py"`: Ran 14 tests, OK.
- The check command printed `valid True` (all five modes pass `validate_flow`: schema, local_graph, rules).
- `python3 -m unittest discover -s tests/py -p "test_block_modes.py"`: Ran 12 tests, OK.
- Also run, OK: test_blocks_v3 (16), test_block_catalog (7), test_block_schemas_v2 (15), test_layout (7); the Smoke command exits 0.

**Decisions**:
- `feature-review` has `on_fail: "build"` in version 3, not `"tickets"` (the one input that differs from `mode_flow`). `_inspect` checks version 3 with no template ids, so a review may only fail to `build` or `stop`. Relaxing that means editing `block_catalog.py` and then `tests/py/test_block_schemas_v2.py` line 102, which pins `version: 3` as invalid by accident (it was invalid only because of this rule): two files outside Touches, so I did not. The fix tickets of a failed feature review are now the explicit `feature-review-fixes` step.
- Ids: kept the v1 id `checkpoint` for small's end checkpoint (spec lists `end-checkpoint`; the ticket says existing steps keep their ids).
- `needs` changed only to wire the new steps: `tickets` needs `tester`; `build` needs `build-scouts`; `ticket-review`/`boundary` need `review-scouts`; `feature-review` needs `acceptance-fixes`; `plan` needs `plan-scouts`. All old needs stay reachable (the test checks it).
- `explore` agent becomes `brainstorm` (type `explore`, same id, same needs); no `plan-scouts` in explore (it has no `plan` step).
- Brainstorm inputs `{type: "by-user", offer: <mode == feature>}`; `build-scouts`/`review-scouts`/`plan-scouts` are `{limit: 2, enabled: "by-mode"}` (small's "off" is in the build-scouts reason); `ticket-ask` is a `consult` with role `architect`; `acceptance-fixes` and `feature-review-fixes` use `max_rounds: 2`; `plan-repair` is `{on: "stuck"}`.
- `handoff` needs the last step (`feature-review-fixes`, or `acceptance-fixes` in fix); `acceptance-run` needs the last end checkpoint, else `tickets`. All run-level steps are in `build-approved.then`.

**Shortcuts taken**: none. Brainstorm type/role/limit values are my choice where spec only names the keys; ticket 04 or later may need other values.

**For later tickets**: 03 (floor/ratchet) sees `feature-review.on_fail` as `build` in the template. If the interpreter should keep `tickets`, `_inspect` must pass template ids for version 3 and `test_block_schemas_v2.py` line 102 must change. Tickets 04+ read the step order from `needs` (declaration order also puts the end steps after the checkpoints).
