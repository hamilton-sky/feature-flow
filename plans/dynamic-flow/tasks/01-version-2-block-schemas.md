# Add the version 2 block schemas and validate version 2 flows

Type: task
Status: resolved
Blocked by: —
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Builder: backend
Touches: feature_flow/plan/block_data/v2/, feature_flow/plan/block_catalog.py, feature_flow/commands/block_mcp_schemas.py, pyproject.toml, tests/package_smoke.py, tests/py/test_block_schemas_v2.py

Describe only: nothing runs the new blocks yet. Add `feature_flow/plan/block_data/v2/` (new) with `flow.schema.json` and `blocks/when.schema.json`, `blocks/ask_human.schema.json`, `blocks/review.schema.json` and `blocks/decide.schema.json`, as spec.md § Interfaces (The version 2 flow document) lists them. The version 1 files under `feature_flow/plan/block_data/v1/` do not change.

- The version 2 flow schema: `flow` is one of the five modes, `version` is the constant 2, optional `adopt` (`"stricter"`) and `unsafe` (a non-empty string), and a step whose `type` adds `decide`, whose `version` is 1 or 2, and which may carry `at` (`before_build`, `after_build`, `after_review`, `on_fail`, `after_tickets`). A version 1 step's `inputs` validate against the version 1 block schema and a version 2 step's against the version 2 one; `version: 2` is allowed only for `when`, `ask_human`, `review` and `decide`, and `decide` only at version 2. Reference the version 1 block schemas from the version 2 flow schema through the same `Registry` that `_validator` builds, so no version 1 file is copied.
- Each new block schema carries `examples` and an `x-resultSchema`, like the version 1 ones (`decide`'s result: `choice`, `by`, `reason`).
- In `feature_flow/plan/block_catalog.py`: `validate_flow` and `explain_flow` dispatch on the flow's `version` (a cached validator per version; anything but 2 goes down the version 1 path exactly as today, so version 1 output is byte for byte the same). For version 2, `_graph` also: treats `build` and `stop` in `then`, `otherwise` and option `then` lists as route words, not references; lets `decide` and `ask_human` options own the steps they name, and lets one step name the same target in several of its options; refuses a step with the id `stop`; allows `at` only on a step that no `when`, `decide` or `ask_human` owns; requires an appended `review`'s `on_fail` to be `build` or `stop`; lets a `decision` condition name a `decide` step as well as an `ask_human`; and refuses a `when` at `after_tickets` whose condition names a ticket fact (`level`, `touches`, `ticket_field`, `failures`, `attempt`, `check`, `consult`). `checks` stays `["schema", "local_graph"]` here; the floor layer is added later. `catalog_list(version=1)` and `catalog_get(name, version=1)` gain a version argument whose default is today's behaviour, so the CLI and MCP, which keep calling them without it, print the same; version 2 lists and gets the version 2 set (the twelve blocks, at version 2 where a version 2 schema exists, plus `decide`), and a version 2 `get` of `decide` works while a version 1 `get` of it stays an unknown block.
- `feature_flow/commands/block_mcp_schemas.py`: `explain`'s step `version` accepts 1 or 2, so `blocks_explain` of a version 2 flow passes its output schema.
- `pyproject.toml`: add `block_data/v2/*.json` and `block_data/v2/blocks/*.json` to `feature_flow.plan`'s package data. `tests/package_smoke.py`: assert the wheel carries the five new files beside the version 1 list (`BLOCK_DATA`).

Add `tests/py/test_block_schemas_v2.py` (new): spec.md's example (the careful template from `mode_flow("careful")` with `version` 2 and the five example steps appended, `auth-touch` and `twice-failed` added to `tickets.inputs.steps`) validates; each version 2 block schema's examples validate against it; the graph rules above, one case each; a version 1 flow's `validate_flow` and `explain_flow` results equal the results of the version 1 path; `explain_flow` of the example passes `OUTPUT_SCHEMAS["explain"]`. Skip with a reason when jsonschema is missing, as `tests/py/test_block_catalog.py` does.

## Not in this ticket

- The floor layer (paths to done, bounds, defaults, read-only deciders, `unsafe`): its own ticket, after the ratchet.
- Running any version 2 step: admission and the runtime come later.
- `blocks list` or `blocks get` for version 2: the book's pages give each block's version 2 parameters.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_block_schemas_v2.py" -v` prints `OK`.
- `python3 -m unittest discover -s tests/py -p "test_block_catalog.py" -v` still prints `OK`, unchanged.
- The version 1 catalog still lists 12 blocks, and `catalog_get("decide", 2)` returns the new block's scaffold at version 2 (the check below prints `12 13 decide 2`).
- `pyproject.toml` ships the version 2 data (the check below prints `v2 data True`; it reads `pyproject.toml` as text, since `tomllib` needs Python 3.11 and the floor is 3.9).
- `bash tests/run.sh` passes (the gate runs it).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_block_schemas_v2.py" -v
prints OK
$ python3 -m unittest discover -s tests/py -p "test_block_catalog.py" -v
prints OK
$ python3 -c "from feature_flow.plan.block_catalog import catalog_list, catalog_get; s = catalog_get('decide', 2)['scaffold']; print(len(catalog_list()['blocks']), len(catalog_list(2)['blocks']), s['type'], s['version'])"
prints 12 13 decide 2
$ python3 -c "t = open('pyproject.toml', encoding='utf-8').read(); print('v2 data', 'block_data/v2/*.json' in t and 'block_data/v2/blocks/*.json' in t)"
prints v2 data True
```

## Reference

- spec.md § Interfaces (The version 2 flow document, Python), § Design (Facts, the boundaries), § Decisions (Where version 2 lives, Step versions, How a step names its boundary, Route targets)
- `feature_flow/plan/block_catalog.py` (`_validator`, `_graph`, `_inspect`, `catalog_get`), `feature_flow/plan/block_data/v1/` (read-only), `feature_flow/plan/block_modes.py` (`mode_flow`)

## Answer

**Built**: `feature_flow/plan/block_data/v2/` (`flow.schema.json`, `blocks/{when,ask_human,review,decide}.schema.json`); `feature_flow/plan/block_catalog.py` (version-dispatched `_validator`, `catalog_list/catalog_get(version=1)`, v2 `_graph` rules, v2 `explain` steps carry `version`); `feature_flow/commands/block_mcp_schemas.py` (explain step gets optional `version` of 1 or 2); `pyproject.toml` (v2 globs); `tests/package_smoke.py` (`BLOCK_RESOURCES_V2` checked in the wheel); `tests/py/test_block_schemas_v2.py` (test-only commit first, 811afee).

**Proof**:
- `python3 -m unittest discover -s tests/py -p "test_block_schemas_v2.py" -v`: 15 tests, `OK` (failed 9 failures + 7 errors at the test-only commit).
- `... -p "test_block_catalog.py"`: 7 tests, `OK`. Also `test_blocks_*.py` (11, OK), `test_block_modes.py` (12, OK), `test_layout.py` (7, OK), Smoke command ok.
- catalog check printed `12 13 decide 2`; pyproject check printed `v2 data True`.
- `bash tests/run.sh`: left to the conductor's gate.
- Not run: the wheel/sdist build (`build` is not installed here), so the new `package_smoke.py` check is unexercised.

**Decisions**:
- Route words (`build`, `stop`) are skipped only in `then`, `otherwise` and option `then` lists, not in `steps` lists, because the template's `tickets.inputs.steps` names the real `build` step.
- "Appended" means not an id of `mode_flow(flow["flow"])`'s template; an appended review's `on_fail` must be `build` or `stop`, template reviews keep the version 1 ancestor rule.
- `at` is refused only when the step's owner is a non-template `when`/`decide`/`ask_human`: the spec has `after_tickets` steps listed in the template's `build-approved` (a `when`), so the literal reading would refuse the spec's own layout.
- A version 2 `default` must name an option (graph check, only when `default` is present, as the template's version 1 `ask_human` has none).
- `explain_flow` adds `version` to each step only for version 2 flows; version 1 output is unchanged.
- v1 block schemas are referenced from the v2 flow schema by their absolute v1 `$id`s through the same Registry.

**Shortcuts taken**: none.

**For later tickets**: `validate_flow` of a version 2 flow now returns valid, so `conductor/block_admission.py` will admit it until the admission ticket changes it. `checks` has no `"floor"` yet; the floor ticket must add it (acceptance tests expect `["schema","local_graph","floor"]`). `_graph` is now 280 lines in `block_catalog.py` (limit 700).

**Round 3 (re-proof)**: the work was already in HEAD; the ticket now carries `Floor: allow flow-edit, skip`, so the `skipUnless(find_spec("jsonschema"))` decorator the ticket asks for is allowed. No code changed. Re-ran fresh: `test_block_schemas_v2.py` 15 tests OK (none skipped, jsonschema installed); `test_block_catalog.py` 7 tests OK; catalog check printed `12 13 decide 2`; pyproject check printed `v2 data True`; `bash tests/run.sh` left to the conductor's gate.

## Review findings (round 1, floor guard)

floor guard: the diff weakens the bar instead of meeting it
skip: tests/py/test_block_schemas_v2.py: @unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")
if a finding is intended, the ticket needs a line like: Floor: allow <category>

## Attempt note

Round 2: the only finding is the floor guard's `skip` on `@unittest.skipUnless(find_spec("jsonschema"), ...)` in `tests/py/test_block_schemas_v2.py`. I did not change anything. The ticket's own text asks for it ("Skip with a reason when jsonschema is missing, as `tests/py/test_block_catalog.py` does", which has the identical decorator on lines 39 and 66), but the ticket has no `Floor: allow skip` line and I may not edit the ticket above the Answer. Dropping the decorator would make the file error on any machine without the optional `blocks` extra (CI installs neither `jsonschema` nor the extra: `grep jsonschema .github pyproject.toml tests/run.sh` finds only the extras lines). Swapping it for `raise unittest.SkipTest` in `setUpClass` would be the same skip by another name, so I did not do it.
Needed from a human: either add `Floor: allow skip` to this ticket (the skip is what the ticket asks for), or change the ticket to say the tests require jsonschema and CI must install it (the latter touches `.github/`, outside `Touches:`).
