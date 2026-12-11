# Add the version 3 flow schema and the eight new blocks to the catalog

Type: task
Status: resolved
Blocked by: —
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Builder: backend
Touches: feature_flow/plan/block_catalog.py, feature_flow/plan/block_data/v3/ (new), feature_flow/plan/block_rules_v3.py (new), tests/py/test_blocks_v3.py (new), pyproject.toml, tests/package_smoke.py

The catalog learns a version 3 (spec.md, Interfaces: The version 3 flow document). Nothing runs it yet.

- `feature_flow/plan/block_data/v3/flow.schema.json` (new) and `blocks/<type>.schema.json` for `brainstorm`, `scout`, `tester`, `acceptance_run`, `fix_tickets`, `consult`, `plan_repair` and `handoff`, with the inputs the spec table names, each with an `examples` list and an `x-resultSchema` like the version 2 schemas (copy their shape from `block_data/v2/`). Version 3 includes every version 2 block.
- `block_catalog.py`: `_data(3)`, `_versioned_blocks(3)`, `catalog_list(3)`, `catalog_get(name, 3)` (scaffold with `"version": 3` for the new blocks), `_validator(3)`, and `_inspect` for `flow.version == 3`: schema, then `_graph` with the version 2 rules and no template ids, then the rules of `block_rules_v3.py`. Versions 1 and 2 behave exactly as now. The floor layer for version 3 is the settle of ticket 03; do not add it here.
- `block_rules_v3.py` (new, pure): a `tickets` (`for_each_ticket`) step exists in a build mode (not `explore`); at most one `tester`, `tickets`, `acceptance_run`; `tester.after_ticket` matches `^[0-9]{2}$`; `acceptance_run` needs `tickets` and its `on_fail` names a `fix_tickets` step; a `fix_tickets` step needs its source step (`acceptance_run` or the feature review). A violation is an issue with `code: "graph"` and the step's path.

