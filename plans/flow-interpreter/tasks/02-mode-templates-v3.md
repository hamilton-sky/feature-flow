# Write the five modes out fully as version 3 documents

Type: task
Status: open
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

