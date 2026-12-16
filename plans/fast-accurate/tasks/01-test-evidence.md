# Distinguish real failing proofs from a broken test run

Type: task
Status: resolved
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

The tester now distinguishes supported assertion failures from setup errors, discovery failures, timeouts and silent exits. The new `feature_flow/verify/acceptance.py` checks named outcomes before and after the build. The phase logs existing passes separately. Unrecognized runners need the named report described in `docs/commands-and-settings.md`.

The initial evidence, phase and tester run passed 79 checks. The added mixed-suite integration case verified that even exit 0 cannot hide an omitted final criterion. I changed the former silent-exit fixtures to issue real assertions in the depth, gate note, golden, phase and tester suites.
