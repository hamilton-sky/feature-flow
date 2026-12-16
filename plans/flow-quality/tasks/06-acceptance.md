# Run the end-to-end bar and record the evidence

Type: task
Status: open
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
