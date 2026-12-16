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

**Built**

`benchmarks/paired.py` runs the matrix and validates the report. `benchmarks/provider.py` wraps each CLI in a temporary directory. `benchmarks/fixtures/labels.json` and `ranges.json` define the tasks. `tests/py/test_launch.py` covers offline execution. Start commit `52006d7`, failing test commit `9ca73aa`.

**Proof**

- `python3 tests/shard.py only test_launch.py` first failed with `ModuleNotFoundError: No module named 'benchmarks'` at the test commit. The completed runner passed all 24 tests with `OK`, including clean repos, restricted roles, forwarded replies, timeout and handoff outcomes, independent scoring and aggregation.
- `python3 benchmarks/paired.py --dry-run` exited zero with eight distinct trials. The four labels entries share digest prefix `e107299a` and the four ranges entries share `4677148a`. `python3 -m unittest discover -s plans/flow-quality/acceptance -p test_compare_paired_runs.py -v` ran two offline tests, both OK.
- Four named `test_launch.PairedRuns` tests for offline and CI refusal, report validation, receipt redaction and wrapper forwarding passed under `PYTHONPATH=tests/py python3 -m unittest -v`. Fake executables saw no calls without opt-in, in CI or with existing output. Missing, repeated, malformed and mismatched results were rejected. Secret strings stayed out of receipts. `ruff check .` printed `All checks passed!`.

**Decisions**

Run serially, direct first for labels and Flow first for ranges. Each session has a 900-second ceiling, with Flow's review inside the timer. A clean committed solution and added tests must pass the public checks before six hidden behaviors are scored independently, each with a two-second timeout. Incomplete trials have zero behaviors evaluated. Count a drive request for human input as one intervention and track observed permission denials separately. Unknown usage remains unknown for the call and makes a mixed total partial.

**Shortcuts taken**

Paid trials require POSIX for process group cleanup. Windows would need equivalent process-tree control. Hidden checks run in isolated Python processes with fresh working directories and a minimal environment. This comparison is for the fixed synthetic exercises and does not provide OS containment for hostile programs.

**Review fixes**

Round 1, test first. Replaying `python3 tests/shard.py only tests/py/test_launch.py` in an archive of `9ca73aa` with the verifier's ignored-file links passed all 21 tests because the link for `benchmarks/__pycache__/` exposed the current benchmark code. Removing just that link produced exit 1 with `ModuleNotFoundError: No module named 'benchmarks'`. The offline CLI test recreated the cache even with bytecode disabled in the parent. Its isolated subprocess now sets `PYTHONDONTWRITEBYTECODE=1` too. After the operator relocated the generated cache, Quick passed all 24 current tests, left no ignored files under benchmarks and failed at the original test commit as expected. The two offline acceptance tests, four targeted checks, eight-cell dry run and Ruff also passed. No change to the verifier or history was needed.

**For later tickets**

Only the operator runs `python3 benchmarks/paired.py --run --output .feature-flow/state/benchmark-results.json` outside CI with a new output file and installed Feature Flow 0.65.0. No paid trials ran in this build. For ticket 05, paste the printed table as a standalone Markdown block. Regenerate it offline with `python3 -c 'import json; from benchmarks.paired import table; print(table(json.load(open(".feature-flow/state/benchmark-results.json"))))'`. Verify with `python3 benchmarks/paired.py --check-report .feature-flow/state/benchmark-results.json`.

Handoff: The runner and offline checks are ready. Ticket 05 needs the operator's actual eight attempts before publishing the table.

## Review findings (round 1, test first)

the test-only commit(s) 9ca73aa490: the Quick command passes without the production change (or timed out after 30 minutes), so it does not show a failing test before the code. Write a test that fails without the production change. If the test and the code are in one commit (or the test commit sits on top of code that is already there), recover: revert that commit, commit the test files alone, then restore the production files in a later commit (git checkout <the old commit> -- <paths>). Do not rewrite history.

