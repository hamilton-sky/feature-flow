# Prove the bar: acceptance tests and the whole suite

Type: task
Status: resolved
Blocked by: 04, 05, 06, 07
Test first: no
Level: 1
Check: none the conductor runs the acceptance command and the whole suite itself after the last ticket; this ticket only confirms them
Touches: plans/agent-context/map.md

The last ticket runs the map's bar end to end. It changes no code: if a command below fails, record its last lines in the Answer, name the ticket whose work it points to, and still resolve the ticket, because the conductor runs the acceptance tests itself once every ticket is resolved and turns a failure into a fix ticket, where the product owner rules on a disputed test.

1. Run `python3 -m unittest discover -s plans/agent-context/acceptance -v` from the repo's top folder and record the last lines (`Ran N tests ... OK`).
2. Run `bash tests/run.sh` in the background (about 7 minutes) and record the last lines: it must print `0 failed`.
3. Run `git diff --stat <base>..HEAD -- tests/py/golden` (base is the commit this plan started from) and record that it prints nothing: every recording is unchanged.
4. Add one line to Decisions so far in `map.md` with the three results.

## Not in this ticket

- Fixing anything those runs find: that belongs to the conductor's acceptance fix ticket, written once every ticket is resolved (not to this ticket, and not to a reopened ticket).

## Done when

- The Answer records the last lines of the acceptance run, of `bash tests/run.sh` and of the `tests/py/golden` diff, whatever they are, and names the owning ticket of any failure.
- `map.md` has the one new Decisions line, holding the three results.

## Reference

- map.md § The bar; spec.md § Goal and the bar

## Answer

- **Built**: nothing (no code changed).
- **Proof**:
  - `python3 -m unittest discover -s plans/agent-context/acceptance -v`: exit 1. Last lines: `Ran 52 tests in 132.296s` then `FAILED (failures=3)`. NOT OK. The three failures are subtests (step='scout', 'consult', 'review') of `test_story_4_a_context_change_mid_run_needs_the_yes ... test_an_appended_step_with_a_context_is_looser_where_it_would_be_stricter`. Each ends in an AssertionError: `'stricter'` is in the first set but not the second, with `{'class': 'looser', 'changes': [{'step': 'extra-review', 'change': 'added', 'class': 'stricter', 'why': 'step extra-review appends a review of every ticket'}, {'step': 'extra-review', 'change': 'context', 'class': 'looser', ...}]}`. The overall class is looser, but the `added` entry is classed stricter and the test wants every entry looser.
  - `bash tests/run.sh`: exit 0. Last line `467 passed, 0 failed`. OK.
  - `git diff --stat 428941c^..HEAD -- tests/py/golden` (428941c is the first commit of this plan): prints nothing, exit 0. OK.
- **Decisions**: resolved as the ticket says, since a failing command is recorded and does not park the ticket. The failure points to ticket 02 (`feature_flow/plan/block_ratchet.py`): an appended step with a context gets an `added` entry classed stricter next to the looser `context` entry. The conductor's acceptance fix ticket, with the product owner ruling on the disputed test, owns it.
- **Shortcuts taken**: none.
- **For later tickets**: none beyond the failure above.
