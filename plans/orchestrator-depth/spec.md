# orchestrator-depth — Spec

## Problem

In a self-feature almost every ticket is level 3, and a level 3 ticket is built alone today: it gets its own test-first suite, its own gate suite and a pair review, about 40 to 45 minutes a ticket (feature 3). Stories (0.55.0) were meant to share one build and one review across 3 to 5 tickets, but `stories.rest` leaves a level 3 ticket out of the story's build, so in these plans stories save nothing. The orchestrator (the session running `feature-flow drive`) also has no sanctioned way to lighten a review that keeps passing, or to add one when something looks risky. A fresh builder that resumes a story has no short account of what the earlier tickets left for it.

Three small faults ride along. `drive` gives up on a conductor call after a fixed 1800 seconds, while a self-feature `next` takes about 31 minutes, so it gives up while the step is still finishing and a recovery yes is needed. A story review or story-end full run that fails rebuilds only the one ticket it names. `repair-check` and the committed-repair check read a ticket as resolved from any `Status: done` line in its text, so a reviewer's `STATUS: done` inside its findings makes any repair of a ticket with findings be refused.

## Goal and the bar

A level 3 ticket shares its story's build, with a stricter story review instead of its own pair; the orchestrator may lighten or add review inside a fixed safety floor, every change logged and shown in the eval; each ticket leaves a handoff note a fresh builder reads; and `drive` waits as long as the gate does.

The bar: `bash tests/run.sh` prints `0 failed`, including tests that show:

- a story with a level 3 ticket is built in one `BUILD`, reviewed at `strict`, and the review prompt carries a checklist naming that ticket;
- a `depth` call that would go below the floor is refused and the log names the floor;
- with `FLOW_DEPTH_LOCK=1` a lightening is refused, adding is not;
- `eval.json` lists `depth_changes`;
- a lightened story that fails is re-tightened and logged;
- a fresh builder resumes at the first unresolved ticket with the earlier handoff notes in its prompt;
- a failing story rebuilds from the failing ticket onward;
- `drive` does not give up on a `next` that is inside the gate's timeout.

## Stories

The headings below name the acceptance test files (`test_story_<n>_<heading>.py`).

### Story 1: Level 3 tickets share the story build

**As an** orchestrator, **I want** a story with a level 3 ticket to be one build with one stricter review, **so that** a self-feature does not pay a lone build per ticket.

