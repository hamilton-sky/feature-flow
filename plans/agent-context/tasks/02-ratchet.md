# Class every change of a context as looser in the ratchet

Type: task
Status: resolved
Blocked by: 01
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Builder: backend
Touches: feature_flow/plan/block_ratchet.py, tests/py/test_step_context_ratchet.py (new), tests/py/test_block_ratchet.py

A context is free text, so adding, changing or removing one can loosen a run as easily as tighten it (spec.md, Story 4). Today a changed template step is `forbidden` (`_core_v3` compares the whole step) and an appended step added as a scout, a read-only consult or a ticket review is `stricter`.

- In `block_ratchet._core_v3` drop `context` from a template step's `inputs` before comparing, as it already drops `needs` and the tester's `after_ticket`, so a context alone never makes a template step `forbidden`.
- In `classify`, for a version 3 `old`, compare `context_of` (from `block_context`) of every step id in `old` or `new`: where they differ add one change `{"step": id, "change": "context", "class": "looser", "why": "the context of step <id> was added|changed|removed"}`. An appended step that is new and carries a context is therefore `looser` whatever `_added_v3` said (the worst class wins already in `classify`'s last line). A context change next to a `forbidden` change stays `forbidden`. Version 1 and 2 classification is unchanged.
- `blocks diff`, `blocks propose` and `block_floor._looser` need no change: the floor only refuses `forbidden` template changes for version 3, so a template step with a context is valid but looser; check that by test and say in the Answer if it is not so.
- Tests (new file): a context added, changed and removed on `build`, `ticket-review`, `feature-review`, `ticket-ask`, `build-scouts` and `tester` is `looser` against `mode_flow_v3` of each of `small`, `feature` and `careful`; an appended scout with a context is `looser`, without it `stricter`; an appended read-only consult with a context is `looser`; the same context on old and new is `none`; a context change plus a removed floor step is `forbidden`; and through the propose path of `tests/py/test_block_propose.py` (reuse its fixtures) a proposal that adds a context to `build` is classed looser, is not adopted under `adopt: stricter` and waits for the user. Existing ratchet tests pass unchanged.

The only skip allowed in this ticket is the optional-extra guard, `@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")` (or the same for `mcp`); any other skip is a finding.

## Not in this ticket

- Validation of the text: ticket 01.
- The warning the user sees at plan approval, which prints the class of a version 3 flow against its template: it already exists (`lint._class_warnings`); the per-step context warning is ticket 06.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_step_context_ratchet.py"` prints `OK`.
- A context added to the `build` step of `mode_flow_v3("feature")` classifies as `looser` (the first check below prints `looser`).
- The existing ratchet, floor and propose tests pass unchanged (the other checks print `OK`).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_step_context_ratchet.py"
prints OK
$ python3 -c "import copy; from feature_flow.plan.block_modes_v3 import mode_flow_v3; from feature_flow.plan.block_ratchet import classify; o = mode_flow_v3('feature'); n = copy.deepcopy(o); [s['inputs'].update(context='Use the retry helper.') for s in n['steps'] if s['id'] == 'build']; print(classify(o, n)['class'])"
prints looser
$ python3 -m unittest discover -s tests/py -p "test_block_ratchet.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_block_propose.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_block_floor_v3.py"
prints OK
```

## Reference

- spec.md § Story 4
- `feature_flow/plan/block_ratchet.py` (`classify`, `_core_v3`, `_added_v3`), `feature_flow/conductor/block_propose.py` (read-only here)
- `plans/flow-interpreter/tasks/03-floor-ratchet-admission-v3.md` (the class table)

## Answer

**Built**: `feature_flow/plan/block_ratchet.py` (`_core_v3` drops `context` from every template step's inputs; new `_context_changes`, called from `classify` for version 3 only; imports `context_of`), `tests/py/test_step_context_ratchet.py` (new, 8 tests, the only skip is the `jsonschema` guard). `tests/py/test_block_ratchet.py` is unchanged (no change was needed).

**Proof**:
- `python3 -m unittest discover -s tests/py -p "test_step_context_ratchet.py"`: `Ran 8 tests ... OK`.
- The `classify` one-liner for `build` of `mode_flow_v3('feature')` printed `looser`.
- `test_block_ratchet.py` OK (20), `test_block_propose.py` OK (20, 88 s), `test_block_floor_v3.py` OK (25). Also run: `test_block_floor.py`, `test_block_admission_v3.py`, `test_block_book.py`, `test_blocks_v3_surface.py`, `test_lint.py`, `test_step_context_schema.py`, all OK.
- `block_floor.check` of a `feature` flow with a context on `build` returns `[]`: the floor accepts it, so `block_floor` needed no change.

**Decisions**: the context check runs on every step id of old or new that has an `inputs` dict, so a new appended step with a context adds a `looser` change next to its `_added_v3` class (the worst wins). Propose test uses `mode_flow_v3("fix")` because the harness's `commands.md` says `Mode: fix`; the harness `BlockPropose` is reused by composition (its `setUp`), not subclassed, so its tests do not run twice. The propose path accepts a v3 flow because the run state stores version 2 for it.

**Shortcuts taken**: none.

**For later tickets**: a context on a template step is now admitted (only `forbidden` stops admission) and gives the `looser` warning in `lint._class_warnings`; ticket 06 adds the per-step wording. The floor-removal test uses `floor-guard`: removing a `feature-review` is only `looser`, not forbidden. I did not wait for the acceptance suite (long); the conductor runs it.
