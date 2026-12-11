# Show each step's context to the plan reviewer and at approval 2

Type: task
Status: open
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

