# Faster, verifiable handoffs

## Problem

A plan may advertise two feasible tickets but start only one. Workers receive overlapping instructions. A failing test process can be mistaken for a useful test of a missing feature.

## Goal and the bar

The same plan and execution context must predict and start the same set of safe, independent tickets. Acceptance evidence must distinguish product failures from broken tests. Role handoffs must not contradict the parser. Run `python3 tests/shard.py only test_build_setup.py test_lanes_width.py test_lanes_drive.py test_tester_drive.py test_contract.py test_contract_prompts.py test_prompts.py test_own_install.py test_skills.py test_lane_replay.py test_roles_contract.py && ruff check .` and the independent Acceptance command. The project tests and checks must pass. Compare offline replays by ready ticket, actual start, saved checks and retries before claiming a speed benefit.

## Stories

### Trust the starting tests
- [ ] A broken import in the test harness cannot open the build. Report the cause. A declared missing product entry point can be valid evidence.
- [ ] A mixed suite records existing passing behavior separately and requires a relevant failing proof for each new unmet criterion. A generic shell failure is inconclusive when its meaning cannot be established.

### Choose the usable lanes
- [ ] On a fixture reproducing the original six-ticket dependency pattern with no busy lanes the preview shows three ready, two compatible and one starting. With the story split and automatic lanes the initial schedule starts 01 plus 02. An explicit limit of four still cannot start 02 and 03 together.
- [ ] Keep fixed user choices, protect shared files, preserve required reviews and show why a ticket waits.

### Give agents one unambiguous job
- [ ] A second-lane builder follows its assigned ticket even if a global query returns 01. A prior answer cannot override approved scope.
- [ ] A review question uses the same ending that the parser accepts. An evidenced check at the same revision is reused only when the exact command and relevant inputs match.

## Scope

Conductor, planner and worker instructions, preview and offline regressions. Leave the original six-ticket plan, user installations, external benchmark results and release settings unchanged.

## Happy path

Approve one plan, run independent work in the available lanes and verify the integrated tree. Return a short summary and any decisions with reasons.

## Edge cases

| Trigger | Expected behaviour |
|---|---|
| Story active, auto selected | Explain one lane |
| File collision or shared helper | Wait without lowering protection |
| Stale proof or changed inputs | Recheck |
| Reviewer needs an answer | Parse ASK and request a decision |
| Syntax or discovery error | Return to tester, never count as a feature failure |

## Interfaces

Use the existing status CLI, approved commands and ticket files, agent prompts, verdict lines and tester phase transitions. Add an explanation of effective concurrency to `python3 scripts/flow-status.py <feature> --width` while preserving its current first line. Exercise through temporary fixture repositories. The public behavior of the tester is whether the next instruction is TEST, BUILD or a reasoned stop.
