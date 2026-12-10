# Add the version 3 flow schema and the eight new blocks to the catalog

Type: task
Status: open
Blocked by: —
Test first: yes
Level: 3
Floor: allow flow-edit
Builder: backend
Touches: feature_flow/plan/block_catalog.py, feature_flow/plan/block_data/v3/ (new), feature_flow/plan/block_rules_v3.py (new), tests/py/test_blocks_v3.py (new), pyproject.toml, tests/package_smoke.py

The catalog learns a version 3 (spec.md, Interfaces: The version 3 flow document). Nothing runs it yet.

- `feature_flow/plan/block_data/v3/flow.schema.json` (new) and `blocks/<type>.schema.json` for `brainstorm`, `scout`, `tester`, `acceptance_run`, `fix_tickets`, `consult`, `plan_repair` and `handoff`, with the inputs the spec table names, each with an `examples` list and an `x-resultSchema` like the version 2 schemas (copy their shape from `block_data/v2/`). Version 3 includes every version 2 block.
- `block_catalog.py`: `_data(3)`, `_versioned_blocks(3)`, `catalog_list(3)`, `catalog_get(name, 3)` (scaffold with `"version": 3` for the new blocks), `_validator(3)`, and `_inspect` for `flow.version == 3`: schema, then `_graph` with the version 2 rules and no template ids, then the rules of `block_rules_v3.py`. Versions 1 and 2 behave exactly as now. The floor layer for version 3 is the settle of ticket 03; do not add it here.
- `block_rules_v3.py` (new, pure): a `tickets` (`for_each_ticket`) step exists in a build mode (not `explore`); at most one `tester`, `tickets`, `acceptance_run`; `tester.after_ticket` matches `^[0-9]{2}$`; `acceptance_run` needs `tickets` and its `on_fail` names a `fix_tickets` step; a `fix_tickets` step needs its source step (`acceptance_run` or the feature review). A violation is an issue with `code: "graph"` and the step's path.

- `pyproject.toml`: `[tool.setuptools.package-data]` for `feature_flow.plan` gains `block_data/v3/*.json` and `block_data/v3/blocks/*.json` (this also ships ticket 10's `v3/book.json`). `tests/package_smoke.py`: a `BLOCK_DATA_V3` / `BLOCK_RESOURCES_V3` set (flow schema, the eight new block schemas) checked like `BLOCK_RESOURCES_V2`. The trust digest (`scripts/flow-trust.py`, `tree(parent / "feature_flow")`) walks the whole `feature_flow` folder, so a new `v3/` folder is covered with no edit; the test below proves it.

Add `tests/py/test_blocks_v3.py` (new): each new block's scaffold from `catalog_get(name, 3)` validates placed in a minimal version 3 flow; each rule above has one passing and one failing flow; `catalog_list(1)` and `catalog_list(2)` are unchanged (same names as before); a version 1 and a version 2 sample flow still validate; every `block_data/v3/**/*.json` file appears in the `pyproject.toml` package-data globs; and the trust digest changes when a file is added under `block_data/v3/` (use the digest helper `tests/py/test_trust_runner.py` uses, in a temp copy).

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

