# Check exact Git paths in gate reuse and health

Type: task
Status: resolved
Blocked by: —
Test first: yes
Level: 3
Floor: allow flow-edit
Story: build-evidence
Builder: backend
Acceptance: python3 -m unittest discover -s plans/flow-quality/acceptance -p test_trust_changed_files.py -v
Touches: feature_flow/infra/git.py, feature_flow/conductor/gateskip.py, feature_flow/conductor/health.py, tests/py/test_gate_skip.py, tests/py/test_health.py, tests/py/test_cwd.py

Apply or adapt the two failing tests in the operator's ignored regression.patch under .feature-flow/state. Extend them with mixed ticket edits, moves and separator cases. Use synthetic bytes for characters disallowed in filenames on some hosts.

Read binary NUL-delimited names without trimming, quoting or universal newline translation. In `gateskip.plan_only`, check every path against the actual plan and acceptance directory boundaries with rename detection off. Keep existing gate digest, dirty-tree and unknown-commit safeguards. In `health.end` compare complete names, keep the audit's failure handling and scope HEAD to the same top as start. Reuse a small Git helper without changing unrelated path callers.

## Not in this ticket

- Broader Git plumbing changes. Keep the existing filtered diff contract and trust loader intact.

## Done when

- `python3 tests/shard.py only test_gate_skip.py test_health.py test_cwd.py test_layout.py` prints `OK`.
- An acceptance change mixed with metadata forces a full run. A failing run loses green status. Plan metadata alone remains reusable.
- An audit from a different working directory records the correct revision and counts only exact changed paths, including Unicode, spaces, tabs and line breaks.

```check
$ python3 tests/shard.py only test_gate_skip.py test_health.py test_cwd.py test_layout.py
exit 0
prints OK
```

## Reference

- Spec § Trust changed files. Read `feature_flow/conductor/buildchecks.py` and the existing GateSkip and HealthTests fixtures.

## Answer

The earlier build reused a pass on mixed acceptance changes and split a changed filename. The historical test checkout also linked a later implementation when it found an ignored cache inside its folder. The four new regression cases failed on the original implementation. Commit 1ffe53d uses the unfiltered Git paths for gate reuse and health, reads the audited repository's commit and limits historical checkout links to ignored roots.

The combined gate, health, proof, working directory, layout and packaging run passed 103 tests. All five acceptance cases for changed files passed.
