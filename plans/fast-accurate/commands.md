# Commands for fast-accurate

Mode: `feature`
Lanes: `auto`
Smoke: `python3 tests/shard.py only test_layout.py`
Test: `python3 tests/shard.py only test_build_setup.py test_lanes_width.py test_lanes_drive.py test_tester_drive.py test_contract.py test_contract_prompts.py test_prompts.py test_own_install.py test_skills.py test_lane_replay.py test_roles_contract.py`
Quick: `python3 tests/shard.py only test_contract.py test_lanes_width.py`
Lint: `ruff check .`
Acceptance: `python3 -m unittest discover -s plans/fast-accurate/acceptance -v`
Sensitive: feature_flow/, scripts/, guides/, agents/, adapters/, benchmarks/

Use the offline project test environment with Git, Ruff and the repository's development dependencies. No live agent sessions, publication, or changes to user installs.