- `pyproject.toml`: `[tool.setuptools.package-data]` for `feature_flow.plan` gains `block_data/v3/*.json` and `block_data/v3/blocks/*.json` (this also ships ticket 10's `v3/book.json`). `tests/package_smoke.py`: a `BLOCK_DATA_V3` / `BLOCK_RESOURCES_V3` set (flow schema, the eight new block schemas) checked like `BLOCK_RESOURCES_V2`. The trust digest (`scripts/flow-trust.py`, `tree(parent / "feature_flow")`) walks the whole `feature_flow` folder, so a new `v3/` folder is covered with no edit; the test below proves it.

Add `tests/py/test_blocks_v3.py` (new): each new block's scaffold from `catalog_get(name, 3)` validates placed in a minimal version 3 flow; each rule above has one passing and one failing flow; `catalog_list(1)` and `catalog_list(2)` are unchanged (same names as before); a version 1 and a version 2 sample flow still validate; every `block_data/v3/**/*.json` file appears in the `pyproject.toml` package-data globs; and the trust digest changes when a file is added under `block_data/v3/` (use the digest helper `tests/py/test_trust_runner.py` uses, in a temp copy).

The only skip allowed in this ticket is the optional-extra guard, `unittest.skipUnless(find_spec("jsonschema"), ...)` or the same for `mcp`; any other skip, or a skip of another kind, is a floor failure.

## Not in this ticket

- The five modes written as version 3 documents: ticket 02.
- The floor rule, the ratchet and admission for version 3: ticket 03.
- The `--version 3` flag of the CLI, the book pages and the MCP: ticket 10.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_blocks_v3.py"` prints `OK`.
- The version 3 catalog lists all eight new blocks (the check below prints `v3 True`).
- The built package data names the v3 files (`pyproject.toml` globs, `tests/package_smoke.py` set; the first check below covers the globs).
- All existing tests still pass, in particular the catalog and schema tests (the checks below print `OK`).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_blocks_v3.py"
prints OK
$ python3 -c "from feature_flow.plan.block_catalog import catalog_list; names = {b['type'] for b in catalog_list(3)['blocks']}; print('v3', {'brainstorm', 'scout', 'tester', 'acceptance_run', 'fix_tickets', 'consult', 'plan_repair', 'handoff', 'decide'} <= names)"
prints v3 True
$ python3 -m unittest discover -s tests/py -p "test_block_catalog.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_block_schemas_v2.py"
prints OK
```

## Reference

- spec.md, Interfaces (the version 3 flow document), Edge cases
- `feature_flow/plan/block_catalog.py` (`_versioned_blocks`, `_validator`, `_graph`, `_inspect`), `feature_flow/plan/block_data/v2/` (the shape to copy), `tests/py/test_block_schemas_v2.py`

## Answer

**Built**: `feature_flow/plan/block_data/v3/flow.schema.json` and `blocks/{brainstorm,scout,tester,acceptance_run,fix_tickets,consult,plan_repair,handoff}.schema.json` (new); `feature_flow/plan/block_rules_v3.py` (new, pure `check(flow)`); `feature_flow/plan/block_catalog.py` (`_data(3)`, `_block_schemas_v3`, `_versioned_blocks(3)`, error text, `_validator(3)` with maxsize 3, `_inspect` v3 branch, `explain_flow` adds `version` for v3); `pyproject.toml` (v3 globs); `tests/package_smoke.py` (`BLOCK_RESOURCES_V3`, wheel check); `tests/py/test_blocks_v3.py` (new, 16 tests). Test-only commit f39e936 came first and failed on the missing `block_rules_v3` import.

**Proof**:
- `python3 -m unittest discover -s tests/py -p "test_blocks_v3.py"`: Ran 16 tests, OK.
- The v3 catalog check printed `v3 True`.
- Package data: `test_package_data_globs_cover_every_v3_file` passes (every `block_data/v3/**/*.json` matches a glob); `tests/package_smoke.py` has `BLOCK_RESOURCES_V3` checked on the wheel (the script builds a wheel and a venv, so I did not run it; I only parsed it).
- `test_block_catalog.py` OK (7), `test_block_schemas_v2.py` OK (15). Also run and OK: test_block_book, test_block_modes, test_block_floor, test_blocks_cli, test_blocks_mcp, test_plan_flow_lint, test_layout. Smoke command exits 0.

**Decisions**:
- v3 flow schema is the v2 one with `$id` v3, `version` const 3, step `version` enum 1-3, and eight more types. Step version 3 allows only the eight new types; a new type allows only step version 3. v2 block schemas are referenced by absolute v2 `$id`; v1/v2 blocks keep their step versions (1 or 2) inside a v3 flow, and `catalog_get("decide", 3)` scaffolds version 2.
- `_graph(steps, True)` is called with no template ids, as the ticket says: so every review in a v3 flow is checked as "appended" (`on_fail` must be `build` or `stop`). Ticket 02 or 03 must relax this when `mode_flow_v3` templates use `on_fail` naming an earlier step.
- Input shapes chosen where the spec names only the keys: scout `limit` 1-8, handoff `after_tickets` int 1-64 or "by-mode", fix_tickets `source` in `acceptance|feature-review`, `max_rounds` 1-5, brainstorm requires only `type`, tester requires nothing, `consult.from` is a step id (so "agent" fits).
- v3 `_inspect` appends check name `rules` after `local_graph`. No floor layer, as the ticket says.
- "Source step" of fix_tickets means it appears in the step's transitive `needs` (an `acceptance_run`, or a `review` with `scope: feature`). `acceptance_run` needs `tickets` through its transitive `needs` too.

**Shortcuts taken**: none. The v3 schema loader copies the v2 one (`_block_schemas_v3`) rather than refactoring the existing two.

**For later tickets**: ticket 02's `mode_flow_v3` must produce flows that pass `validate_flow` (rules above, reviews with route-word `on_fail`, tester/acceptance_run/fix_tickets wired with `needs`); explore-mode documents have no `tickets` step. Ticket 03 adds the floor layer to the v3 branch of `_inspect` after `rules`. Ticket 10 adds `block_data/v3/book.json` (the globs already cover it) and the `--version 3` flag. Test-only helper note: `access` values for `agent` are `read|workspace`.


**Review fixes (round 2)**: the round 1 finding was the `skipUnless(find_spec("jsonschema"))` guard in `tests/py/test_blocks_v3.py`. The plan now says `Floor: allow flow-edit, skip` and allows only the optional-extra guard. I checked the diff against 9ab2b4d for every skip: the only one is `needs_jsonschema = unittest.skipUnless(find_spec("jsonschema"), ...)` (used on 2 test classes), which is that guard. The only other "skipped" in the diff is a result enum value in `block_data/v3/blocks/acceptance_run.schema.json`, not a test skip. No code change was needed. Re-ran: test_blocks_v3 OK (16), test_block_catalog OK (7), test_block_schemas_v2 OK (15), the v3 check prints `v3 True`.


## Review findings (round 1, floor guard)

floor guard: the diff weakens the bar instead of meeting it
skip: tests/py/test_blocks_v3.py: needs_jsonschema = unittest.skipUnless(find_spec("jsonschema"), "jsonschema is not installed")
if a finding is intended, the ticket needs a line like: Floor: allow <category>
