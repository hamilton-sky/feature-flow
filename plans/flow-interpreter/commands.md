# Commands: flow-interpreter

The real commands for this project, read from its own CI (`.github/workflows/tests.yml` runs `bash tests/run.sh`, the sharded `python tests/shard.py` and `python tests/package_smoke.py dist`) and CONTRIBUTING.md ("Run the checks before a pull request: `python3 -m unittest discover -s tests/py` and `bash tests/run.sh`"). `tests/run.sh` runs that same unittest discovery itself, so Test runs it once. There is no build step and no linter. Approved by a human when the plan is approved. Workers read this file and must not change it.

The flow runs Smoke before every ticket and Test after every ticket, so each must run without asking anything and exit non zero on failure.

- Smoke is the Python 3.9 parse check from `tests/run.sh` ("the conductor parses as Python 3.9"), widened to every `.py` file under `feature_flow/` and `scripts/` so the new modules of this feature are parsed too. It runs in under a second and exits 1 on a syntax error.
- No `Quick:` line: the only subset in the project's config is the unittest discovery, which is most of `tests/run.sh`'s time.
- No `Build:` and no `Lint:` line: the project has neither.
- `Shared:` names the files most tickets change: the CLI's command table, the `blocks` CLI and its MCP server and schemas, the skill copies, the trust test that names the shipped guides, the package smoke test, the catalog module every block ticket edits, and the version files.
- `Sensitive:` makes every ticket that edits feature-flow's own code, guides, roles or skills level 3.
- `Acceptance:` runs only the tests under `plans/flow-interpreter/acceptance/` (spec.md, Acceptance tests). `tests/run.sh` discovers only `tests/py`, so Test never runs them.
- `Mode: careful` is the brief's `Mode:` line.

Mode: `careful`
Test: `bash tests/run.sh`
Smoke: `python3 -c "import ast,pathlib; [ast.parse(p.read_text(encoding='utf-8'), str(p), feature_version=(3, 9)) for d in ('feature_flow', 'scripts') for p in pathlib.Path(d).rglob('*.py')]"`
Shared: feature_flow/cli.py, feature_flow/command.py, feature_flow/commands/blocks.py, feature_flow/commands/block_mcp.py, feature_flow/commands/block_mcp_schemas.py, feature_flow/commands/block_api.py, feature_flow/plan/block_catalog.py, skills/feature-flow/SKILL.md, adapters/codex/feature-flow/SKILL.md, .claude/skills/feature-flow/SKILL.md, .agents/skills/feature-flow/SKILL.md, tests/py/test_blocks_mcp.py, tests/py/test_blocks_cli.py, tests/py/test_trust_runner.py, tests/package_smoke.py, pyproject.toml, feature_flow/__init__.py, .claude-plugin/plugin.json
Sensitive: feature_flow/, scripts/, guides/, skills/, adapters/, agents/, .claude/, .agents/, pyproject.toml
Acceptance: `python3 -m unittest discover -s plans/flow-interpreter/acceptance -v`