- [ ] A plan whose story `s1` (3 tickets) has a `Level: 3` ticket in the middle: the first `next` hands out one `BUILD` for the first ticket, `prompt` lists the other two (the level 3 one too), and the log has `STORY-BUILD s1 3`.
- [ ] The level 3 ticket gets no review of its own (no `REVIEW` line before the story's end) and no full gate of its own: only Smoke, the quick check, the floor guard, the footprint and test first run on its commits.
- [ ] A story's level is the highest level of its tickets. A story with a level 3 ticket whose commands.md depth is `light` or `lightest` is reviewed at `strict` (a pair; the log has `STORY-LEVEL3 s1 <numbers>`); one at `strict` stays `strict`.
- [ ] Each story-review prompt of such a story has a checklist: one line per level 3 ticket naming its number and why it is level 3 (for example `Review: full`, a `Sensitive:` path, `Type: convert`, a declared `Level: 3`).
- [ ] A level 3 ticket outside any story (in a plan with stories) is still built alone with its own reviews. A plan with no `Story:` line runs as before.

### Story 2: A fresh builder resumes from the handoff notes

**As an** orchestrator, **I want** each ticket to leave a short note for the next one, **so that** a new builder session can pick a story up in the middle.

- [ ] The build guide tells the builder to end each ticket's `## Answer` with one line `Handoff: <what is done; what the next ticket needs to know>`.
- [ ] When a story's first tickets are resolved and the rest open, the next `BUILD` starts at the first open ticket and its prompt holds the `Handoff:` line of every resolved ticket of the story, in order, under the story's name.
- [ ] A resolved ticket without a `Handoff:` line is listed as `no handoff note`, not skipped and not an error.

### Story 3: A failing story rebuilds from the failing ticket

**As an** orchestrator, **I want** a failed story review or story-end full run to reopen only the failing ticket and what follows it, **so that** the work before it is not built again.

- [ ] A story review that fails with a finding naming ticket 02 of a 3 ticket story reopens 02 and 03 (both `Status: open`, the findings in 02, a one-line note in 03); 01 stays resolved. The next `BUILD` starts at 02 and its prompt lists 03.
- [ ] A story-end full Test run that fails at ticket 02's last commit does the same. A failure at the last ticket reopens only that ticket.
- [ ] A reopened story ticket is not built alone (the story's tickets are built in one build again), and the round limit (`FLOW_MAX_REVIEW_ROUNDS`) counts the failure once, not once per reopened ticket.

### Story 4: The orchestrator changes depth inside the floor

**As an** orchestrator, **I want** to add, remove or lighten a story's review blocks with a reason, **so that** a block that keeps passing costs less and a risky story costs more, without the run ever going below its safety floor.

- [ ] `python3 scripts/flow-trust.py <feature> depth <story> lighten <reason...>` moves a story one step down `strict` -> `light` -> `lightest`; `depth <story> remove second-reviewer <reason...>` is `strict` -> `light`, `remove reviewer-commands` is `light` -> `lightest`, and `add <block> <reason...>` goes back up. Each prints one `DEPTH <story> <from>-><to> <reason>` line, and the story's review runs at the new depth.
- [ ] A change that would go below the safety floor is refused (exit 1, a `DEPTH-REFUSED` line, nothing changes), and the refusal line and the log name the floor it would break. The floor: `smoke`, `quick-check`, `floor-guard`, `footprint`, `full-test` (at each story's end), `acceptance`, `final-review`; a story with a level 3 ticket never goes below `light`; a story planned `none` takes no change.
- [ ] With `FLOW_DEPTH_LOCK=1` a lightening (`lighten`, `remove`) is refused naming `FLOW_DEPTH_LOCK`; `add` still works.
- [ ] A reason is required (one line); an unknown story, block or action is a usage error.
- [ ] `feature-flow drive <feature> --depth "<story> <action> ... <reason>"` makes the same call before its loop starts (repeatable), prints its line and carries on.

### Story 5: A failing lightened story is tightened again

**As a** maintainer, **I want** any failure to put a lightened story back to its planned depth, and the eval to show what the orchestrator did, **so that** lightening is cheap to try and visible afterwards.

- [ ] After a story at `strict` was lightened, any of these puts it back to `strict` and logs `DEPTH <story> <from>-><to> re-tighten: <source>`: its quick check failing, its story-end full run failing, its story review failing, the acceptance run failing (every lightened story).
- [ ] `eval.json` has `depth_changes` (a list of `{story, from, to, reason}`, in log order, re-tightens included), `depth_retightens` and `level3_stories` (stories reviewed with a level 3 ticket) in its `totals`; the eval's text summary line shows them.
- [ ] A run with no depth change has an empty `depth_changes` and zeros, and its other totals are unchanged.

### Story 6: Drive waits for a step inside the gate timeout

**As a** user, **I want** `drive` to wait as long as the conductor's own checks may take, **so that** a long `next` does not end in a false stop.

- [ ] `feature-flow drive <feature> --print-timeout` prints `CALL-TIMEOUT <seconds>`, the per-call timeout, and exits 0 without a call: `5700` by default (`(3 x 30 + 5)` minutes = 95), `2100` with `FLOW_GATE_TIMEOUT=10`, and `5700` with `FLOW_GATE_TIMEOUT=0` (no limit; 30 is used for the sum). The same number is `drive.call_timeout(environ)`. A `next` slower than the old 1800 seconds but inside that number does not wake `drive` with `stop`.
- [ ] `PROGRESS` lines still come every `FLOW_PROGRESS` seconds (180 by default; `0` off).
- [ ] The skill tells the orchestrator to relay the latest `PROGRESS` line to the user at least every 3 minutes for the whole run.

### Story 7: A repair of a ticket with review findings is accepted

**As a** user, **I want** a plan repair of a ticket whose findings hold a `STATUS: done` line to be checked like any other, **so that** repair is not refused for a reviewer's reply.

- [ ] `repair-check` and the committed-repair check treat a ticket as resolved only by its own `Status:` header line (the first `Status:` line in its first 20 lines), so a `## Review findings` section with `STATUS: done` in it does not make an open ticket count as resolved (and so does not refuse the repair).
- [ ] A ticket that is resolved by its header is still refused when the repair changes it.

## Scope

In: the six conductor behaviours above, the `depth` command and `drive --depth`, the eval counts, the small repair fix, docs, both skills (Claude and the Codex adapter; the `.agents` copy refreshed from a fresh install), the release note, version 0.56.0.

Not in scope: going below the safety floor; changing what the floor guard, the acceptance tests or the final review check; parallel lanes for stories (lanes stay refused with stories); changing Block Flow (`flow.json`) or its `add-check` command; a `depth` change to a story under review or already passed.

## Happy path

1. A 3 ticket story has a level 3 ticket → `next` hands out one `BUILD` → the builder commits each ticket with a `Handoff:` line → each ticket gets Smoke, quick check, floor guard, footprint and test first.
2. The story is complete → the full Test runs once → one strict pair reviews the story, with the level 3 checklist.
3. The orchestrator sees the story's pair passing and runs `depth <story> lighten <reason>` for the next story → `DEPTH` is logged → that story gets one reviewer.
4. A check fails in a lightened story → the story is put back to its planned depth, logged, and rebuilt from the failing ticket onward.

## Edge cases

| Trigger | Expected behaviour | Handled in ticket |
|---|---|---|
| Level 3 ticket is the only open ticket left of its story | Built alone, but its review is the story's, deferred, not its own pair | 01 |
| Level 3 comes from the diff (a `Sensitive:` path), seen only after the build | The story is still reviewed at `strict`, the ticket is named in the checklist | 01 |
| `depth` on a story with a review under way or already passed | Refused: the change would do nothing | 04 |
| Two depth changes on one story | Each logged; `from` is the depth in force, re-tighten goes to the planned depth | 04, 05 |
| A story is lightened, then the ticket fails its quick check | Back to planned depth, logged, ticket rebuilt | 05 |
| A story review names a ticket that is not in the story | The last ticket of the story and what follows it (just it) is reopened, as today | 03 |
| `FLOW_GATE_TIMEOUT=0` | drive's timeout uses 30 | 06 |

## Design

```
  planned depth (commands.md) --+
  declared / measured level 3 --+--> stories.effective_depth ----> story review (pair | one | diff only)
  depth command (state) --------+        ^  floor: level 3 -> >= light      + checklist of level 3 tickets
                                          |
  any fail (quick, full run, review, acceptance) --> depth.retighten --> planned depth, DEPTH logged

  next --> BUILD (story: all open tickets, level 3 included, + handoff notes of resolved ones)
       --> per ticket: Smoke, Quick, floor guard, footprint, test first
       --> story complete: full Test once --> story review
           fail at ticket N --> N and every later ticket of the story reopened
```

Parts that change: `feature_flow/conductor/stories.py` (`rest`, `notes`, `begin_review`, `failed`), `feature_flow/conductor/schedulers/batch.py` (`story_for`, `batch_note`, `judge_batch`), `feature_flow/conductor/phases/build.py` and `policy/review.py` (a story's level 3 ticket defers its review), `feature_flow/conductor/checkpoint.py` (`reopen`), a new `feature_flow/conductor/depth.py` (the state, the floor, the lock, the log), `feature_flow/cli.py` (the `depth` command), `feature_flow/commands/drive.py` (`call_timeout`, `--depth`, `--print-timeout`), `feature_flow/commands/eval_counts.py` and `evaluate.py` (the counts), `feature_flow/conductor/repair.py` (`resolved_changed`).

State: a run key `story_depth` in the run state beside `stories_closed`, `name=depth` pairs for the depths the orchestrator set. It is not a lane key (stories refuse lanes), so `RUN_KEYS` needs no entry.

Log events (column 3 of `.feature-flow/state/flow-<feature>.log`): `DEPTH <story> <from>-><to> <reason>` for every change, re-tighten included (its reason starts `re-tighten:`); `DEPTH-REFUSED <story> <from>-><to> floor <name>: <reason>` for a refusal; `STORY-LEVEL3 <story> <numbers>` once per story reviewed with a level 3 ticket.

No `flow.json` is written: the plan needs no extra block, and `depth` is a conductor command, not a Block Flow step.

### Decisions

- **Where the orchestrator's "check blocks" live** — options: A, the story's review depth ladder (`strict` pair, `light` one reviewer, `lightest` diff only) with named blocks `second-reviewer` and `reviewer-commands`; B, Block Flow `flow.json` steps through `add-check`/`propose`. Chosen: A. Why: Block Flow needs an approved flow and the user's yes for every change, which the brief's "orchestrator may, inside a floor" excludes; the ladder is what a story's `Story <name>:` depth already is. B is rejected.
- **How a level 3 story is reviewed** — options: A, raise the story to at least `strict` with a checklist (the brief); B, keep each level 3 ticket's own pair. Chosen: A (the brief, and B is the cost the feature removes).
- **Level 3 ticket alone in a story** — options: A, its review is the story's (deferred, as a level 2 ticket's); B, its own pair as today. Chosen: A, so the story's review rule has no hole when a builder stopped early and the level 3 ticket is the last open one.
- **Rebuilding from the failing ticket** — options: A, reopen the named ticket and every later ticket of the story; B, reopen only the named ticket, as today. Chosen: A: a later ticket was built on the failing one and was reviewed with it; rebuilding it in the same build is what "from the failing ticket onward" says. B is rejected.
- **Depth state and floor** — options: A, a state key read by `begin_review` and `depth.py` holds the floor; B, rewrite `commands.md`. Chosen: A: `commands.md` is frozen and the planned depth is what a re-tighten goes back to.
- **Log line** — the brief names both `DEPTH-CHANGE <story> <from> <to> <reason>` and `DEPTH <story> <from>-><to> <reason>`. Chosen: one event `DEPTH`, the second form, because it is the one called stable; a second name for the same change would be counted twice.
- **Depth of the two build stories** — `strict` for both: they edit the review gate, the floor and the conductor's own scheduling, which the planner guide puts under `strict`.
- **drive's timeout** — options: A, `(3 x FLOW_GATE_TIMEOUT + 5)` minutes (test first, the gate and the Done when checks may each run the whole timeout, 5 minutes for git and the rest); B, no limit. Chosen: A: drive still gives up on a hung call. The skill's recovery yes stays for a call past it.
- **`drive` entry for `depth`** — a `--depth "<args>"` option that makes the call before the loop. A running drive is not interrupted: the orchestrator stops it (or waits for a WAKE), runs `--depth` with the next start, so the TRUST chain is never forked.

## Interfaces

- `python3 scripts/flow-trust.py <feature> depth <story> lighten <reason...>`; `depth <story> add|remove <block> <reason...>`. Blocks: `second-reviewer`, `reviewer-commands` (changeable); `smoke`, `quick-check`, `floor-guard`, `footprint`, `full-test`, `acceptance`, `final-review` (floor, always refused). Prints `DEPTH ...` and exits 0, or prints `DEPTH-REFUSED ...` and exits 1, or `STOP <usage>`. `depth` is a conductor command: `feature_flow/cli.py` `COMMANDS`, `WANTS`, `RUNNER_ONLY`, `USAGE`, and the copy in `feature_flow/plan/lint.py` `CONDUCTOR_COMMANDS`.
- `feature-flow drive <feature> [--launcher NAME] [--depth "<args>"]... [--print-timeout]`.
- `FLOW_DEPTH_LOCK=1`; `FLOW_GATE_TIMEOUT` (existing) now also sets drive's call timeout; `FLOW_PROGRESS` (existing, 180).
- `feature_flow.conductor.depth` (new): `planned(c, story)`, `effective(c, story)`, `change(c, story, action, block, reason)`, `retighten(c, story, source)`, `floor_refusal(...)`. Names are for the builder to settle; tests go through the CLI.
- `stories.notes(ws, part)` carries the level 3 checklist; `stories.rest` no longer leaves a level 3 ticket out.
- `eval.json` `totals`: `depth_changes` (list), `depth_retightens`, `level3_stories`.
- A ticket's `## Answer` ends with `Handoff: <text>`.

## Migration and compatibility

A plan without `Story:` lines runs as in 0.55.0. A plan with stories and no level 3 ticket builds and reviews as before. A run with no `depth` call has the planned depths. The state key `story_depth` is new and absent in an old run's state, which reads as no change. `drive` without `--depth` and with the default `FLOW_GATE_TIMEOUT` waits 95 minutes per call instead of 30. Goldens in `tests/py/golden` do not change (no story in them); if one does, the ticket that changed it re-records it and says so.

## Risks

- A level 3 ticket inside a shared build loses its own pair review. Mitigation: the story is reviewed at `strict` with a checklist naming it, and the floor guard, footprint and test first still run on its own commits.
- The floor is the safety of the whole feature: a hole lets the orchestrator remove a check the user relied on. Mitigation: ticket 04 is level 3, the floor names are a closed set checked in one function, and tests try each floor name and the lock.
- `workspace.py` (367 lines) and `facade.py` (299, limit 300) have no room; new logic goes in `depth.py` and `stories.py`, and `test_conductor_package.py` (400 lines per module) stays green.
- Drive's longer timeout hides a hung conductor for 95 minutes. Mitigation: `PROGRESS` lines still come every 3 minutes and the skill relays them.
- Reopening later tickets rebuilds work. Mitigation: only for a failure that names a ticket, and the story's builder has the handoff notes.
