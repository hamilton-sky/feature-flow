# Commands for flow-quality

Mode: `feature`
Lanes: `1`
Smoke: `python3 tests/shard.py only test_layout.py`
Test: `python3 tests/shard.py only test_gate_skip.py test_health.py test_cwd.py test_layout.py test_conductor_package.py test_flow_plan.py test_flow_page.py test_block_progress.py test_block_views_v2.py test_view.py test_modes.py test_release_and_links.py test_launch.py && node tests/viewer-logic.test.js scripts/flow-view.html`
Quick: `python3 tests/shard.py only {changed:tests/py/test_*.py}`
Lint: `ruff check .`
Sensitive: feature_flow/, scripts/, packages/forkboard/forkboard/, benchmarks/
Story build-evidence: `strict`
Acceptance: `python3 -m unittest discover -s plans/flow-quality/acceptance -v`

The Python package runs from source. Packaging belongs to release CI. The targeted offline gate follows CONTRIBUTING.md, tests/shard.py and tests/run.sh. Quick selects only changed Python modules from Test for these footprints. Run the complete `bash tests/run.sh` separately before a PR. For this build set `FLOW_SCOUTS=off` and use Node 24. Make Forkboard's installed Playwright resolvable via NODE_PATH for the browser proof. No gate or ticket check launches paid trials.
