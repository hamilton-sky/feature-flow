# Run the end-to-end bar and record the evidence

Type: task
Status: resolved
Blocked by: 01, 02, 03, 04, 05
Test first: no
Level: 1

Run the bar in map.md from the repository root and record the observed output, dashboard inspection, README ordering and benchmark reconciliation in the Answer. Record failures accurately and set Status: resolved even if a command fails. The conductor handles acceptance tests separately.

## Not in this ticket

- Fixes and reruns of paid sessions are outside this verification ticket.

## Done when

- `python3 tests/shard.py only test_gate_skip.py test_health.py test_cwd.py test_layout.py test_conductor_package.py test_flow_plan.py test_flow_page.py test_block_progress.py test_block_views_v2.py test_view.py test_modes.py test_release_and_links.py test_launch.py && node tests/viewer-logic.test.js scripts/flow-view.html && ruff check .` prints `All checks passed!`.
- `python3 -m unittest discover -s packages/forkboard/tests` prints `OK`.
- `python3 benchmarks/paired.py --dry-run` prints `fixture_digest`.
- `python3 benchmarks/paired.py --check-report .feature-flow/state/benchmark-results.json` prints `report matches`.
- `node --test tests/dashboard-browser.test.js` exits zero. Record the desktop and phone inspection alongside the README and results review.

```check
$ python3 tests/shard.py only test_gate_skip.py test_health.py test_cwd.py test_layout.py test_conductor_package.py test_flow_plan.py test_flow_page.py test_block_progress.py test_block_views_v2.py test_view.py test_modes.py test_release_and_links.py test_launch.py && node tests/viewer-logic.test.js scripts/flow-view.html && ruff check .
exit 0
prints All checks passed!
$ python3 -m unittest discover -s packages/forkboard/tests
exit 0
prints OK
$ python3 benchmarks/paired.py --dry-run
exit 0
prints fixture_digest
$ python3 benchmarks/paired.py --check-report .feature-flow/state/benchmark-results.json
exit 0
prints report matches
needs operator-supplied sanitized results
$ node --test tests/dashboard-browser.test.js
exit 0
needs Node 24, Forkboard Playwright and installed Chromium
```

## Reference

- Map § Destination and spec § Goal and the bar.

## Answer

The operator finished this ticket directly after the conductor stopped on 01. The exact command in map.md ended with `flow-quality checks passed`. It ran 183 targeted Python tests, 19 viewer checks, Ruff, 67 Forkboard tests, the offline eight-cell dry run, the report comparison and the Chromium dashboard test. The separate acceptance command ran all 20 tests and printed `OK`. All 22 existing Forkboard browser tests and 465 shell checks passed.

The mobile and desktop checks show Now, Why and Next before the ticket details. The graph centers the ticket waiting for an answer, replay hides current status, and an unsent question survived a real server transition to a pair review. README Quick start and Modes precede advanced options. Both the original ignored measurement file and the checked-in JSON match the table. No paid trials were repeated.

All 10 groups of the offline Python suite passed. The first run passed nine groups. On this Mac, Git and Claude were installed in the same directory, so a test that requires Git without Claude failed its setup check. All 186 tests in that group passed with the same Git executable linked from a separate directory on PATH. No test was modified to obtain this result.
