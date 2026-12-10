# Keep the floor, sort reorders and admit version 3 flows

Type: task
Status: open
Blocked by: 02
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Reviewer: security
Acceptance: python3 -m unittest discover -s plans/flow-interpreter/acceptance -p "test_story_6_the_floor_cannot_be_skipped.py"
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


## Attempt note

Built and proved inside Touches, then stopped: the floor on a version 3 flow breaks two existing tests outside Touches, and the rules allow one extra file only.

- Built (commits `2665830`, `84aaffd` test-only; the code commit after them): `block_ratchet.py` (version 3 `classify`, new public `before`), `block_floor.py` (version 3 template, `_order_v3`), `block_catalog.py` (`"floor"` after `rules` for version 3), `block_admission.py` (`_admit_v3`), `block_runtime.py` (evidence version 2 for a version 3 flow), `block_propose.py` (`_sort` keeps the approved flow's version, 2 or 3), `lint.py` (`_class_warnings`), and the two new test files.
- Proved: `test_block_floor_v3.py` (25 tests) and `test_block_admission_v3.py` (15) print `OK`; the check block's floor line prints `floor refused True`; `test_block_admission_v2`, `test_block_ratchet`, `test_block_floor`, `test_plan_flow_lint`, `test_block_book`, `test_blocks_cli`, `test_blocks_mcp`, `test_layout`, `test_block_catalog` print `OK`; the story 6 acceptance file was not run to the end here (see below).
- Not done, needs a plan change: two existing tests pin the version 3 validator as it was before this ticket, and both fail now because the floor is the ticket's own change:
  1. `tests/py/test_block_modes_v3.py::test_every_mode_is_a_valid_version_three_flow` expects `checks == ["schema", "local_graph", "rules"]`; the ticket says `validate_flow` adds `"floor"`, so it must expect `[..., "rules", "floor"]`.
  2. `tests/py/test_blocks_v3.py`: four tests (`test_a_version_two_block_stays_valid_in_a_version_three_flow`, `test_each_new_block_scaffold_validates_in_a_minimal_flow`, `test_tester_after_ticket_is_two_digits`, `test_version_one_and_two_flows_still_validate`) build `flow3()`, a minimal careful flow (`tickets` with only `build`, no floor checks), and expect no issues. The floor refuses it (`template step tickets was changed`, no floor-guard). They need a flow that keeps the floor, for example `mode_flow_v3("careful")` plus the steps under test.
- Options: widen Touches to add both test files (a ticket 03 follow-up, or a new ticket blocked on 03 and run first), or let the conductor's `Extra file:` allowance cover one and widen for the other.
- Design notes for whoever continues: order is the `needs` graph and, for ticket steps, the `tickets.inputs.steps` list (a list-only move of `floor-guard` after `ticket-review` is refused, as the check block requires); floor steps are `smoke`, `base-gate`, `floor-guard`, `footprint`, `test-first`; the version 3 floor reports only `forbidden` changes to template steps, so a `looser` flow is valid and admitted.
