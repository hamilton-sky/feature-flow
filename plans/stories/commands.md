# Commands: stories

These are the project's real commands. They come from its own CI, where `.github/workflows/tests.yml` runs `bash tests/run.sh` and the sharded `python tests/shard.py`, and from CONTRIBUTING.md ("Run the checks before a pull request: `bash tests/run.sh`, which runs the unit tests in `tests/py` as four shards side by side"). A human approves them with the plan. Workers read this file and must not change it.

The flow runs Smoke before every ticket and Test after every ticket. Each must run without asking anything and exit non zero on failure.

- Smoke is the Python 3.9 parse check of every `.py` file under `feature_flow/` and `scripts/`, as the last plans used. It runs in under a second and exits 1 on a syntax error.
- There is no `Quick:` line. This feature is what teaches the conductor to fill a Quick command with the files a ticket changed (ticket 02), and the conductor that builds this plan cannot fill one yet, so a `Quick:` line here would run with its placeholder left in. After 0.55.0 this repo's own Quick is `python3 tests/shard.py only {changed:tests/py/test_*.py}` (ticket 07 writes it into `CONTRIBUTING.md`, the file a planner of this repo reads, and the planner guide gives it as the example).
- There is no `Build:` and no `Lint:` line, because the project has neither.
- `Shared:` names the version files. Only ticket 07 changes them.
- `Sensitive:` names `scripts/flow-trust.py`. No ticket edits it; a ticket that did would be level 3 by rule.
- `Acceptance:` runs only the tests under `plans/stories/acceptance/` (spec.md, Acceptance tests). `tests/run.sh` discovers only `tests/py`, so Test never runs them.
- `Mode: feature` is the brief's `Mode:` line.
- The two `Story <name>:` lines group this plan's own tickets, with a review depth each (spec.md, Decisions). The conductor that builds this plan does not read them yet; they are the plan's own use of the format it adds.

Mode: `feature`
Test: `bash tests/run.sh`
Smoke: `python3 -c "import ast,pathlib; [ast.parse(p.read_text(encoding='utf-8'), str(p), feature_version=(3, 9)) for d in ('feature_flow', 'scripts') for p in pathlib.Path(d).rglob('*.py')]"`
Shared: feature_flow/__init__.py, .claude-plugin/plugin.json
Sensitive: scripts/flow-trust.py
Acceptance: `python3 -m unittest discover -s plans/stories/acceptance -v`
Story cheaper-checks: `light`
Story story-builds: `strict`
