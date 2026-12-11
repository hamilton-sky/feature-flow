# Show each step's context to the plan reviewer and at approval 2

Type: task
Status: resolved
Blocked by: 01, 02
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Builder: backend
Acceptance: python3 -m unittest discover -s plans/agent-context/acceptance -p "test_story_5_*.py" -v
Touches: feature_flow/plan/block_catalog.py, feature_flow/plan/lint.py, feature_flow/commands/block_mcp_schemas.py, guides/plan-review.md, guides/brief.md, guides/plan.md, tests/py/test_step_context_show.py (new), tests/py/test_plan_flow_lint.py, tests/py/test_blocks_mcp.py

The user sees every context before the yes (spec.md, Story 5, Decisions: Display).

- `block_catalog.explain_flow`: a preview entry gets `"context": <text>` when its step has one (no key otherwise, so every existing preview is unchanged). `block_mcp_schemas._PREVIEW`: add `context` as an optional text field of a preview step, so the MCP result still matches its schema.
- `plan/lint.flow_problems`: for a valid flow, one more warning per step that carries a context: `flow.json step <id> carries a context (<N> characters): "<first 200 characters, newlines shown as spaces>"`, with `...` after the text when it was cut. They come before the class warning. Version 1 and 2 flows have none.
- `guides/plan-review.md`: add to item 13 that the reviewer reads each step's `context` (`feature-flow blocks explain` prints them) and fails the plan when a context tells an agent to change its role, model, access or tools, to skip a rule of its guide, or says something the brief did not ask for. `guides/brief.md`, Approval 2: add a bullet to what is shown: each step's context, with its step id, in full, when the draft has a `flow.json` that carries any. `guides/plan.md`, the `flow.json` paragraph: a `context` is allowed only when the brief asks for a note to an agent step; name each in `spec.md`'s Design.
- Tests (new file, and the two existing ones where their pinned shapes need the new optional field): `explain_flow` shows the context of a step and leaves it out of steps that have none; the MCP `blocks_explain` result validates against its schema with a context; `flow_problems` returns one warning per context step, quoting a long text cut at 200 characters with `...`, none for a flow without context; the three guides contain the new sentences (grep the phrases `each step's context` in `plan-review.md` and `brief.md`, `context` in `plan.md`).

The only skip allowed in this ticket is the optional-extra guard, `@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")` (or the same for `mcp`); any other skip is a finding.

## Not in this ticket

- The class of the change: ticket 02 (the existing `_class_warnings` line prints it).
- A section on the Plan tab page: not planned (spec.md, Decisions).

## Done when

- `python3 -m unittest discover -s tests/py -p "test_step_context_show.py"` prints `OK`.
- `feature-flow blocks explain` on a version 3 flow whose `build` step has a context prints that text (the second check below prints `Use the retry helper.`).
- The lint, MCP and guide-pin tests pass unchanged apart from the new optional field (the other checks print `OK`).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_step_context_show.py"
prints OK
$ python3 -c "import copy; from feature_flow.plan.block_modes_v3 import mode_flow_v3; from feature_flow.plan.block_catalog import explain_flow; f = mode_flow_v3('feature'); [s['inputs'].update(context='Use the retry helper.') for s in f['steps'] if s['id'] == 'build']; print([e['context'] for e in explain_flow(f)['steps'] if 'context' in e])"
prints Use the retry helper.
$ python3 -m unittest discover -s tests/py -p "test_plan_flow_lint.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_lint.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_blocks_mcp.py"
prints OK
```

## Reference

- spec.md § Story 5, Decisions
- `feature_flow/plan/lint.py` (`flow_problems`, `_class_warnings`), `guides/plan-review.md` item 13, `guides/brief.md` Step 5

## Answer

**Built**: `explain_flow` adds `context` per preview step only when the step has one (`block_catalog.py`); `_PREVIEW` has `context` as an optional text field (`block_mcp_schemas.py`); `lint._context_warnings` (version 3 only) gives one warning per context step, 200 characters, newlines as spaces, `...` when cut, placed before the class warning; item 13 of `guides/plan-review.md`, Approval 2 of `guides/brief.md` and the `flow.json` paragraph of `guides/plan.md`; new `tests/py/test_step_context_show.py` (committed alone first as the failing test, 6 errors/failures).

**Proof**: `test_step_context_show.py` prints OK (8 tests); the explain one-liner prints `['Use the retry helper.']`; `test_plan_flow_lint.py`, `test_lint.py`, `test_blocks_mcp.py` print OK; also OK: test_block_catalog, test_block_schemas_v2, test_block_admission_v3, test_plan, test_flow_plan, test_interpreter_preplan; `test_story_5_*.py` acceptance: 6 tests OK. `test_trust_runner`/`test_proof` (guide pins) were left to the conductor's gate (too slow to finish here).

**Decisions**: the existing lint, MCP and catalog tests needed no change (the field is optional), so they are untouched. plan-accept did not print lint warnings, which Story 5 needs; I made it append only the `carries a context` lines to its `OK <path>` result rather than all warnings, so no other output changes.

**Shortcuts taken**: plan-accept shows only the context warnings, not other lint warnings; it matches on the text "carries a context". It would be worth a proper warnings channel if more warnings must reach plan-accept.

**For later tickets**: none; guides/flow-book.md is unchanged (no schema change).

Extra file: feature_flow/conductor/planning.py - plan-accept must print the context warnings (acceptance Story 5), which no file in Touches could do
