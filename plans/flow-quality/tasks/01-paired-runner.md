# Build the opt-in paired benchmark

Type: task
Status: resolved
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

`benchmarks/paired.py` runs the matrix and verifies measurements and the Markdown table. `benchmarks/provider.py` wraps each CLI in a temporary directory. `benchmarks/fixtures/labels.json` and `ranges.json` define the tasks. `tests/py/test_launch.py` covers offline execution. The original base was `52006d7` and the round 2 base was `f0513a0`. Failing tests landed in `9ca73aa`, `de78090` and `2573153`.

Round 3 started at `ec0a49e`. Test-only commits `4a8beb7` and `ad15beb` reproduced the findings before changes to the runner and provider adapter.

Round 4 started at `058be00`. Test-only commit `040f136` replaced the unconditional assertion in the Git index fixture. The fixture solution now normalizes its input. The runner and provider were unchanged.

Round 5 started at `34d2c18`. Test-only commits `cb862e6` and `5457a35` added regressions in `tests/py/test_launch.py` for scoring and receipt validation. The fixes are in `benchmarks/paired.py`.

**Proof**

- `python3 tests/shard.py only test_launch.py` ran 40 tests and printed `OK` under Python 3.13 and 3.15. Quick with `tests/py/test_launch.py` also passed all 40. Before the round 3 fixes Quick reported ten failures and one JSON decoding error.
- `python3 benchmarks/paired.py --dry-run` printed eight distinct cells with four matching fixture digests per task, starting `068543e5` for labels and `71ceab37` for ranges. `python3 -m unittest discover -s plans/flow-quality/acceptance -p test_compare_paired_runs.py -v` passed both offline tests.
- `python3 -B -` with synthetic measurements rejected the two timed-out role sequences, public failure without calls, mixed models, duplicate trials or tokens keys, a commented table and changed hidden answers. An interrupted receipt returned timeout. Skipped candidate tests returned public-failed. External writes and socket binding failed and drive received no API key. Two temporary fake executables completed direct label trials with 0 of 6 hidden checks failed each. Tests cover explicit opt-in, CI refusal, existing output, reply forwarding and redaction. `ruff check .` printed `All checks passed!`.
- Round 3's `python3 -B -` probes confirmed that five offline or CI modes avoided preflight. All eight synthetic snapshots matched the report. Missing, duplicate and invalid trials were rejected, and no private strings survived in the receipt. Installed 0.65.0 returned the correct ticket, counts and status for both disposable installs. The probe returned `external file created False`, `hidden edit '' incomplete` and `retained cells 1`. Both mixed-model responses reported error and duplicate usage reported unknown.
- Round 4's `python3 tests/shard.py only test_launch.py` and Quick with `tests/py/test_launch.py` each ran 40 tests and printed `OK`. The ticket's two acceptance tests passed and `ruff check .` printed `All checks passed!`. The dry run printed eight entries with matching fixture digests per task (`068543e5` and `71ceab37`). A fresh `python3 -B -` probe printed `5 offline or CI modes avoided preflight` and `8 synthetic trials matched without private strings`. Missing, duplicate and invalid trials each raised ValueError.

- Round 5's `python3 tests/shard.py only test_launch.py` and Quick with `tests/py/test_launch.py` each ran 44 tests and printed `OK`. The dry run printed eight distinct entries with the same fixture digests (`068543e5` and `71ceab37`). Both offline acceptance tests passed and Ruff printed `All checks passed!`.
- Round 5's `python3 -B -` probes printed `5 offline or CI modes avoided preflight`, `no private strings in receipt` and `operator report matches 8 trials` using a temporary Markdown table. Missing, duplicate, invalid and misclassified trials each failed validation. The original operator data stayed unchanged.

**Decisions**

Run serially, direct first for labels and Flow first for ranges. Each session has a 900-second ceiling, including Flow review. A clean committed solution and passing public and candidate tests precede six independent hidden behaviors, each bounded to two seconds. Incomplete trials have zero behaviors evaluated. Count requests for human input separately from permission denials. Missing usage makes a mixed total partial.

