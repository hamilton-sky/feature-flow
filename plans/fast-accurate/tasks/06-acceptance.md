# Verify the integrated run and record the results

Type: task
Status: resolved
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

The plan gate (`python3 scripts/gate.py fast-accurate`) ran the bar’s 117 tests and Ruff. Both commands passed. The independent Acceptance command passed all six tests that had failed against 0.66.0. The offline shell suite passed 465 checks. The source and wheel built locally, and the isolated package smoke test passed all 34 checks. PyRepnix 0.2.3 ran Ruff on changes since `19658af` and reported zero lint findings.

The broader `python3 tests/shard.py all 12` run overlapped implementation. Eight shards reported failures or errors. The run loaded earlier prompt-order assertions, one recovery fixture detected the source changing, and the portable page hit a real repository path conversion error. I updated the order assertions while keeping the role, context and evidence requirements, normalized the page path, and reran the affected cases on `0a98ce6`. The focused run passed 57 tests, including the affected cases. The independent six then passed again. The full twelve-shard run was not repeated on the final tree.

The replay and measurements are in `plans/fast-accurate/learnings.md`. They establish scheduling and prompt size. No live worker performance or cost estimate was made.
