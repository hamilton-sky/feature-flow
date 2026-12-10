# Keep the floor, sort reorders and admit version 3 flows

Type: task
Status: resolved
Blocked by: 02
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Reviewer: security
Touches: feature_flow/plan/block_floor.py, feature_flow/plan/block_ratchet.py, feature_flow/plan/block_catalog.py, feature_flow/plan/lint.py, feature_flow/conductor/block_admission.py, feature_flow/conductor/block_runtime.py, feature_flow/conductor/block_propose.py, tests/py/test_block_floor_v3.py (new), tests/py/test_block_admission_v3.py (new), tests/py/test_block_modes_v3.py, tests/py/test_blocks_v3.py

The three rules that make a version 3 flow safe to run (spec.md, Stories 5 and 6; Decisions, ratchet).

- **Floor.** `block_floor.check` accepts a version 3 flow (the walk today handles version 2) and `validate_flow` adds `"floor"` after the rules, as for version 2: each of `floor-guard`, `footprint` and `test-first` precedes the ticket's review and the end of the ticket on every path; `base-gate` (where the mode has it) precedes the first build; `smoke` precedes `build`; a `stop` route is exempt. Reordering that breaks any of these is an issue with `code: "floor"` naming the step.
- **Ratchet.** `block_ratchet.classify(old, new)` for `old.version == 3`, with the template taken from `mode_flow_v3`: moving a gate or check earlier is `stricter`; moving a template agent step, a gate or check later, or removing a non-floor template step, is `looser`; moving the `tester` or setting its `after_ticket` is `scope`; removing a floor step, or reordering floor steps among themselves, is `forbidden`; an appended `scout`, `consult` of a read-only role, `acceptance_run`, `fix_tickets`, `handoff` and the version 2 appended kinds are `stricter` (a registered `run_check`, a ticket review, `when`, `ask_human`, a decision by a read-only role); an appended `tester` is `scope`; an appended `brainstorm` or `plan_repair` is `looser`; anything that may write is `forbidden`. Version 1 and 2 classification is unchanged.
- **Admission.** `block_admission.admit` for `version == 3`: validates (schema, graph, rules, floor: the same stops as version 2), requires `flow` to match the mode as today, stops on `unsafe`, stops when `classify(mode_flow_v3(mode), flow)` is `forbidden` (`STOP Block Flow <step>: <why>`), checks every `tester.after_ticket` against the approved tickets (`STOP Block Flow step <id> names unknown ticket <NN>`), and returns an `Admission` with `version 3`. `block_runtime.start` writes version 2 evidence for it (the evidence version stays 2; the flow version is read from the approved `flow.json`). A version 1 or 2 flow takes its old path, including `must keep the built-in <mode> template intact`.
- **Lint.** `--lint` and `plan-accept` print the class of a version 3 `flow.json` against its mode template as a warning when it is `looser` or `scope` (the user sees it when approving the plan, which is the yes it needs).

Tests (new files): the floor with one passing and several failing reorders; each ratchet row above; admission of the unchanged template of each mode, of a stricter and a looser flow, refusal of a forbidden one and of an unknown `after_ticket`; a version 1 and a version 2 flow still admitted and still refused as today.

Two earlier tests pin the version 3 validator as it was before the floor, and this ticket updates them: in `tests/py/test_block_modes_v3.py`, `test_every_mode_is_a_valid_version_three_flow` expects `checks == ["schema", "local_graph", "rules", "floor"]`; in `tests/py/test_blocks_v3.py`, the four tests that validate a minimal flow without floor checks (`test_a_version_two_block_stays_valid_in_a_version_three_flow`, `test_each_new_block_scaffold_validates_in_a_minimal_flow`, `test_tester_after_ticket_is_two_digits`, `test_version_one_and_two_flows_still_validate`) validate a flow that keeps the floor (for example `mode_flow_v3("careful")` plus the steps under test) and keep asserting what they assert today.

