# Run the bar and the acceptance tests, and record the results

Type: task
Status: open
Blocked by: 07
Test first: no
Level: 1
Floor: allow flow-edit
Builder: docs
Touches: .feature-flow/state/draft/orchestrator-depth/tasks/08-run-the-bar.md

This ticket changes no file but its own Answer. It runs the proof of the bar (spec.md, Goal and the bar) once every other ticket is resolved, and records what the commands printed.

- Run `bash tests/run.sh` (about 11 minutes) and copy its last lines into the Answer.
- Run the Acceptance line of commands.md, `python3 -m unittest discover -s plans/orchestrator-depth/acceptance -v`, and copy its last lines into the Answer.
- Resolve the ticket with both results written down, whether or not they passed (a failure is reported by the conductor's own acceptance run and the final review, not fixed here).

## Not in this ticket

- Any fix to code, tests or docs: a failure is recorded, not repaired.

## Done when

- The Answer holds the last lines of `bash tests/run.sh` (with the `failed` count; it is long, so not in the check block) and of the acceptance command.
- The acceptance command ran: it prints `OK`.

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s plans/orchestrator-depth/acceptance -v
prints OK
```

## Reference

- spec.md § Goal and the bar; commands.md (`Test:`, `Acceptance:`)

## Answer
