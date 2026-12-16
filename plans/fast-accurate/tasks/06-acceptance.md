# Verify the integrated run and record the results

Type: task
Status: open
Blocked by: 01, 02, 03, 04, 05
Test first: no
Level: 1
Touches: plans/fast-accurate/tasks/06-acceptance.md

Run the bar from map.md. Record the actual results including failures in this ticket's Answer and resolve it. The conductor runs independent acceptance separately.

## Not in this ticket

- Product edits, changing tests or any paid benchmark.

## Done when

- `python3 tests/shard.py only test_build_setup.py test_lanes_width.py test_lanes_drive.py test_tester_drive.py test_contract.py test_contract_prompts.py test_prompts.py test_own_install.py test_skills.py test_lane_replay.py test_roles_contract.py && ruff check .` exits zero and prints `All checks passed!`.

```check
$ python3 tests/shard.py only test_build_setup.py test_lanes_width.py test_lanes_drive.py test_tester_drive.py test_contract.py test_contract_prompts.py test_prompts.py test_own_install.py test_skills.py test_lane_replay.py test_roles_contract.py && ruff check .
exit 0
prints All checks passed!
```

## Reference

- plans/fast-accurate/spec.md

## Answer