## Review findings (round 2, pair review)

QUALITY
1. blocker benchmarks/paired.py:82–117, 179–182, 232–240: Generated Python runs with the operator’s filesystem and network access. The temporary directory, interpreter flags and file-size limit do not confine it. Drive also inherits provider credentials for its checks. Run generated code in an OS-enforced sandbox, scope credentials to provider processes and fail closed when isolation is unavailable. (no rule)
2. major benchmarks/paired.py:211–222, 278–300: The verifier accepted a completed Flow trial whose only reviewer timed out before the builder ran. It also accepted public-failed with zero calls and mixed Claude models. Require successful build and subsequent review for post-build outcomes, validate call order and enforce consistent known models. (no rule)
3. major benchmarks/paired.py:179–182: With the public test passing and every candidate test skipped, deliverable returned completed. Require at least one candidate test to run successfully and verify the runner finished. (no rule)
4. major benchmarks/provider.py:128–130 and benchmarks/paired.py:246–248: Interrupting the initial receipt write leaves malformed JSON. A simulated timeout then raised JSONDecodeError and aborted the matrix. Publish the placeholder atomically and handle missing or malformed receipts as incomplete measurements. (no rule)
5. major benchmarks/paired.py:341–345: The checker accepted duplicate trials and tokens keys and a report whose only matching table was inside an HTML comment. Reject duplicate JSON keys and require a visible Markdown table. (no rule)
6. major benchmarks/paired.py:72–78, 292: Changing a hidden expected answer without changing the case count left the original report valid. Bind results to a digest of the scoring fixtures as well as the public starter. (no rule)

Probed CLI modes and paths, CI flags, PATH, HOME, temporary directories, credentials, Git and session settings, provider arguments, prompts, role and model selection, reply files, stdout, stderr, usage, denials, exit codes, timeouts, receipt files, Git scope, generated Python, public and hidden fixtures, tool versions, trial identity, calls, timing, interventions, scores and report text. No paid sessions launched.

STATUS: fail
EVIDENCE: python3 tests/shard.py only test_launch.py printed 24 tests OK. python3 benchmarks/paired.py --dry-run printed eight entries with fixture_digest. python3 -m unittest discover -s plans/flow-quality/acceptance -p test_compare_paired_runs.py -v printed 2 tests OK. python3 -B - with synthetic inputs printed “timed-out reviewer then builder accepted”, “all candidate tests skipped completed”, “Interrupted receipt JSONDecodeError”, “duplicate trials field accepted”, “table inside comment accepted” and “changed hidden answers accepted”. git status --short printed nothing.
REVIEW: FAIL

SPEC
- Offline coverage: MET (conductor) - `python3 tests/shard.py only test_launch.py` exited 0 and printed `OK`.
- Dry run: MET (conductor) - `python3 benchmarks/paired.py --dry-run` exited 0 and printed `fixture_digest`. The matrix contains eight entries.
- Opt-in, report validation and sanitization: NOT MET - `benchmarks/paired.py:295–300` accepts `public-failed` with zero calls, although `trial()` only runs public tests after a successful launch. It also accepts a completed Flow trial whose only builder timed out. Require successful calls for the relevant roles before accepting these outcomes and add regression tests for both cases. (no rule)
- scope: OK
- test first: OK - `9ca73aa490` added tests importing both benchmark modules before either existed. The conductor observed Quick fail.

STATUS: fail
EVIDENCE: `python3 -B -` exercised `paired.table()` and `paired.check()` with eight synthetic trials and printed `report matches | claude | direct | 1 labels | public-failed | 1.000 | 0/0 | unknown | 0/0 | 0 | 0 |` and `report matches | claude | flow | 2 labels | completed | 1.000 | 2/2 | 20 | 0/6 | 0 | 0 |` for the invalid cases.
REVIEW: FAIL