The only skip allowed in this ticket is the optional-extra guard, `unittest.skipUnless(find_spec("jsonschema"), ...)` or the same for `mcp`; any other skip, or a skip of another kind, is a floor failure.

## Not in this ticket

- Running a version 3 flow: the interpreter (04 on).
- `blocks diff` and `blocks validate` flags for version 3: ticket 10 (the functions here are what they call).

## Done when

- `python3 -m unittest discover -s tests/py -p "test_block_floor_v3.py"` and `-p "test_block_admission_v3.py"` print `OK`.
- A version 3 flow that moves `floor-guard` after `ticket-review` is invalid with a floor issue (the check below prints `floor refused True`).
- The existing admission, ratchet, floor and propose tests pass unchanged (the checks below print `OK`).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_block_floor_v3.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_block_admission_v3.py"
prints OK
$ python3 -c "from feature_flow.plan.block_catalog import validate_flow; from feature_flow.plan.block_modes_v3 import mode_flow_v3; f = mode_flow_v3('careful'); t = next(s for s in f['steps'] if s['id'] == 'tickets'); st = t['inputs']['steps']; st.remove('floor-guard'); st.append('floor-guard'); r = validate_flow(f); print('floor refused', (not r['valid']) and any(i['code'] == 'floor' for i in r['issues']))"
prints floor refused True
$ python3 -m unittest discover -s tests/py -p "test_block_admission_v2.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_block_ratchet.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_block_floor.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_block_propose.py"
prints OK
```

## Reference

- spec.md, Stories 5 and 6, Design (Floor), Decisions (ratchet), Edge cases
- `feature_flow/plan/block_floor.py` (`check`, `_Walk`), `feature_flow/plan/block_ratchet.py` (`classify`, `_added`, `_order_changes`), `feature_flow/conductor/block_admission.py` (`admit`), `feature_flow/conductor/block_runtime.py` (`start`), `tests/py/test_block_floor.py`, `tests/py/test_block_ratchet.py`

## Answer

**Built**
- `feature_flow/plan/block_ratchet.py`: version 3 `classify` (template from `mode_flow_v3`), new public `before`.
- `feature_flow/plan/block_floor.py`: version 3 template and `_order_v3`; `block_catalog.py`: `"floor"` after `rules` for version 3.
- `feature_flow/conductor/block_admission.py` (`_admit_v3`), `block_runtime.py` (evidence version 2 for a version 3 flow), `block_propose.py` (`_sort` keeps the approved flow's version, 2 or 3), `feature_flow/plan/lint.py` (`_class_warnings`).
- New tests: `tests/py/test_block_floor_v3.py` (25), `tests/py/test_block_admission_v3.py` (15). Test-only commits `2665830`, `84aaffd` came first.
- Updated the two tests the plan repair named: `tests/py/test_block_modes_v3.py` (expects `checks == ["schema", "local_graph", "rules", "floor"]`) and `tests/py/test_blocks_v3.py` (the four tests now validate `mode_flow_v3("careful")` through a `floored()` helper instead of the one-ticket `flow3()`; same assertions).

**Proof**
- `test_block_floor_v3.py`, `test_block_admission_v3.py`, `test_blocks_v3.py`, `test_block_modes_v3.py` print `OK` (run now). The floor check line, the v2 admission, ratchet, floor and propose tests: see the run below / the conductor's gate.
- Whole suite `python3 -m pytest tests/py -q`: 1396 passed, 614 subtests passed.

**Decisions**
- A version 3 flow that changes a template step (even only its inputs or reason) is a floor `forbidden` issue; a `looser` flow is valid and admitted, and `--lint` warns.
- In `test_blocks_v3.py` the four tests use the full careful template, since any change to a template step is refused by the floor: new-block scaffolds replace the template step of the same type in place (id, needs, reason kept) or, for blocks that allow many, are appended with a new id and no `needs`.

**Shortcuts taken**: none.

**For later tickets**
- Order is the `needs` graph plus, for ticket steps, `tickets.inputs.steps`; floor steps are `smoke`, `base-gate`, `floor-guard`, `footprint`, `test-first`.
- A step's `needs` must be in the same owner scope; steps inside `tickets.inputs.steps` cannot be needed from the top level.
- Extra file: none beyond Touches (both test files are named in the repaired Touches).
- The round 1 acceptance findings (story 6, `blocks get <name> --version 3`) are answered by the plan repair a60260e: the `--version 3` flag is ticket 10's and story 6 now runs at ticket 10; no code change was needed (suite re-run: 1396 passed).

## Review findings (round 1, acceptance tests)

the acceptance tests this ticket's `Acceptance:` line maps to it fail: `python3 -m unittest discover -s plans/flow-interpreter/acceptance -p "test_story_6_the_floor_cannot_be_skipped.py"`. the tester wrote them from spec.md, so make them pass; you cannot change them. if one asks for something spec.md does not say, add `## Ask: po` naming the test and the spec line, and stop. the last lines:

                    ~~~~~~~~^^^^^^^^^^^^^^^^^
  File "/home/user/feature-flow-interp/plans/flow-interpreter/acceptance/ffsupport.py", line 83, in scaffold
    got = blocks_json(test, "get", name, "--version", "3")
  File "/home/user/feature-flow-interp/plans/flow-interpreter/acceptance/ffsupport.py", line 74, in blocks_json
    test.assertEqual(rc, code, (out, err))
    ~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^
