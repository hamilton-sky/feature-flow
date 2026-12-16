# Faster, verifiable handoffs

## Destination

Fewer avoidable waits without hiding failure. The bar is `python3 tests/shard.py only test_build_setup.py test_lanes_width.py test_lanes_drive.py test_tester_drive.py test_contract.py test_contract_prompts.py test_prompts.py test_own_install.py test_skills.py test_lane_replay.py test_roles_contract.py && ruff check .`. Run the independent Acceptance command separately.

## Decisions so far

- The offline implementation uses 0.66.0 as its baseline on a separate branch. No release or user installation is part of this plan.
- Use auto lanes and no grouped stories. The three opening tasks target different files. Keep shared edits explicit and re-evaluate available lanes before starting. Let the conductor enforce actual conflicts.
- Respect explicit user limits and retain level 3 safeguards. Allow edits to the flow's own files only where listed, with review.
- Fixtures must remain offline. Use the project test harness, no external agent calls, no new dependencies.
- Compare one lane and auto using identical approved inputs. Count time to verified completion, tokens if recorded, failures, retries, conflicts and interventions. Never record an unsupported metric as zero.

## Open questions

None for the offline prototype. Ask before changing the execution policy of existing accepted plans.
