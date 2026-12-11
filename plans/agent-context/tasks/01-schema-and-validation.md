# Add the context input to the version 3 schemas and validator

Type: task
Status: resolved
Blocked by: —
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Builder: backend
Touches: feature_flow/plan/block_context.py (new), feature_flow/plan/block_catalog.py, feature_flow/plan/block_rules_v3.py, tests/py/test_step_context_schema.py (new), tests/py/test_blocks_v3.py

The document side of the feature (spec.md, Story 3 and Interfaces). Nothing reads the field yet.

- New `feature_flow/plan/block_context.py`: `LIMIT = 2000`; `BLOCKS = ("agent", "review", "scout", "tester", "consult")`; the property schema (`type: string`, `minLength 1`, `maxLength LIMIT`, a `pattern` that needs one non-whitespace character and allows no control character except newline and tab, and a `description` saying what it is, the limit and that the guide wins); `with_context(schema)` returns a deep copy of a block schema with that property added under `properties` (the original is never changed); `context_of(step)` returns the step's context string or `None`.
- `feature_flow/plan/block_catalog.py`: in `_validator(3)`, replace the schemas of the five blocks (the v1 `agent`, the v1 and v2 `review`, the v3 `scout`, `tester`, `consult`) by their `with_context` copies before building the registry (same `$id`, so the document schema's `$ref`s find them); in `_versioned_blocks(3)` return the overlaid schema for those five so `blocks get TYPE --version 3` shows the property. The scaffold (`examples[0]`) stays as it is. Versions 1 and 2 are not touched.
- the `check` function of `feature_flow/plan/block_rules_v3.py`: a context on an `agent` step is an issue unless its role is `ticket-builder`; a context on a `scout` step of phase `plan` is an issue (code `graph`, the step's path, a message that names the step and why).
- Tests (new file `tests/py/test_step_context_schema.py`; start from `mode_flow_v3("careful")`, change an input in place or append a step, as flow-interpreter's learnings 03 and 10 describe): a context is valid on `build`, on `ticket-review`, on `feature-review`, on `ticket-ask`, on `build-scouts`, `review-scouts` and `tester`; refused at 2001 characters, accepted at 2000; refused as a number, `null`, a list, an empty string, a string of spaces and a string with a NUL; refused on `smoke` (command), `floor-guard` (run_check), `ticket-gate`, `acceptance-run`, `plan` (agent of another role) and `plan-scouts` (phase plan); refused in a version 2 flow and in a version 1 flow; `catalog_get(name, 3)["input_schema"]["properties"]["context"]` exists for the five blocks and not for `gate`; `catalog_get("agent", 3)["scaffold"]["version"]` is still 1; the v1 and v2 schema objects (`catalog_get(name, 1)` and `2`) have no `context`. In `tests/py/test_blocks_v3.py` update whatever pins a v3 schema's exact properties, if a test fails for that reason, and nothing else.

The only skip allowed in this ticket is the optional-extra guard, `@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")` (or the same for `mcp`); any other skip is a finding.

## Not in this ticket

- The ratchet class of a context change: ticket 02.
- Adding the text to any prompt: tickets 03 to 05.
- `blocks explain` and the lint warning: ticket 06. The book page: ticket 07.

## Done when

- A version 3 flow with a 2000 character context on `build` validates, and one with 2001 characters is refused with an issue naming `$.steps[...]`.
- A context on `floor-guard`, on the `plan` agent, and in a version 2 flow is refused.
- `python3 -m unittest discover -s tests/py -p "test_step_context_schema.py"` prints `OK`.
- The existing catalog and schema tests pass unchanged except for what the last Tests bullet allows (the checks below print `OK`).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_step_context_schema.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_blocks_v3.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_block_catalog.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_block_schemas_v2.py"
prints OK
```

## Reference

- spec.md § Story 3, Decisions, Interfaces
- `feature_flow/plan/block_catalog.py` (`_validator`, `_versioned_blocks`), `feature_flow/plan/block_rules_v3.py`
- `plans/flow-interpreter/learnings.md` (read-only)

## Answer

**Built**: `feature_flow/plan/block_context.py` (new: `LIMIT`, `BLOCKS`, `PROPERTY`, `with_context`, `context_of`); `block_catalog.py` (`_validator(3)` swaps the five blocks' schemas for `with_context` copies; `_versioned_blocks(3)` returns overlaid schemas via `_overlaid`); `block_rules_v3.py` (context on an `agent` not `ticket-builder`, or on a `plan` phase `scout`, is a `graph` issue at the step's path); `tests/py/test_step_context_schema.py` (new, committed alone first as ea87cce, failing).

**Proof**:
- `python3 -m unittest discover -s tests/py -p "test_step_context_schema.py"`: 14 tests, OK. It covers 2000 accepted and 2001 refused with a `$.steps[` path, floor-guard/smoke/ticket-gate/acceptance-run/plan/plan-scouts refused, v1 and v2 flows refused, catalog properties, scaffold version 1, no `context` in v1/v2 schemas.
- `test_blocks_v3.py` 16 OK, `test_block_catalog.py` 7 OK, `test_block_schemas_v2.py` 15 OK (all unchanged).
- Also run: `test_block_book.py` 12 OK, `test_layout.py` 7 OK, `test_blocks_mcp.py` 5 OK, `test_block_propose.py` 20 OK, the Smoke command exit 0.
- Whole Test command: left to the conductor's gate.

**Decisions**: The pattern is `^(?=[\s\S]*\S)[^\u0000-\u0008\u000b-\u001f\u007f]*$` (one non-whitespace char; no control char but tab and newline). The overlay matches on the schema `title`. `block_context` is imported lazily inside the two catalog functions. `tests/py/test_blocks_v3.py` needed no change (nothing pinned the properties).

**Shortcuts taken**: none.

**Review fixes**: round 1 floor guard (skip form): removed the `needs_jsonschema` variable in `tests/py/test_step_context_schema.py`; both classes now carry `@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")` directly, as in test_block_catalog.py. `python3 -m unittest discover -s tests/py -p test_step_context_schema.py`: 14 tests, OK.

**For later tickets**:
Extra file: guides/flow-book.md - generated by `block_book.render_markdown()`; `test_the_guide_is_the_render` fails once `context` shows on five v3 pages, so I regenerated it (3 added lines). Ticket 07 should regenerate again if it changes the descriptions.
- Ticket 02: a context on a template step (e.g. `build`) validates under schema and graph but still gets the floor issue "template step build was changed" until the ratchet class exists. My tests drop floor issues for template-step cases and prove the whole validation on an appended step.


## Review findings (round 1, floor guard)

floor guard: the diff weakens the bar instead of meeting it
skip: tests/py/test_step_context_schema.py: needs_jsonschema = unittest.skipUnless(find_spec("jsonschema"), "jsonschema is not installed")
if a finding is intended, the ticket needs a line like: Floor: allow <category>

## Review findings (round 2, floor guard)

floor guard: the diff weakens the bar instead of meeting it
skip: tests/py/test_step_context_schema.py: @unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")
skip: tests/py/test_step_context_schema.py: @unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")
if a finding is intended, the ticket needs a line like: Floor: allow <category>

**Review fixes (round 2)**: the plan repair added `Floor: allow flow-edit, skip` to the ticket. The test file already uses only the allowed form, `@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")`, so there was no code change. I ran the four check commands again: `test_step_context_schema.py`, `test_blocks_v3.py`, `test_block_catalog.py` and `test_block_schemas_v2.py` all print OK.

## Review findings (round 1, footprint check)

the build changed paths outside the ticket's `Touches:` line (feature_flow/plan/block_context.py (new) feature_flow/plan/block_catalog.py feature_flow/plan/block_rules_v3.py tests/py/test_step_context_schema.py (new) tests/py/test_blocks_v3.py): guides/flow-book.md. tickets run side by side because their Touches do not overlap, so change only what Touches names. if the ticket cannot be done inside it, say so in the Answer and stop: the plan has to change, not the footprint. one file the ticket truly needs (a test that pins the old behaviour, a generator) may be named in the Answer as `Extra file: <path> - <why>`, when it is the only one
