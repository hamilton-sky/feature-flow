# Serve version 3 in the CLI, the book and the MCP tools

Type: task
Status: open
Blocked by: 03
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Builder: backend
Acceptance: python3 -m unittest discover -s plans/flow-interpreter/acceptance -p "test_story_[68]_*.py"
Touches: feature_flow/plan/block_book.py, feature_flow/plan/block_data/v3/book.json (new), feature_flow/commands/block_api.py, feature_flow/commands/blocks.py, feature_flow/commands/block_mcp.py, feature_flow/commands/block_mcp_schemas.py, guides/flow-book.md, tests/py/test_block_book.py, tests/py/test_blocks_cli.py, tests/py/test_blocks_mcp.py, tests/py/test_blocks_v3_surface.py (new)

The planner and an MCP client author version 3 documents through the surfaces the catalog already has (spec.md, Story 8).

- **CLI** (`blocks.py`, `block_api.py`): `blocks list` and `blocks get TYPE` take `--version 1|2|3` (default as today); `blocks mode MODE --version 3` prints `mode_flow_v3(MODE)` (`block_api.get_mode`); `blocks validate`, `diff` and `explain` already read the flow's own `version`, so they work on version 3 after tickets 01 and 03: keep their output and exit codes and add a test.
- **Book**: `block_data/v3/book.json` (new) has one page per new block (`brainstorm`, `scout`, `tester`, `acceptance_run`, `fix_tickets`, `consult`, `plan_repair`, `handoff`) in the same shape as the version 2 pages (purpose, parameters from the schema, a valid example that is the mode's template plus the appended steps, and the ratchet class computed by the classifier), a chapter "Program steps" for them, and recipes for the three cases of the bar (tester after ticket 1, consult before review, the acceptance run as an explicit block). `block_book.py` merges it with the version 2 book; `guides/flow-book.md` is regenerated (`blocks book --markdown`) and the drift test in `tests/py/test_block_book.py` passes.
- **MCP** (`block_mcp.py`, `block_mcp_schemas.py`): `blocks_list`, `blocks_get`, `blocks_mode`, `blocks_book` and `blocks_page` accept an optional `version` argument (1, 2 or 3) and the output schemas allow the new fields; a call without it answers as before.

Tests: `tests/py/test_blocks_v3_surface.py` (new) covers the CLI flags, the pages (each of the eight pages' example validates and its ratchet class is one of the five), the MCP calls over stdio as `tests/py/test_blocks_mcp.py` makes them; the existing CLI, MCP and book tests pass unchanged (edit them only to add cases).

The only skip allowed in this ticket is the optional-extra guard, `unittest.skipUnless(find_spec("jsonschema"), ...)` or the same for `mcp`; any other skip, or a skip of another kind, is a floor failure.

## Not in this ticket

- The prose docs and the release notes: ticket 12.
- `--write` tools: unchanged.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_blocks_v3_surface.py"` prints `OK`.
- `python3 -m feature_flow blocks list --version 3` names `tester` (the check below prints it).
- The book drift test, the CLI and MCP tests pass (the checks below print `OK`).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_blocks_v3_surface.py"
prints OK
$ python3 -m feature_flow blocks list --version 3
prints tester
$ python3 -m unittest discover -s tests/py -p "test_block_book.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_blocks_cli.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_blocks_mcp.py"
prints OK
```

## Reference

- spec.md, Story 8, Interfaces (CLI and MCP)
- `feature_flow/plan/block_book.py` (`_book`, `page`, `render_markdown`), `feature_flow/plan/block_data/v2/book.json`, `feature_flow/commands/block_api.py` (`get_block`, `get_mode`, `book`), `feature_flow/commands/blocks.py`, `feature_flow/commands/block_mcp.py`

## Answer

## Attempt note

Built and committed: `--version` on `blocks list|get|mode|book`, `block_data/v3/book.json` (8 block pages, 3 recipes, chapters "Program steps" and "Recipes for a version 3 flow"), `block_book.py` merge, `blocks diff` choosing the version 3 template for a version 3 flow, MCP `version` argument and widened output schemas, `guides/flow-book.md` regenerated. Proven fresh: `test_blocks_v3_surface.py` (10 tests), `test_block_book.py`, `test_blocks_cli.py`, `test_blocks_mcp.py` all print OK; `blocks list --version 3` names `tester`; story 6 acceptance: 18 tests OK. Story 8: 3 of 4 pass; one fails (below), so the ticket is not resolved.

## Ask: po

Acceptance `test_story_8_...::Catalog::test_get_version_3_gives_a_scaffold_that_validates_once_placed_in_a_flow` fails for all eight blocks. Its `place()` helper takes the scaffold from `blocks get <name> --version 3`, and for a type the template already carries (all eight do in `careful`; for `scout` and `consult` the first step of that type) replaces the template's step in place, keeping only its id and `needs`, and expects `blocks validate` to pass. It does not: the version 3 floor (ticket 03, `block_floor.py`) refuses any change to a template step, so the validation says `floor: ... template step <id> was changed` and exits 1.

What I checked: for `tester`, `handoff` and `plan_repair` the scaffold's inputs equal the template step's, and the only difference is the scaffold's `reason` ("Describe why this step is needed."); copying the template's reason makes the same flow valid. For `brainstorm`, `scout`, `consult`, `acceptance_run` and `fix_tickets` the scaffold's example inputs also differ from the template step's (for example brainstorm `learn` against `by-user`, scout phase `build` against `plan`). The spec (Story 8) says only "a scaffold that validates once placed in a flow"; it does not say replacing a template step is allowed, and Story 3 and the floor say a template step may not change. Fixing it needs files outside this ticket's Touches (`block_floor.py`, the `block_data/v3/blocks/*.schema.json` examples).

Options: (a) the test is wrong: a scaffold is placed as a new step (appended, with a fresh id), as `blocks get` for version 2 blocks is used, so the test should append; (b) the floor ignores a template step's `reason` (prose, not behaviour), and the scaffold examples of the template-carried blocks match the careful template's inputs; (c) the spec means "validates once placed" only for blocks the template lacks (`consult`, `scout` beyond the template's own), and the test should say so. Which does the spec mean?


## Consulted (po)

**Question:**

Acceptance `test_story_8_...::Catalog::test_get_version_3_gives_a_scaffold_that_validates_once_placed_in_a_flow` fails for all eight blocks. Its `place()` helper takes the scaffold from `blocks get <name> --version 3`, and for a type the template already carries (all eight do in `careful`; for `scout` and `consult` the first step of that type) replaces the template's step in place, keeping only its id and `needs`, and expects `blocks validate` to pass. It does not: the version 3 floor (ticket 03, `block_floor.py`) refuses any change to a template step, so the validation says `floor: ... template step <id> was changed` and exits 1.

What I checked: for `tester`, `handoff` and `plan_repair` the scaffold's inputs equal the template step's, and the only difference is the scaffold's `reason` ("Describe why this step is needed."); copying the template's reason makes the same flow valid. For `brainstorm`, `scout`, `consult`, `acceptance_run` and `fix_tickets` the scaffold's example inputs also differ from the template step's (for example brainstorm `learn` against `by-user`, scout phase `build` against `plan`). The spec (Story 8) says only "a scaffold that validates once placed in a flow"; it does not say replacing a template step is allowed, and Story 3 and the floor say a template step may not change. Fixing it needs files outside this ticket's Touches (`block_floor.py`, the `block_data/v3/blocks/*.schema.json` examples).

Options: (a) the test is wrong: a scaffold is placed as a new step (appended, with a fresh id), as `blocks get` for version 2 blocks is used, so the test should append; (b) the floor ignores a template step's `reason` (prose, not behaviour), and the scaffold examples of the template-carried blocks match the careful template's inputs; (c) the spec means "validates once placed" only for blocks the template lacks (`consult`, `scout` beyond the template's own), and the test should say so. Which does the spec mean?

**Answer:**

The test is wrong, close to option (a). In Story 8, "placed in a flow" means the planner adds the scaffold to the template as a new step. It does not mean the scaffold overwrites a template step. Replacing the template step under its own id changes that step, and the spec never says such a flow is valid. `block_floor.py`, the `v3/blocks/*.schema.json` examples and the rest of this ticket's code stay as they are. I reject (b): one scaffold cannot match every mode's template step. Careful's brainstorm is `by-user, offer:false`, feature's is `offer:true` and explore's is `explore`. I reject (c): careful already has a step of all eight types, so (c) would leave nothing to test.

**Builder, now:** change no code for this. Leave `Catalog::test_get_version_3_gives_a_scaffold_that_validates_once_placed_in_a_flow` failing, finish the rest of the ticket, and record this ruling in the ticket's Answer.

**Tester, once ticket 10 is resolved:** rewrite `place()` in `/home/user/feature-flow-interp/plans/flow-interpreter/acceptance/test_story_8_the_catalog_and_the_book_list_the_new_blocks.py`. Remove the branch that replaces the template step.
- Give every scaffold a new id, `placed-<name>`. Keep its `inputs` and `reason` exactly as `blocks get` returns them. Fill in only the links a planner would fill: `needs`, and the list that owns the step.
- `consult` and `scout`: insert before `ticket-review` in `tickets.inputs.steps`, as the existing `elif` branch already does.
- `brainstorm`, `plan_repair` and `handoff`: append at run level.
- `fix_tickets`: add its id to `build-approved.inputs.then` and set `needs: ["acceptance-run"]`.
- `tester` and `acceptance_run`: a flow may have only one of each (spec line 113). Remove the template's `tester` or `acceptance-run` step, both from `steps` and from `build-approved.then`. Put the placed step in its slot in `then`, with the removed step's `needs` (`["base-gate"]` or `["tickets"]`). Then point `tickets` or `acceptance-fixes` at the placed step.

I checked this shape read-only against the current code by piping each flow into `blocks validate -`. All eight blocks gave exit 0, `valid: true` and no issues. The script is `/tmp/claude-0/s/926887201700/scratchpad/place_try2.py`.

The product owner ruled the test wrong: leave it failing and finish the rest. The tester changes it once this ticket is resolved.
