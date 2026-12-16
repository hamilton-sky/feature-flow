# Build the opt-in paired benchmark

Type: task
Status: open
Blocked by: —
Test first: yes
Level: 3
Builder: backend
Acceptance: python3 -m unittest discover -s plans/flow-quality/acceptance -p test_compare_paired_runs.py -v
Touches: benchmarks/paired.py, benchmarks/fixtures/, benchmarks/provider.py, tests/py/test_launch.py

Add the new standalone `benchmarks/paired.py` using the spec's CLI. Keep the fixed task specs, public starters and independent hidden behavior checks small. Create clean temporary Git repos outside this project with local identity. Keep hidden cases outside the agents' workspaces, use bounded isolated checks and clean up. Use identical scope, test and commit expectations for both conditions. Do not feed the agents any other project data.

Only the operator runs paid trials. Implement opt-in execution against installed Feature Flow 0.65.0 in small mode with drive's start and exit-code options, one lane and no scouts. Preserve drive's actual prompts, hooks, tool restrictions, review and replies. Use temporary provider wrappers to collect every role's usage without changing installed code. Resolve original executables before wrapping. Exclude inherited flow/session settings. Never give unrestricted permissions. Set explicit timeouts and record incomplete trials, missing usage and intervention counts separately from hidden failures. Write only sanitized metrics, labels and outcomes. Produce and validate the report table deterministically from all eight cells.

Use the preflighted options. Codex exec uses `--json --ephemeral --ignore-user-config`, workspace-write with only the disposable Git directory added when writing, read-only for review, default model and the existing reply file for drive. Claude uses `-p --output-format json --permission-prompts none --no-session-persistence --strict-mcp-config --model sonnet` with limited tools. Keep model choice consistent across roles. Use fake executables or synthetic receipts in tests. Hand the operator the opt-in invocation in the Answer.

## Not in this ticket

- Paid sessions and publication of measurements. The operator supplies the results for the report.

## Done when

- `python3 tests/shard.py only test_launch.py` prints `OK` for offline coverage of isolation, opt-in, role arguments and replies, usage arithmetic, missing data, failure paths, independent scoring and reconciliation.
- `python3 benchmarks/paired.py --dry-run` prints JSON containing `fixture_digest` for eight paired entries without launching an agent.
- Real execution requires explicit opt-in outside CI. A missing, duplicated or invalid trial cannot produce a matched report. No raw prompts, output, credentials or private paths enter the results.

```check
$ python3 tests/shard.py only test_launch.py
exit 0
prints OK
$ python3 benchmarks/paired.py --dry-run
exit 0
prints fixture_digest
```

## Reference

- Spec § Compare paired runs, Interfaces. Read-only examples in `tests/smoke-real.sh`, `feature_flow/commands/launch.py`, `feature_flow/commands/drive.py` and `feature_flow/infra/usage.py`.

## Answer