**Shortcuts taken**

Real trials require macOS with working sandbox-exec and locally signed-in CLIs. The Python wrapper covers the fixed check commands of these synthetic exercises. Codex supplies its own shell sandbox. No general-purpose containment of arbitrary agent actions is claimed. Other platforms would need an equivalent OS sandbox for real trials. Tests there use a local interpreter only for trusted synthetic inputs and separately verify refusal of unsupported isolation.

**Review fixes**

Round 1, test first. Replaying `python3 tests/shard.py only tests/py/test_launch.py` in an archive of `9ca73aa` with the verifier's ignored-file links passed all 21 tests because the link for `benchmarks/__pycache__/` exposed the current benchmark code. Removing just that link produced exit 1 with `ModuleNotFoundError: No module named 'benchmarks'`. The offline CLI test recreated the cache even with bytecode disabled in the parent. Its isolated subprocess now sets `PYTHONDONTWRITEBYTECODE=1` too. After the operator relocated the generated cache, Quick passed all 24 current tests, left no ignored files under benchmarks and failed at the original test commit as expected. The two offline acceptance tests, four targeted checks, eight-cell dry run and Ruff also passed. No change to the verifier or history was needed.

Round 2 addressed both reviewers' findings. The reproduction probes first showed every reported failure.

1. Drive and Claude use a temporary Python command for the supplied checks. It clears the environment and applies a deny-by-default macOS profile for runtime and fixture reads. Public validation and hidden scoring use the same profile. Preflight requires a working sandbox. API keys stay out of the environment. Drive uses a disposable home and the provider wrapper restores the login home for the CLI. A sandbox inside another macOS sandbox exited 71 in an offline probe, so Codex shell commands keep their enforced native workspace-write or read-only sandbox.
2. Completed, public-failed and check-error trials require successful calls. Flow must build successfully before review and review the latest build successfully. Known models must agree within the engine and Claude must use Sonnet.
3. A successful test from each module and a completed runner marker are required. A skipped candidate suite or early zero exit cannot pass.
4. Both placeholder and final receipts publish via atomic rename. Invalid or missing receipts prevent completion while valid calls and timeout evidence survive.
5. JSON decoding rejects duplicate keys. The report requires an exact standalone table outside fenced code with plain Markdown before it.
6. The fixture digest now binds both common inputs and hidden checks, including expected answers.

Round 3 addressed the five quality findings.

1. Flow installs into the trial's temporary home, outside the repository. The real drive prompt and Claude's approved status commands use that install. The Python wrapper routes status requests to its fixed script with isolated imports, a cleared environment and only the three read-only argument forms. The workspace copy never ran in the probe.
2. Scoring pins the commit, disables Git replacement objects, reads bounded regular blobs, verifies the public test against the fixture and compares all three files with the working tree. Both scoring stages use the same committed bytes. Tests covered hidden index edits, an oversized blob and a working file changed between scoring stages.
3. Conflicting recognized model IDs in a single response fail the call. Duplicate JSON keys prevent usage from being counted. Both providers have regression cases.
4. The runner stages and syncs each JSON snapshot in the destination directory. The first publication uses an exclusive hard link. Subsequent snapshots replace the prior file atomically. Tests proved an existing file survives a creation race and a failed second write preserves the first trial.
5. The fake executables contain the marker path directly. The tests also assert that preflight receives no calls for forbidden modes or an existing destination.

Round 4, floor guard. `python3 scripts/floor-guard.py flow-quality 01 52006d7f76cd3f20c8411f7bed975720373e333f` reproduced the trivial assertion finding. The generated candidate test now checks that two variants of Blue normalize to one lowercase label. Quick failed at `040f136` with `'public-failed' != 'completed'` because the fixture solution always returned the public example. Normalizing the supplied labels restored the clean baseline for all three index checks. The guard printed `floor guard: clean`.

Round 5 addressed both reviewers' findings.

