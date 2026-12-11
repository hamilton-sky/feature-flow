# Prove the bar end to end

Type: task
Status: resolved
Blocked by: 11, 12
Test first: no
Level: 1

Run the map's bar. Do not change code in this ticket: if something fails, say which story or test and stop for a re-plan (a fix ticket is written by the conductor when the acceptance run fails).

- `bash tests/run.sh` prints `0 failed`, and `python3 tests/py/test_golden.py` compares every recording equal (no recording changed: `git status` shows nothing under `tests/py/golden/`).
- The bar's second half is the acceptance suite: a `flow.json` that moves the tester after ticket 1, adds a consult before review and makes the acceptance run an explicit block runs in that order (stories 2, 3 and 4). The conductor runs `python3 -m unittest discover -s plans/flow-interpreter/acceptance -v` itself once every ticket is resolved; record its result in the Answer.
- Record in the Answer: the number passed by `tests/run.sh`, the acceptance test count, and any follow-up.

## Not in this ticket

- Any code or doc change.

## Done when

- `bash tests/run.sh` prints `0 failed`.
- `python3 tests/py/test_golden.py` compares equal to every recording, and nothing under `tests/py/golden/` is modified.

```check
# The conductor runs this block before review.
$ bash tests/run.sh
prints 0 failed
$ python3 -m unittest discover -s tests/py -p "test_golden.py"
prints OK
$ python3 -c "import subprocess; o = subprocess.run(['git', 'status', '--porcelain', '--', 'tests/py/golden'], stdout=subprocess.PIPE, universal_newlines=True).stdout; print('golden clean', o.strip() == '')"
prints golden clean True
```

## Reference

- map.md (the bar), spec.md (Goal and the bar; Acceptance tests)

## Answer

- **Built**: nothing (no code or doc change); only this Status and Answer, a map.md line.
- **Proof**:
  - `bash tests/run.sh`: `467 passed, 0 failed`, exit 0.
  - `python3 -m unittest discover -s tests/py -p "test_golden.py"`: Ran 14 tests, OK. `git status --porcelain -- tests/py/golden` is empty (`golden clean True`).
  - Acceptance suite (`python3 -m unittest discover -s plans/flow-interpreter/acceptance -v`): 56 tests run, 12 failures, 44 pass.
- **Acceptance failures**:
  - Ten are tests the product owner ruled wrong; the tester changes them at the end of the run: Story 4 `test_an_acceptance_run_placed_after_a_consult_runs_after_the_answer`; Story 7 `test_careful_and_explore_have_a_brainstorm_step_before_plan` (explore subtest); Story 8 `test_get_version_3_gives_a_scaffold_that_validates_once_placed_in_a_flow` (8 subtests: brainstorm, tester, acceptance_run, fix_tickets, scout, consult, plan_repair, handoff).
  - Two are real gaps for the conductor's fix tickets: Story 1 `test_the_explore_template_prints_the_same_next_lines` (explore stops at its first build with "STOP Block Flow ticket step floor-guard was not reached") and `test_edge_cases.EdgeCases.test_an_acceptance_run_before_the_ticket_loop_is_refused` (the issue message names the type, not the step id `acceptance-run`).
  - Stories 2 and 3 pass (tester moved after ticket 1, consult before review).
- **Decisions**: resolved rather than re-plan, since the ticket says the conductor writes fix tickets when the acceptance run fails.
- **Shortcuts taken**: none.
- **For later tickets**: follow-ups are the two real gaps above (fix tickets) and the tester's update of the ten wrong tests.