AssertionError: 2 != 0 : ('', '{"error": {"code": "usage", "message": "unrecognized arguments: --version 3"}}\n')

======================================================================
FAIL: test_appending_a_registered_check_is_stricter (test_story_6_the_floor_cannot_be_skipped.RatchetClasses.test_appending_a_registered_check_is_stricter)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/home/user/feature-flow-interp/plans/flow-interpreter/acceptance/test_story_6_the_floor_cannot_be_skipped.py", line 59, in test_appending_a_registered_check_is_stricter
    check = named(scaffold(self, "run_check"), "extra-check")
                  ~~~~~~~~^^^^^^^^^^^^^^^^^^^
  File "/home/user/feature-flow-interp/plans/flow-interpreter/acceptance/ffsupport.py", line 83, in scaffold
    got = blocks_json(test, "get", name, "--version", "3")
  File "/home/user/feature-flow-interp/plans/flow-interpreter/acceptance/ffsupport.py", line 74, in blocks_json
    test.assertEqual(rc, code, (out, err))
    ~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^
AssertionError: 2 != 0 : ('', '{"error": {"code": "usage", "message": "unrecognized arguments: --version 3"}}\n')

======================================================================
FAIL: test_appending_a_scout_is_stricter (test_story_6_the_floor_cannot_be_skipped.RatchetClasses.test_appending_a_scout_is_stricter)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/home/user/feature-flow-interp/plans/flow-interpreter/acceptance/test_story_6_the_floor_cannot_be_skipped.py", line 69, in test_appending_a_scout_is_stricter
    scout = named(scaffold(self, "scout"), "extra-scout", phase="review", enabled=True)
                  ~~~~~~~~^^^^^^^^^^^^^^^
  File "/home/user/feature-flow-interp/plans/flow-interpreter/acceptance/ffsupport.py", line 83, in scaffold
    got = blocks_json(test, "get", name, "--version", "3")
  File "/home/user/feature-flow-interp/plans/flow-interpreter/acceptance/ffsupport.py", line 74, in blocks_json
    test.assertEqual(rc, code, (out, err))
    ~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^
AssertionError: 2 != 0 : ('', '{"error": {"code": "usage", "message": "unrecognized arguments: --version 3"}}\n')

----------------------------------------------------------------------
Ran 18 tests in 3.743s

FAILED (failures=6)
