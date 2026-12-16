# Capture the original scheduling choices in an offline replay

Type: task
Status: resolved
Blocked by: —
Test first: yes
Level: 3
Touches: benchmarks/lane_replay.py, tests/py/test_lane_replay.py

Add a read-only local replay with six synthetic tasks and the original dependency pattern. Keep level 3 and shared-folder rules. Report compatibility and starts separately for fixed one, auto with a story, auto without a story and fixed four. No timings inferred from graph width.

## Not in this ticket

- Launching paid agents, publishing results or changing the real plan.

## Done when

- `python3 tests/shard.py only test_lane_replay.py` exits zero and prints `OK`.

```check
$ python3 tests/shard.py only test_lane_replay.py
exit 0
prints OK
```

## Reference

- plans/fast-accurate/spec.md

## Answer

The read-only replay and real conductor fixtures agreed on all four sets of first assignments. See `plans/fast-accurate/learnings.md` for the results. The fixtures issue BUILD instructions in temporary repositories without launching agents. A separate test verified that 02 and 03 can start before a broad ticket that would have blocked them both.