1. Quality 1. A correct label solution went from zero to six failures when it printed the input length. The isolated scorer now redirects stdout to stderr during module loading and execution, then compares the returned value and the input after the call. Both variants printed `(0, 6)` in the probe. Mutating the input still failed all six checks.
2. Quality 2 and spec. A timeout receipt matched with 500 tokens, five denials and a concrete model. A separate 987-token timeout increased the total from 100 to 1087. Validation now accepts only the wrapper's placeholder fields for a timed-out call. Both probes returned `invalid provider calls`. The valid placeholder reported unknown usage and preserved the earlier 100 tokens as partial.
3. Spec. A direct permission failure mislabeled as a launcher error previously matched. Validation now checks the recorded outcome against the runner's exit-code rules and reported calls. The probe returned `outcome conflicts with provider calls`. A successful call can record tool denials. To classify a trial as a permission failure from denials alone, the session must have reached the deliverable check, including review for Flow.

**For later tickets**

Only the operator runs `python3 benchmarks/paired.py --run --output .feature-flow/state/benchmark-results.json` outside CI with a new output file and installed Feature Flow 0.65.0. No paid trials ran in this build. For ticket 05, paste the printed table as a standalone Markdown block. Avoid raw HTML before it. Regenerate it offline with `python3 -c 'import json; from benchmarks.paired import table; print(table(json.load(open(".feature-flow/state/benchmark-results.json"))))'`. Verify with `python3 benchmarks/paired.py --check-report .feature-flow/state/benchmark-results.json`.

Handoff: Scoring ignores diagnostic prints and report validation rejects inconsistent receipts and outcomes. Ticket 05 can use the operator's eight existing measurements in `.feature-flow/state/benchmark-results.json`, which passed offline reconciliation.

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

## Review findings (round 3, pair review)

QUALITY
1. blocker benchmarks/paired.py:128 and benchmarks/provider.py:43: The writable Claude role can run the workspace’s scripts/flow-status.py outside the sandbox. A changed script runs with the operator’s access before scope checks occur - use a trusted, immutable status entry point and confine its imports. (no rule)
2. blocker benchmarks/paired.py:202-213,341: Both checks score working files after trusting an agent-writable Git index. Index flags can hide differences from HEAD, including a changed public test - read bounded regular files from the committed tree once, verify the original public test and score that snapshot. (no rule)
3. major benchmarks/provider.py:88-119: The first recognized model hides conflicting models in one response, and duplicate usage keys silently replace earlier counts. Both produced completed report rows in synthetic probes - reject conflicting model evidence and treat ambiguous usage as unknown. (no rule)
4. major benchmarks/paired.py:487-489: An interrupted rewrite can corrupt all previously saved paid trials - publish each complete snapshot atomically while preserving the initial exclusive creation check. (no rule)
5. major tests/py/test_launch.py:214-238: The fake tools rely on MARKER, which environment() removes. An unintended preflight can exit nonzero without leaving the marker and pass the CI guard test - embed the marker path in the fakes and assert that forbidden modes never enter preflight. (no rule)

STATUS: fail
EVIDENCE: python3 tests/shard.py only test_launch.py printed 34 tests OK. python3 benchmarks/paired.py --dry-run printed eight fixture_digest entries. Read-only python3 -B probes of CLI modes, CI and provider environment, prompts, role arguments, tool permissions, JSON events, model IDs, tokens, receipts, trial fields, report rows and interrupted output showed two models reduced to one, duplicate input counts 22 and 7 recorded as 7, MARKER absent and invalid JSON after interrupted replacement. Inspected Git metadata, candidate files, fixture inputs, sandbox paths and timeouts in git diff 52006d7..912ec8f. git status --short --branch showed a clean worktree.
REVIEW: FAIL

SPEC
- Offline coverage: MET (conductor) - `python3 tests/shard.py only test_launch.py` exited 0 and printed `OK` at 912ec8f1fc97.
- Eight-entry dry run: MET (conductor) - `python3 benchmarks/paired.py --dry-run` exited 0 and printed `fixture_digest`. The passing tests verify eight entries and no agent launch.
- Opt-in, reconciliation and sanitization: MET - `python3 -B` in-memory checks confirmed five offline or CI cases never reached preflight. A valid report matched without sensitive strings. Missing, duplicate and malformed trials were rejected.
- scope: OK
- test first: OK - The new tests import the new benchmark modules and would fail without them. The conductor observed Quick fail at 9ca73aa490 before implementation.

