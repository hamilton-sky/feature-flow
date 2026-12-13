# Commands: agent-contract

These are the project's real commands. They come from its own CI, where `.github/workflows/tests.yml` runs `bash tests/run.sh` and the sharded `python tests/shard.py`, and from CONTRIBUTING.md ("Run the checks before a pull request: `bash tests/run.sh`, which runs the unit tests in `tests/py` as four shards side by side"). A human approves them with the plan. Workers read this file and must not change it.

The flow runs Smoke before every ticket and Test after every ticket. Each must run without asking anything and exit non zero on failure.

- Smoke is the Python 3.9 parse check of every `.py` file under `feature_flow/` and `scripts/`, as the agent-context plan used. It runs in under a second and exits 1 on a syntax error.
- There is no `Quick:` line. The project's config has no clearly faster subset of `tests/run.sh`, and the unit-test shards are most of its time.
- There is no `Build:` and no `Lint:` line, because the project has neither.
- `Shared:` names the version files and the golden recordings. Tickets 02 and 03 both re-record `tests/py/golden/`, so they are also ordered against each other.
- `Sensitive:` names the one trust-critical file, `scripts/flow-trust.py`, so only a ticket that edits it is level 3 by rule. That is ticket 04, which stays level 3. The user narrowed this line from the whole of feature-flow's own code (decisions.md).
- `Gate: batch 3` runs the full gate and one reviewer for each checkpoint of 3 tickets, plus the final feature review (decisions.md).
- `Acceptance:` runs only the tests under `plans/agent-contract/acceptance/` (spec.md, Acceptance tests). `tests/run.sh` discovers only `tests/py`, so Test never runs them.
- `Mode: feature` is the brief's `Mode:` line.

Mode: `feature`
Test: `bash tests/run.sh`
Smoke: `python3 -c "import ast,pathlib; [ast.parse(p.read_text(encoding='utf-8'), str(p), feature_version=(3, 9)) for d in ('feature_flow', 'scripts') for p in pathlib.Path(d).rglob('*.py')]"`
Shared: feature_flow/__init__.py, .claude-plugin/plugin.json, tests/py/golden/
Sensitive: scripts/flow-trust.py
Gate: `batch 3`
Acceptance: `python3 -m unittest discover -s plans/agent-contract/acceptance -v`
