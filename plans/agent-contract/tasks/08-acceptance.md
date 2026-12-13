# Prove the bar: the whole suite and the acceptance tests

Type: task
Status: resolved
Blocked by: 01, 02, 03, 04, 05, 06, 07
Test first: no
Level: 1
Check: none the conductor's gate runs the whole Test command after this ticket and the conductor runs the acceptance tests itself once every ticket is resolved; this ticket only records them
Touches: plans/agent-contract/map.md

The last ticket runs the map's bar end to end and records what it printed. It changes no code. Like every ticket, it ends resolved, whatever the commands print. The conductor runs the acceptance tests itself once every ticket is resolved, and turns a failure into a fix ticket where the product owner rules on a disputed test. A failure here is recorded, with its owning ticket named, and the ticket still resolves.

1. Run `bash tests/run.sh` in the background (several minutes) and record its last line, which should read `<N> passed, 0 failed`.
2. Run `python3 -m unittest discover -s plans/agent-contract/acceptance -v` from the repo's top folder and record its last lines.
3. Run `git diff --stat <base>..HEAD -- tests/py/golden` (base is the commit this plan started from) and record which recordings changed. Only tickets 02 and 03 should have changed them.
4. Add one line to Decisions so far in `map.md` with the three results.

## Not in this ticket

- Fixing anything those runs find. That belongs to the conductor's acceptance fix ticket, written once every ticket is resolved, not to this ticket and not to a reopened one.

## Done when

- The Answer records the last line of `bash tests/run.sh`, the last lines of the acceptance run and the list of changed recordings, whatever they are, and names the owning ticket of any failure.
- `map.md` has the one new Decisions line, holding the three results.
- The ticket's Status is `resolved`.

## Reference

- map.md § The bar; spec.md § Goal and the bar

## Answer

- **Built**: nothing changed but `map.md` (one Decisions line) and this ticket.
- **Proof**:
  - `bash tests/run.sh` (exit 0), last line: `467 passed, 0 failed`.
  - `python3 -m unittest discover -s plans/agent-contract/acceptance -v`, last lines: `Ran 81 tests in 123.070s` / `FAILED (failures=2)`. The two failures are both in `test_story_3_a_reviewer_is_told_the_gate_result.GateNote`: `test_a_commit_after_the_gate_makes_the_note_say_it_did_not_pass_at_this_commit` and `test_a_feature_review_after_lane_merges_says_it_did_not_pass_at_this_commit` (the second ends `AssertionError: 2 != 0` from `acc_support.next`). Owning ticket: 03. These are the two disputed tests the po already ruled are the tester's to fix (learnings 03).
  - `git diff --stat 40ae146~1..HEAD -- tests/py/golden`: 12 recordings changed (test_acceptance, test_agent, test_agent_budget, test_ask_in_a_lane, test_failing_feature_review, test_fast, test_fast_batch, test_fast_lanes, test_lanes, test_lanes_acceptance, test_relay, test_serial), 303 insertions, 17 deletions. `git log 40ae146..HEAD -- tests/py/golden` shows only the commits of tickets 02 and 03.
- **Decisions**: base for the golden diff is the plan commit 40ae146 (its parent was used for the diff).
- **Shortcuts taken**: none.
- **For later tickets**: none. The two acceptance failures go to the conductor's acceptance fix ticket.
