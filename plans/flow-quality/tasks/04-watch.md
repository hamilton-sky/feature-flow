# Show the same activity on the graph and verify both views

Type: task
Status: resolved
Blocked by: 03
Test first: yes
Level: 3
Floor: allow flow-edit
Story: build-evidence
Builder: frontend
Acceptance: python3 -m unittest discover -s plans/flow-quality/acceptance -p test_understand_the_build.py -v
Touches: feature_flow/pages/view.py, scripts/flow-view.html, tests/py/test_view.py, tests/viewer-logic.test.js, tests/dashboard-browser.test.js, tests/dashboard_fixture.py

Use the shared activity projection from ticket 03 in view.build_json and the watch loop. Keep the escaped self-contained JSON, details, Git history and existing CLI options. When ticket closure precedes final review or recorded verification, continue refreshing. Preserve the immediate exit of completed legacy plans. Show clear inspection guidance on stale or missing evidence.

Add a compact responsive summary to the graph using text nodes. Switch it between current activity in showNow and historical context in seek. Preserve controls, keyboard use and reduced motion. Extend the Python fixtures and marked pure JS tests. Add a new offline Playwright test using temporary fixtures of both pages, including the live guided Build tab. Block external network, exercise the controls, check hostile content, and inspect actual screenshots at 390×844 and 1280×900. Record visual findings in the Answer. Do not commit screenshots.

## Not in this ticket

- Changes to the shared evidence contract or the guided rendering belong in ticket 03.

## Done when

- `python3 tests/shard.py only test_view.py test_layout.py` prints `OK`, including a bounded watch case for final review and tests for missing, stale and unsafe content.
- `node tests/viewer-logic.test.js scripts/flow-view.html` prints `ok` and exits zero, including replay and Now.
- `node --test tests/dashboard-browser.test.js` exits zero with both views tested in Chromium.
- On desktop and phone the main activity appears without scrolling. Details, controls and navigation remain usable. Historical frames never present current work as past evidence.

```check
$ python3 tests/shard.py only test_view.py test_layout.py
exit 0
prints OK
$ node tests/viewer-logic.test.js scripts/flow-view.html
exit 0
prints ok
$ node --test tests/dashboard-browser.test.js
exit 0
needs Node 24, Forkboard's Playwright and installed Chromium
```

## Reference

- Spec § Understand the build and UI. See `packages/forkboard/tests/browser/page.test.js` for the browser harness. Make the installed browser modules available through NODE_PATH.

## Answer

Commit f643ce3 uses the same saved evidence on the graph, highlights the ticket that needs attention and keeps watching through pending checks and final review. Replay hides the present summary. Now restores it.

The 10 Build and graph acceptance tests and 19 viewer logic checks passed. The browser test inspected a two-lane handoff at 390 × 844 and 1280 × 900. Inspection of this branch's stopped run showed the failed review instead of treating a closed ticket as a successful review.
