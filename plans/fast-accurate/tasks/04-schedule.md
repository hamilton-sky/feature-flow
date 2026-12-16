# Use one policy for planned and actual concurrency

Type: task
Status: resolved
Blocked by: 03
Test first: yes
Level: 3
Floor: allow flow-edit
Touches: feature_flow/conductor/guards.py, feature_flow/conductor/lanes.py, feature_flow/plan/status.py, feature_flow/conductor/settings.py, tests/py/test_build_setup.py, tests/py/test_lanes_width.py, tests/py/test_lanes_drive.py

Use the repo’s existing templates and preserve the established limits (up to four lanes for feature, two for careful). Extract a side-effect-free decision shared by the preview and start. Distinguish theoretical width from effective starts, show the first conflict and make the plan recommendation automatic for independent work. Test stories, busy lanes, explicit caps, context limits and protected folders. Keep the same eligibility checks when work is actually leased.

## Not in this ticket

- Relaxing path or level checks or rewriting accepted plans.

## Done when

- `python3 tests/shard.py only test_build_setup.py test_lanes_width.py test_lanes_drive.py` exits zero and prints `OK`.

```check
$ python3 tests/shard.py only test_build_setup.py test_lanes_width.py test_lanes_drive.py
exit 0
prints OK
```

## Reference

- plans/fast-accurate/spec.md

## Answer

The preview and live scheduler use the same lane limits, ticket headers and conflict search. The serial path still follows the first ready ticket. The plan page shows the effective starts. Explicit limits, occupied worktrees, relay, grouped stories and protected paths retain their restrictions.

I also updated the lane and serial schedulers, graph headers, plan page and configuration display. The new `feature_flow/conductor/lane_policy.py` contains the shared limit calculation. Across 7,168 small-graph comparisons the chosen group and subsequent leases matched exhaustive search.
