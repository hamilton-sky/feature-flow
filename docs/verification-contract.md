# Acceptance verification contract

Quick, Test, named workflow checks and ticket checks can also report `FLOW-VERIFICATION`. Known zero-execution results are inconclusive even on exit 0. The direct route stops without a product repair in this case. A successful ordinary shell command without a report or recognizable empty suite still uses its exit status. Projects with other runners should emit structured evidence.

## Acceptance

An acceptance command can emit one line beginning with `FLOW-VERIFICATION ` followed by a JSON object. This lets a runner or wrapper report results without relying on its console summary.

Before implementation, exit 1 and report the failures caused by missing product behavior.

```text
FLOW-VERIFICATION {"status":"failed","failure_type":"product","executed":8,"passed":0,"failed":8,"skipped":0,"errors":0}
```

At completion, exit 0 and report the passing checks.

```text
FLOW-VERIFICATION {"status":"passed","failure_type":null,"executed":8,"passed":8,"failed":0,"skipped":0,"errors":0}
```

All seven fields are required. Each count is a nonnegative integer. `executed` is the sum of `passed`, `failed`, and `errors`. Each accepted result must have at least one executed check, zero errors, and zero skips. Derive the counts from the checks that actually ran. Report setup, discovery, transport, or application health errors as errors. For example, an HTTP 500 that prevents a browser test from reaching its product assertion is a harness error.

For plans with `Acceptance criteria:` and `Acceptance existing:`, also emit the existing `FLOW-ACCEPTANCE ` JSON line. List each new criterion in `failed` and each existing criterion in `passed` before implementation. List all criteria in `passed` at completion. Mixed pre-build results require these named criteria.

```text
FLOW-ACCEPTANCE {"passed":["filters"],"failed":["export"]}
```

The conductor also accepts supported legacy runner summaries and the `FLOW-ACCEPTANCE: PASS` completion marker. Command status, structured reports, and recognized runner output must agree. Conflicting outcomes, a timed-out or truncated run, and recognized harness failures invalidate the evidence.
