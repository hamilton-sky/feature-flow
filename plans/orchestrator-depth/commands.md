# Commands: orchestrator-depth

These are the project's real commands, read from CI (`.github/workflows/tests.yml` runs `bash tests/run.sh` and the sharded `python tests/shard.py`) and CONTRIBUTING.md ("Run the checks before a pull request: `bash tests/run.sh`"). Workers read this file and must not change it.

- Test is the whole suite (`bash tests/run.sh`, about 11 minutes). `Quick:` is the project's own fast subset: only the `tests/py/test_*.py` files a ticket changed (`tests/shard.py only`), the example in the planner guide.
- Smoke is the Python 3.9 parse check of every `.py` file under `feature_flow/` and `scripts/` (under a second).
- There is no `Build:` and no `Lint:` line: the project has neither.
- `Shared:` names the version files, which only ticket 07 changes (ticket 08 only runs the bar).
- `Sensitive:` names the flow's own code, so every ticket that edits it is level 3 by rule.
- `Acceptance:` runs only the tests under `plans/orchestrator-depth/acceptance/`, which `tests/run.sh` never discovers.
- The two `Story <name>:` lines give each build story its review depth (spec.md, Decisions).

Mode: `feature`
Test: `bash tests/run.sh`
Quick: `python3 tests/shard.py only {changed:tests/py/test_*.py}`
Smoke: `python3 -c "import ast,pathlib; [ast.parse(p.read_text(encoding='utf-8'), str(p), feature_version=(3, 9)) for d in ('feature_flow', 'scripts') for p in pathlib.Path(d).rglob('*.py')]"`
Shared: feature_flow/__init__.py, .claude-plugin/plugin.json
Sensitive: feature_flow/conductor/, feature_flow/commands/drive.py, feature_flow/cli.py, scripts/flow-trust.py
Acceptance: `python3 -m unittest discover -s plans/orchestrator-depth/acceptance -v`
Story level-3-stories: `strict`
Story depth-command: `strict`
