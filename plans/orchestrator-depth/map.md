# Map: orchestrator-depth

## Destination

A story takes the highest level of its tickets, and a level 3 ticket stays in its story's shared build, reviewed by a stricter story review that carries a checklist naming it. Each ticket leaves a `Handoff:` note, so a fresh builder resumes at the first unresolved ticket. A failing story rebuilds from the failing ticket onward. The orchestrator can add, remove or lighten a story's review blocks with the `depth` command (and `drive --depth`) inside a safety floor; every change is logged as `DEPTH`, shown in the eval as `depth_changes`, and any failure puts the story back to its planned depth. `drive` waits `3 x FLOW_GATE_TIMEOUT + 5` minutes per call. `repair-check` reads a ticket's own `Status:` line. Version 0.56.0.

**The bar.** Ticket 08 runs `bash tests/run.sh`, which prints `0 failed`, with the tests of the spec's stories 1 to 7 among them.

## How to work this

- See what is ready: `python3 scripts/flow-status.py orchestrator-depth`. Take the lowest numbered READY ticket.
- Claim: set `Status: claimed` in the ticket and save before starting.
- Resolve: write the result under `## Answer`, set `Status: resolved`, then add one line to Decisions so far below.
- See the graph: `python3 scripts/flow-status.py orchestrator-depth --mermaid`.
- Commands live in `commands.md` (frozen). Lessons live in `learnings.md` (append only).
- Status lives only in the ticket files. This map never repeats it.

## Decisions so far

- Outside facts relied on: `subprocess.run(timeout=...)` kills the child and re-raises `TimeoutExpired` (docs: https://docs.python.org/library/subprocess.html), and a grandchild holding the stdout pipe can block after the kill (https://bugs.python.org/issue31935); `drive.call` already kills the process and calls `communicate()` itself, so ticket 06 only changes the number. The floor pattern (a fixed floor, doubt selects everything, every decision carries its reason, a repository variable forces full) matches current practice (https://docs.openclaw.ai/ci/adaptive-testing); re-tightening after a failure is this project's own rule, with no outside source. No source was searched for handoff notes.
- The code facts the plan rests on, read from the repo: `stories.rest` and `batch.judge_batch` are the two places a level 3 ticket is kept out of a story; `Build.judge` and `policy.review.after_checks` give a level 3 ticket its own full gate and pair; `stories.begin_review` sets `story_review`; `stories.failed` and `checkpoint.reopen` reopen the failing ticket; `repair.resolved_changed` reads `Status:` with a multiline regex over the whole text (the repair fault); `drive.CALL_TIMEOUT = 1800`; `FLOW_GATE_TIMEOUT` defaults to 30 (`settings.py`); `stories_closed` is a plain run-state key, so a new `story_depth` key needs no `RUN_KEYS` entry (lane keys only).

## Open questions

- None that block the build. Two readings of the brief are decided in spec.md, Decisions (the `DEPTH` log line, and the review ladder as the "check blocks"); the user may overrule either.
01 — a story's level 3 tickets stay in its build (recorded in run-state key `story_level3`, `storylevel.py`); a story with one is reviewed at `strict` (not `none`) with a checklist line per ticket and logs `STORY-LEVEL3`; `after_checks(story=True)` defers level 3; two acceptance tests of story 1 look flawed (see ticket 01 Answer).
02 — a story builder's prompt lists each resolved ticket's `Handoff:` line (`stories.handoff_text`, also for a story ticket built alone via `build.py`); `tickets.status_of_text` is the one Status rule (`repair.resolved_changed` uses it, so findings text no longer counts as resolved).
03 — `checkpoint.reopen` (shared by the story review and the story-end run) reopens the failing ticket plus every later resolved ticket of its story via `stories.reopen_after` (a `Rebuild` section each, one commit, one round); a story ticket is not added to `no_batch`.
02 — reopened after ticket 01's acceptance failure; no code change, check block passes again
03 — a reopened story ticket keeps its test-first pass: buildchecks.kept logs TESTFIRST-KEPT when the run log has its TESTFIRST-PASS and its test commit is before the new base.
04 — `depth` command (`conductor/depth.py`): ladder strict/light/lightest, floor in `depth.floor`, state key `story_depth`, `stories.begin_review` reads `depth.effective`; the reason minimum is 2 characters because the acceptance tests use `r1`.
05 — `depth.retighten*` puts a failing story back to its planned depth (calls in stories.failed, checkpoint.run, batch.judge_batch, schedulers/end.py); eval totals `depth_changes`, `depth_retightens`, `level3_stories`; `Build.judge`'s send-back of a story ticket built alone is not covered.
06 — `drive.call_timeout(environ)` = (3 x gate minutes + 5) x 60 s (`--print-timeout`); `drive --depth "<args>"` makes one `depth` call each before the loop, a refusal does not end the run.
05 — rebuild: a footprint or other non-gate batch failure no longer re-tightens a lightened story
05 — round 3: level 3 story depth honoured down to light (PO ruling); Build.judge quick-check re-tighten; `re-tighten:` reason refused
06 — skill's drive line tells the orchestrator to relay the latest PROGRESS line at least every 3 minutes (story 6 acceptance); installed copies still need refreshing (07).
07 — docs, both skills (`depth` + when to use it), installed copies refreshed, release note and version 0.56.0.
08 — bar 467 passed, 0 failed; acceptance Ran 48 tests, 2 known TEST WRONG failures recorded (the tester then changed them as ruled; the final acceptance run is 48/48 OK)
