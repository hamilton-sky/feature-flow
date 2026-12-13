# Tell every reviewer whether the gate passed at the reviewed commit

Type: task
Status: open
Blocked by: 02
Test first: yes
Level: 2
Floor: allow flow-edit
Builder: backend
Acceptance: python3 -m unittest discover -s plans/agent-contract/acceptance -p "test_story_3_*.py" -v
Touches: feature_flow/conductor/buildchecks.py, feature_flow/conductor/schedulers/batch.py, feature_flow/conductor/phases/review.py, feature_flow/conductor/phases/final.py, tests/py/test_gate_note.py, tests/py/test_buildchecks.py, tests/py/golden/

Fix bug B (spec.md, Problem and Story 3). The gate passes the whole Test command, but no note tells the reviewer, so a reviewer fails a "Test command passes" bullet whose gate passed at the same HEAD. This happens to `Check: none` tickets and to ordinary ones.

- `buildchecks.Gate.run`: record in the run state what passed (whole Test or Quick) and at which commit. Clear the record on a failure. The batch gate in `feature_flow/conductor/schedulers/batch.py` (where it calls `checks.gate` before the per-ticket loop) records the same.
- `buildchecks.gate_note(c, sha)`: the one sentence in spec.md, Interfaces "Gate note". It claims a pass only when the record says the whole Test command passed at exactly `sha`.
- `Review.prompt` in `feature_flow/conductor/phases/review.py` adds `gate_note(ws, ws.get("review_sha"))` to the notes of every pass (both parts of a pair). `Final.prompt` in `feature_flow/conductor/phases/final.py` adds it for the review's `review_sha`.
- The note's words must match the rule the review guides already have (`guides/review.md`, `guides/review-single.md`): "If the conductor's notes say a check already passed (its gate, ...), write `MET (conductor)`".
- Re-record the golden runs with `python3 tests/py/test_golden.py --record`. The recording diff must show only the new note (and a new state key, if the record adds one).
- Tests in `tests/py/test_gate_note.py` (new), driving sessions as `tests/py/test_review_pass.py` does:
  - an acceptance-fix ticket with `Check: none` (as `feature_flow/conductor/schedulers/end.py` writes it), whose REVIEW prompt holds the passed note with `MET (conductor)`;
  - an ordinary ticket with a check block, holding the same note;
  - a pair review, with the note in both parts;
  - a commit landing between the gate and the review, giving the not-passed note;
  - `Gate: batch` or a Quick gate, giving the not-passed note for a ticket review;
  - the gate off, giving the off note;
  - the feature review, holding the note for its HEAD.

## Not in this ticket

- The `## Do and don't` section's `MET (conductor)` line: ticket 02.
- Rewording the review guides: they already match. Any wording change belongs to the roles and guides ticket.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_gate_note.py"` prints `OK`.
- The golden runs pass against the new recordings, and the review and checkpoint tests pass (the checks below print `OK`).
- Conductor modules stay under 400 lines (`test_conductor_package.py` prints `OK`).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_gate_note.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_golden*.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_review_pass.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_small_review.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
```

## Reference

- spec.md § Problem (bug B), Story 3, Interfaces (gate note), Decisions (where the gate result reaches the reviewer), Edge cases
- `feature_flow/conductor/buildchecks.py` (`Gate`, `DoneWhen`), `feature_flow/conductor/policy/review.py` (read-only), `feature_flow/conductor/schedulers/end.py` (`acceptance_ticket`, read-only), `feature_flow/conductor/checkpoint.py` (read-only: it runs `Gate(quick=False)`)

## Answer
