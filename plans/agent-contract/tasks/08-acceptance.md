# Prove the bar: the whole suite and the acceptance tests

Type: task
Status: open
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
