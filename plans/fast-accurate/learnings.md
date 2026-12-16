# Learnings for fast-accurate

## What starts

The offline fixture uses three ready tickets, two of which share a protected source folder. The other three tickets have dependencies. The table compares `python3 benchmarks/lane_replay.py` with the conductor’s first BUILD instructions from temporary repositories in `tests/py/test_lane_replay.py`.

| Plan | Ready | Compatible | Predicted starts | Observed starts |
|---|---:|---:|---|---|
| One lane, story active | 3 | 2 | 01 | 01 |
| Auto, story active | 3 | 2 | 01 | 01 |
| Auto, independent tickets | 3 | 2 | 01, 02 | 01, 02 |
| Four lanes, independent tickets | 3 | 2 | 01, 02 | 01, 02 |

The story alone forces a serial build. Explicitly requesting four lanes still leaves ticket 03 waiting for 02. In a separate fixture, a broad ticket touching two independent areas would previously have occupied the only useful lane. The conductor now starts 02 and 03 first. An exhaustive test checks all 1,024 five-ticket conflict graphs with and without one active lease, across 7,168 capacity choices.

## What the workers read

Character counts from `feature_flow.conductor.prompts` on 0.66.0 (`19658af`) and this branch. Both runs used the same CSV feature, ticket 02, a 40-character revision, default guides, no optional context and `FLOW_CODEINTEL=off`.

| Worker | Before | After |
|---|---:|---:|
| Planner | 28,276 | 27,198 |
| Plan reviewer | 8,237 | 8,102 |
| Tester | 8,606 | 8,616 |
| Builder | 19,001 | 17,314 |
| Retry builder | 21,593 | 19,906 |
| Spec review | 11,641 | 9,709 |
| Single review | 13,174 | 11,261 |
| Quality review | 11,189 | 9,497 |
| Feature review | 8,055 | 7,184 |
| **Total** | **129,772** | **118,787** |

The nine samples include alternatives. A run does not send them all. This measures text length only. No live models ran, so elapsed time to verified completion, billed tokens, defects, review rounds and human interventions remain unmeasured.
