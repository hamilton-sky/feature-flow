# Distinguish real failing proofs from a broken test run

Type: task
Status: open
Blocked by: —
Test first: yes
Level: 3
Floor: allow flow-edit
Touches: feature_flow/conductor/phases/test.py, feature_flow/conductor/schedulers/end.py, feature_flow/verify/checks.py, tests/py/test_tester_drive.py

Reproduce broken import, assertion, mixed results and discovery failure in temporary repos. Return inconclusive evidence to the tester. Document support for structured results and the generic runner fallback. Preserve the final check, ownership and retry limits.

## Not in this ticket

- Changing the review prompt or disabling the full gate.

## Done when

- `python3 tests/shard.py only test_tester_drive.py` exits zero and prints `OK`.

```check
$ python3 tests/shard.py only test_tester_drive.py
exit 0
prints OK
```

## Reference

- plans/fast-accurate/spec.md

## Answer
