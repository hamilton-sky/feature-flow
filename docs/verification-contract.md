# Acceptance verification contract

Quick, Test, named workflow checks and ticket checks can also report `FLOW-VERIFICATION`. Known zero-execution results are inconclusive even on exit 0. The direct route stops without a product repair in this case. An ordinary command can use its exit status when positive evidence is optional. Projects with other runners should emit structured evidence.

## Reusing a successful gate

An unattended run rechecks by default. To enable reuse on a hermetic worker, set the `gate_inputs` key of `SKYWRIGHTS_INTERNAL` to a JSON array of file paths covering every external dependency, toolchain manifest and fixture the checks can read. Relative names use the verification working directory. Use `[]` only when the checkout, command executables and environment fully describe the inputs. For mutable services, undeclared dependencies or a changing interpreter installation, leave the variable unset. A manifest is useful only if the runner independently verifies it against the installed content.

An interactive run keeps its existing reuse policy and can declare the same files. The engine compares the clean Git revision, command document, changed paths, environment digest, top-level executables and bounded ignored files. Shell pipelines, missing tools, malformed input lists, unreadable files or excessive inputs disable reuse. Files outside Git and tool binaries have a combined 64 MiB budget, with at most 128 declared paths. The engine cannot discover transitive inputs inside arbitrary project commands.

Look for `GATE-RERUN` in the private conductor log. The reason distinguishes a dirty checkout, unverified inputs, changed inputs, or a revision or command change. `GATE-SKIP-UNCHANGED` identifies actual reuse. Gate evidence never grants plan approval.

## Acceptance

For browser tests, prefer a direct count assertion after the page and triggering action are ready. A pre-build named suite may report an indented UI appearance wait immediately below a failed criterion. Recognition requires the same control type in the case title and a corroborating zero-versus-one count assertion for that type in a declared failing case. The structured product failure and all expected criterion IDs must agree. Standalone timeouts, other interruptions, incomplete output, repair runs and final verification receive no such exception.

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

### Acceptance commands that run nested checks

An acceptance wrapper can emit one `FLOW-VERIFICATION-CHILD ` JSON line for each successful child check. Capture the child's combined output and actual process exit, then serialize them as `output` and `exit`. JSON escapes newlines so lines printed by the child stay inside its record. Emit the record in place of printing the child output directly, and keep runner-specific adapters in the project. Forward harness failures as failed evidence. Preserve timeout, truncation, errors and skips in the result the wrapper reports.

For example, a child may pass a supporting check while the outer process deliberately exits 1 after asserting that a new criterion fails.

```text
FLOW-VERIFICATION-CHILD {"exit":0,"output":"Ran 1 test in 0.01s\n\nOK\n"}
FLOW-VERIFICATION {"status":"failed","failure_type":"product","executed":2,"passed":1,"failed":1,"skipped":0,"errors":0}
FLOW-ACCEPTANCE {"passed":["filters"],"failed":["export"]}
```

With child records, the outer process must emit both outer reports. Its exit code must match the phase, and its counts must match the exact criterion IDs declared in the plan. Before implementation, every ID under `Acceptance criteria:` must fail and every ID under `Acceptance existing:` must pass. At completion, all declared IDs must pass. Child outcomes do not contribute to the outer counts. A child must exit 0 and produce a supported passing summary or a consistent passing `FLOW-VERIFICATION` report. Nested child records, child criterion-ID reports, errors, skips, and conflicting summaries invalidate the run.

Existing acceptance reports without child records keep their current format and checks. Use child records only in the plan's acceptance command. Quick, Test, and other verification commands reject the child record format.

## Required test evidence for planned deliveries and Quick

`run --ci` and its alias `--non-interactive` require positive evidence by default. Set `Test evidence: required` in the commands file to enforce it in interactive runs as well. Successful Test and Quick commands must supply positive execution evidence through `FLOW-VERIFICATION`, valid TAP with executed tests, or a complete passing Node test summary. Build and lint keep their normal exit status rules. Known empty runner summaries are blocked even when this setting is absent.

Required checks reject skipped, unfinished or contradictory results. If you use pytest or unittest, have a wrapper emit `FLOW-VERIFICATION` with the observed counts and propagate the runner exit code. Python summaries are cross-checked with reported counts. A Python console summary alone does not satisfy required proof.

For test-first tickets, the engine's run of the red commit must establish a product failure. A timeout or missing dependency is inconclusive. An unclassified nonzero process exit is red unless test evidence is required; the normal gate supplies the green half. A structured failure must identify `failure_type` as `product` with at least one failed test and no harness errors. Required evidence also applies to reuse of a previous gate or test-first result.

Contradictory summaries block verification even when the command exits successfully. Every approved delivery requires a review of the complete application change from the original baseline before acceptance. Careful plans also require an Acceptance command and named Acceptance criteria.
