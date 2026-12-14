# Run the bar and record the result

Type: task
Status: resolved
Blocked by: 07
Test first: no
Level: 1

This is the acceptance ticket and it changes no file. It runs the bar from spec.md (Goal and the bar), writes the results in its Answer and resolves, even when a command fails; the conductor runs the acceptance tests itself once every ticket is resolved. It is not part of a story.

- Run `bash tests/run.sh` (in the background; it takes several minutes) and `python3 -m feature_flow --version`, and write both results in the Answer.
- Run the acceptance command from `commands.md` too and record the result in the Answer, without making it part of a check.

## Not in this ticket

- Any change to code, tests, docs or the plan: tickets 01 to 07.

## Done when

- `python3 -m feature_flow --version` prints `feature-flow 0.55.0`.
- `bash tests/run.sh` prints `0 failed`.

```check
# The conductor runs this block before review.
$ python3 -m feature_flow --version
prints feature-flow 0.55.0
$ bash tests/run.sh
prints 0 failed
```

## Reference

- spec.md § Goal and the bar

## Answer


**Built**: no file changed (acceptance ticket).

**Proof**:
- `python3 -m feature_flow --version` printed `feature-flow 0.55.0`.
- `bash tests/run.sh` exit 0, last line `467 passed, 0 failed`.
- Acceptance (recorded, not part of a check): `python3 -m unittest discover -s plans/stories/acceptance -v` ran 49 tests, 2 failures, exit 1:
  - story 2 `test_a_red_full_gate_reopens_the_ticket_that_broke_it`: `0 != 1` on `run.count("GATE-FULL")`.
  - story 3 `test_a_passed_story_logs_story_done_with_its_depth`: `STORY-DONE s1 light` not in the log (the log ends at VERDICT-PASS; STORY-DONE is logged at the next judge).
  - There is no story 5 acceptance test file in `plans/stories/acceptance/` (story 5 tests are missing).

**Decisions**: By product-owner ruling these three disputed acceptance items (the missing story 5 tests, the story 2 test and the story 3 test) are sent to the tester. I did not edit any acceptance test.

**Shortcuts taken**: none.

**For later tickets**: the tester must settle the three disputed acceptance items above.
