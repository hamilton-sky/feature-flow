# Follow-ups: dynamic-flow

What the run left for later: minor findings of passing reviews, the findings a level 2 ticket passed with after 2 review rounds, and Done when checks this host could not pass. Each is a candidate for a cleanup ticket.

## 01-version-2-block-schemas (left for later)

- 1. minor tests/py/test_block_schemas_v2.py: "version_one_results_are_unchanged" only compares v1 results to fixed expectations. It never compares them to the v1 path (`validate_flow` and `explain_flow` of `mode_flow("careful")` against a copy of the old logic). It would still pass if v1 output drifted in a way the fixed shape doesn't cover - add a golden v1 `explain_flow` output, or accept as is. (no rule) (pair review)
- 2. minor feature_flow/plan/block_catalog.py `_inspect`: `flow.get("version") == 2` also matches the float 2.0, so a flow with `"version": 2.0` validates as v2. Test `isinstance(v, int) and not isinstance(v, bool)`, or leave it, since JSON schema `const` treats 2.0 as 2 as well. (no rule) (pair review)
- 3. minor tests/py/timings.json: no entry for the new test file, and CONTRIBUTING.md asks for `python3 tests/shard.py time` after adding a test file. Refresh it. (rule: CONTRIBUTING.md: after adding or slowing down a test file, refresh it with `python3 tests/shard.py time`) (pair review)
- 4. minor tests/py/test_block_schemas_v2.py: the `Version2` class uses `skipUnless(find_spec("jsonschema"))`, a dependency gate rather than a platform gate. The ticket asks for it and the v1 twin does the same, so this is noted only. (rule: CONTRIBUTING.md: tests must not skip by platform) (pair review)