STATUS: done
EVIDENCE: `python3 -B` printed `5 modes without opt-in or in CI never reached preflight`, `control matched, no sensitive strings` and seven rejection results. `git status --porcelain` printed nothing.
REVIEW: PASS

## Review findings (round 4, floor guard)

floor guard: the diff weakens the bar instead of meeting it
trivial-assert: tests/py/test_launch.py: "    def test_values(self): self.assertTrue(True)\n")
if a finding is intended, the ticket needs a line like: Floor: allow <category>

## Review findings (round 5, pair review)

QUALITY
1. major benchmarks/paired.py:169–175: Hidden scoring counts diagnostic stdout as a wrong answer. The same correct label normalizer went from 0/6 to 6/6 failures when it printed the input length. Redirect stdout while loading and calling the solution, as the public check does, and compare only the emitted result. (no rule)
2. major benchmarks/paired.py:378–387: Report verification accepts a timeout receipt with 500 tokens, five denials and a concrete model. The only timeout receipt the wrapper creates is an unfinished placeholder with unknown usage, zero denials and the default model. Require those fields for timeout calls so invented usage cannot enter the totals. (no rule)

Probed CLI modes and output paths, CI and inherited environment settings, provider tools and role arguments, prompts and replies, Git snapshots, fixture inputs, solution and test behavior, receipt files, role order, models, usage, denials, trial outcomes, durations, interventions, hidden counts, digests, duplicate cells and report text. No paid sessions or leftover files.

STATUS: fail
EVIDENCE: python3 tests/shard.py only test_launch.py printed Ran 40 tests and OK. python3 benchmarks/paired.py --dry-run printed eight entries with fixture_digest. python3 -B - in-memory probes printed stripped (0, 6), log_plus_stripped (6, 6), and matched for a timeout receipt contributing 500 tokens and five denials.
REVIEW: FAIL

SPEC
- Offline coverage: MET (conductor) - `python3 tests/shard.py only test_launch.py` printed `OK`.
- Eight dry-run entries: MET (conductor) - `python3 benchmarks/paired.py --dry-run` printed JSON containing `fixture_digest`. The matrix contains eight entries.
- Opt-in, validation and sanitization: NOT MET - `benchmarks/paired.py:378–417` accepts a direct `launcher` trial whose only receipt says `permission`, which `outcome()` cannot produce. It also counts 987 tokens from a `timeout` receipt even though `benchmarks/provider.py:143` always records timeout usage as missing. Both invalid trials matched their reports. (no rule)
- scope: OK
- test first: OK - `9ca73aa490` added tests that import the then-missing benchmark modules. The conductor observed Quick fail before implementation.

STATUS: fail
EVIDENCE: `python3 -B -c` with eight in-memory trials calling `paired.table()` and `paired.check()` printed `MATCHED | claude | direct | 1 labels | launcher | 900.000 | 1/1 | 987 | 0/0 | 1 | 0 |` and `MATCHED | claude | direct | 1 labels | timeout | 900.000 | 1/1 | 987 | 0/0 | 0 | 0 |`. The timeout increased the token total from 100 to 1087.
REVIEW: FAIL

**Direct follow-up after the review limit**

The self-hosted 0.65.0 run stopped on the last pair review. The operator chose direct completion on this branch. Commit c6691a0 addressed the remaining findings. Git inspection uses separate metadata, NUL-delimited paths preserve leading whitespace, and the Codex parser processes LF-delimited events even after a malformed record. All 46 launcher tests passed. This is a direct fix, with no new conductor verdict.

The operator ran all eight attempts once with the runner from feb99e0. The sanitized measurements are in `benchmarks/results-0.65.0.json` and the analysis is in `docs/paired-benchmark.md`. All ten provider calls supplied usage. Five attempts reached hidden scoring.
