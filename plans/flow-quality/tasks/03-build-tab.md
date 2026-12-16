# Lead the guided Build tab with saved activity

Type: task
Status: resolved
Blocked by: —
Test first: yes
Level: 3
Floor: allow flow-edit
Story: build-evidence
Builder: frontend
Touches: feature_flow/pages/activity.py, feature_flow/pages/flow_plan.py, feature_flow/pages/flow_page.py, packages/forkboard/forkboard/page.py, packages/forkboard/forkboard/assets/base.css, packages/forkboard/forkboard/assets/steps.css, packages/forkboard/forkboard/assets/steps.js, packages/forkboard/forkboard/assets/live.css, tests/py/test_flow_plan.py, tests/py/test_flow_page.py, tests/py/test_block_progress.py, tests/py/test_block_views_v2.py, packages/forkboard/tests/test_page.py, packages/forkboard/tests/test_steps.py

Implement a shared read-only presentation helper in new `feature_flow/pages/activity.py` over block_progress.collect and ticket facts. Return the spec's display fields and a way for both pages to recognize unfinished evidence. Handle missing and mismatched records, legacy phases, concurrent lanes, final review, pending changes or decisions, human waits and failed or interrupted checks. Prefer present action to future queued checks. Use a narrow set of display fields. Do not expose raw state or interpret text as links, commands or markup.

Use that helper in flow_plan.build_section on accepted plans. Put the summary ahead of ticket rows, retain counts, Plan vs reality and literal Flow evidence, and avoid claiming success on unknown evidence. Scope any Forkboard changes to the stepped layout. Compact the long phone navigation so current work shows on the first screen. Preserve keyboard access, theme and motion controls, live refresh, tabs and existing approval behavior. Add tests with representative manifests and hostile text.

## Not in this ticket

- The graph integration and combined browser proof follow separately using the shared fields.

## Done when

- `python3 tests/shard.py only test_layout.py test_flow_plan.py test_flow_page.py test_block_progress.py test_block_views_v2.py` prints `OK`.
- `python3 -m unittest discover -s packages/forkboard/tests` prints `OK`.
- Build opens with Now, Why and Next for accepted plans. Waiting or failed work takes priority, lane details remain visible and stale evidence cannot report a pass. Ticket details and navigation remain accessible.

```check
$ python3 tests/shard.py only test_layout.py test_flow_plan.py test_flow_page.py test_block_progress.py test_block_views_v2.py
exit 0
prints OK
$ python3 -m unittest discover -s packages/forkboard/tests
exit 0
prints OK
```

## Reference

- Spec § Understand the build and UI. Read `feature_flow/plan/block_progress.py` and `packages/forkboard/forkboard/assets/steps.css`.

## Answer

Commit f643ce3 added the shared summary and compact Build layout. The first phone screen now shows all three fields and both active lanes. When the local server advanced from a question on 05 to review on 07, the status, table and evidence updated without clearing an unsent question. The related changes are in 4a0441a and a4a5552.

All 67 Forkboard Python tests and 22 existing Chromium cases passed. The combined dashboard browser check also passed.
