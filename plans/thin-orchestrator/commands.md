# Commands: thin-orchestrator

These are the project's real commands. They come from its own CI, where `.github/workflows/tests.yml` runs `bash tests/run.sh` and the sharded `python tests/shard.py`, and from CONTRIBUTING.md ("Run the checks before a pull request: `bash tests/run.sh`, which runs the unit tests in `tests/py` as four shards side by side"). A human approves them with the plan. Workers read this file and must not change it.

The flow runs Smoke before every ticket and Test after every ticket. Each must run without asking anything and exit non zero on failure.

- Smoke is the Python 3.9 parse check of every `.py` file under `feature_flow/` and `scripts/`, as the last plans used. It runs in under a second and exits 1 on a syntax error.
- There is no `Quick:` line. The project's config has no clearly faster subset of `tests/run.sh`.
- There is no `Build:` and no `Lint:` line, because the project has neither.
- `Shared:` names the version files. Only ticket 04 changes them.
- `Sensitive:` names `scripts/flow-trust.py`. No ticket edits it; a ticket that did would be level 3 by rule.
- `Acceptance:` runs only the tests under `plans/thin-orchestrator/acceptance/` (spec.md, Acceptance tests). `tests/run.sh` discovers only `tests/py`, so Test never runs them.
- `Mode: feature` is the brief's `Mode:` line.

Mode: `feature`
Test: `bash tests/run.sh`
Smoke: `python3 -c "import ast,pathlib; [ast.parse(p.read_text(encoding='utf-8'), str(p), feature_version=(3, 9)) for d in ('feature_flow', 'scripts') for p in pathlib.Path(d).rglob('*.py')]"`
Shared: feature_flow/__init__.py, .claude-plugin/plugin.json
Sensitive: scripts/flow-trust.py
Acceptance: `python3 -m unittest discover -s plans/thin-orchestrator/acceptance -v`
