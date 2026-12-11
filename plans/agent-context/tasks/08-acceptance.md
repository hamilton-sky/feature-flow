# Prove the bar: acceptance tests and the whole suite

Type: task
Status: open
Blocked by: 04, 05, 06, 07
Test first: no
Level: 1
Check: none the conductor runs the acceptance command and the whole suite itself after the last ticket; this ticket only confirms them
Touches: plans/agent-context/map.md

The last ticket runs the map's bar end to end. It changes no code: if a command below fails, say which ticket's work is wrong in the Answer and set the status to `parked` instead of patching code here.

1. Run `python3 -m unittest discover -s plans/agent-context/acceptance -v` from the repo's top folder and record the last lines (`Ran N tests ... OK`).
2. Run `bash tests/run.sh` in the background (about 7 minutes) and record the last lines: it must print `0 failed`.
3. Run `git diff --stat <base>..HEAD -- tests/py/golden` (base is the commit this plan started from) and record that it prints nothing: every recording is unchanged.
4. Add one line to Decisions so far in `map.md` with the three results.

## Not in this ticket

- Fixing anything those runs find: the ticket that owns the behaviour, reopened by the conductor as a fix ticket.

## Done when

- The Answer records `OK` for the acceptance run, `0 failed` for `tests/run.sh` and an empty diff of `tests/py/golden`.
- `map.md` has the one new Decisions line.

## Reference

- map.md § The bar; spec.md § Goal and the bar

## Answer

