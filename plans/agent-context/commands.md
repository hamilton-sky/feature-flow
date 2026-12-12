# Commands: agent-context

The real commands for this project, read from its own CI (`.github/workflows/tests.yml` runs `bash tests/run.sh`, the sharded `python tests/shard.py` and `python tests/package_smoke.py dist`) and CONTRIBUTING.md ("Run the checks before a pull request: `python3 -m unittest discover -s tests/py` and `bash tests/run.sh`"). `tests/run.sh` runs that same unittest discovery itself, so Test runs it once. There is no build step and no linter. Approved by a human when the plan is approved. Workers read this file and must not change it.

The flow runs Smoke before every ticket and Test after every ticket, so each must run without asking anything and exit non zero on failure.

- Smoke is the Python 3.9 parse check from `tests/run.sh` ("the conductor parses as Python 3.9"), widened to every `.py` file under `feature_flow/` and `scripts/`. It runs in under a second and exits 1 on a syntax error.
- No `Quick:` line: the only subset in the project's config is the unittest discovery, which is most of `tests/run.sh`'s time (about 7 minutes in all).
- No `Build:` and no `Lint:` line: the project has neither.
- `Shared:` names the files most tickets change: the `blocks` catalog module, the MCP schemas and their test, the version files and the trust test.
- `Sensitive:` makes every ticket that edits feature-flow's own code, guides, roles or skills level 3 (the prompts a free text reaches are among them).
- `Acceptance:` runs only the tests under `plans/agent-context/acceptance/` (spec.md, Acceptance tests). `tests/run.sh` discovers only `tests/py`, so Test never runs them.
- `Mode: feature` is the brief's `Mode:` line.

Mode: `feature`
Test: `bash tests/run.sh`
Smoke: `python3 -c "import ast,pathlib; [ast.parse(p.read_text(encoding='utf-8'), str(p), feature_version=(3, 9)) for d in ('feature_flow', 'scripts') for p in pathlib.Path(d).rglob('*.py')]"`
Shared: feature_flow/plan/block_catalog.py, feature_flow/commands/block_mcp_schemas.py, tests/py/test_blocks_mcp.py, tests/py/test_trust_runner.py, feature_flow/__init__.py, .claude-plugin/plugin.json, pyproject.toml
Sensitive: feature_flow/, scripts/, guides/, skills/, adapters/, agents/, .claude/, .agents/, pyproject.toml
Acceptance: `python3 -m unittest discover -s plans/agent-context/acceptance -v`
