# Stories — Spec

## Problem

A run of feature-flow pays for its checks once per ticket. Feature 2 (thin-orchestrator) cost 537 active minutes for 7 tickets: 17 full-suite runs of about 10 minutes each, 7 test-first checks of about 9.5 minutes each (each ran the whole suite), and a pair review per ticket. Every ticket was forced to level 3 because the feature edits feature-flow itself (`Floor: allow flow-edit`), so each paid a test-first full suite, a gate full suite and a pair review before the next ticket could start. After a tester change at the end, the conductor ran the full suite three times back to back (about 30 minutes) on a tree that had not changed.

The people affected are whoever runs a plan of several small tickets: most of the wall clock goes to checks that prove the same thing again.

## Goal and the bar

The plan groups tickets into **stories** of 3 to 5 tickets. One builder session builds a whole story, ticket by ticket, one commit range each. After each ticket only a quick check runs: the ticket's own test files plus Smoke. The full Test command and one review run once per story, at its end, at the review depth the plan sets for that story. The gate also stops paying for work it has already proved: a full run is skipped when the tree is unchanged since the last green run. A `Floor: allow flow-edit` ticket is no longer level 3 by itself.

The bar: `bash tests/run.sh` prints `0 failed`, including tests that show:

1. a plan with two stories builds each story in one BUILD and runs the full Test command once per story;
2. a ticket that fails its quick check goes back to the builder before the story's full run;
3. a `light` story gets one reviewer and a `none` story gets no story review;
4. a second full run on an unchanged tree is skipped and logged;
5. a flow-edit ticket with no Sensitive path is not level 3;
6. a plan without stories runs as today.

## Stories

The headings below are the feature's user stories. They are not the plan's own `Story:` groups; the word is the brief's.

### Story 1: A plan groups its tickets into stories and lint checks the grouping

**As a** planner, **I want** to give each ticket a `Story:` name and each story a review depth, **so that** the plan says how its tickets are built and reviewed together.

- [ ] A plan whose tickets carry `Story: a` (three tickets numbered one after another) and whose `commands.md` has `Story a: light` passes `flow-status.py <feature> --lint` with exit 0 and no story message.
- [ ] A ticket whose `Story:` name has no `Story <name>:` line in `commands.md` fails `--lint` (exit 1); the output names the ticket number and the story.
- [ ] A depth other than `strict`, `light`, `lightest` or `none` fails `--lint`; the output names the story and the value.
- [ ] A story with fewer than 3 or more than 5 tickets fails `--lint`; the output names the story and says `3 to 5`.
- [ ] A `Story <name>:` line that no ticket uses fails `--lint`, naming the story.
- [ ] A story whose tickets are not numbered one after another, or a story ticket blocked by a ticket numbered after it, fails `--lint`, naming the ticket.
- [ ] A plan with stories and a `Gate:` line other than `Gate: off unsafe`, or with `Mode: careful` or `Mode: fix`, fails `--lint`.
- [ ] A plan with no `Story:` line gets the same `--lint` and `--check` output as before this feature.

### Story 2: One builder builds a whole story and only quick checks run between its tickets

**As a** person running a plan, **I want** one builder session per story and a cheap check after each ticket, **so that** the full suite does not run seven times for seven tickets.

- [ ] With a plan of two stories, `next` hands out one `BUILD` line for the story's first ticket; the build prompt names every ticket of the story in order; the log has `STORY-BUILD <name> <n>`.
- [ ] After the builder commits each ticket separately and resolves it, `next` runs, for each ticket on its own commits, Smoke, the ticket's quick check (log `GATE-QUICK`), the floor guard, the footprint check and test first. No `GATE-FULL` is logged before the story's last ticket is judged.
- [ ] When the story is complete, the log has exactly one `GATE-FULL` for it and each ticket's Done when checks run once. A failure names the ticket it reopens: `next` hands out a `BUILD` line for that ticket and the ticket file holds the findings.
- [ ] A ticket whose quick check fails goes back to its builder (`BUILD` for that ticket, findings in the ticket under `## Review findings`) before any `GATE-FULL` of its story.
- [ ] A plan with no `Story:` line runs as it did before.

### Story 3: The full Test and the review run once per story, at the depth the plan sets

**As a** planner, **I want** to choose how closely each story is reviewed, **so that** a risky story gets two reviewers and a plain one gets one.

- [ ] `strict`: after the full Test passes, the story's review is a pair (`REVIEW ... pair`, two prompts). `light`: one reviewer (`REVIEW` without `pair`). `lightest`: one reviewer whose prompt says to read the diff only and run no command. `none`: no story review; the next story's `BUILD` follows, and the final feature review at the end still covers the story's tickets.
- [ ] A review that fails sends the story back: `next` hands out a `BUILD` for the ticket the first blocker or major finding names (the story's last ticket when none is named), and its findings are in that ticket. The story then goes through its full Test and its review again.
- [ ] A passed story logs `STORY-DONE <name> <depth>`.
- [ ] A ticket that is level 3 (a `Sensitive:` path in its diff, `Level: 3`, `Review: full` or `Type: convert`) is built alone and keeps its own reviews.

### Story 4: A Quick command names the files a ticket changed

**As a** planner, **I want** `Quick:` to run only the test files the ticket touched, **so that** test first and the per-ticket check cost seconds, not the whole suite.

- [ ] A `Quick:` value may hold `{changed}` (every file the ticket changed outside its plan folder) or `{changed:GLOB}` (those matching GLOB). The conductor replaces it with the file names, quoted for the shell.
- [ ] When no changed file matches, Quick is skipped and the gate output says so; the gate's Build and Lint still run, and Test does not take Quick's place.
- [ ] Test first, with such a Quick, runs only the ticket's new test files at the failing-test commit, never the whole Test command; a Quick that passes there fails the check. When no changed file matches, test first runs the Test command as before.
- [ ] `python3 tests/shard.py only <test files>` runs just those files of `tests/py`.

### Story 5: The gate does not repeat a full run on an unchanged tree

**As a** person running a plan, **I want** the conductor to skip a full run it has already proved, **so that** a tester change at the end does not cost three suites on one tree.

- [ ] A full gate run at a commit with a clean tree, when the last green full run was at the same commit, with the same `commands.md` and the same changed-file set, is skipped. The log has `GATE-SKIP-UNCHANGED <12 characters of the commit>` and no `GATE-FULL` for it, and a reviewer's gate note still says the whole Test command passed at that commit.
- [ ] A new commit, a dirty tree, a different `commands.md` or a failed run in between makes the next full run happen.
- [ ] The tester's gate and the checkpoint's gate, run at one commit, are one suite, not two.

### Story 6: A flow-edit ticket is not level 3 by itself

**As a** planner of a change to feature-flow's own code, **I want** `Floor: allow flow-edit` to allow the edit without raising the level, **so that** a plan pays for level 3 only where the code is sensitive.

- [ ] A ticket with `Floor: allow flow-edit` and `Level: 2`, whose diff touches no `Sensitive:` path, stays level 2 (the log has `LEVEL-2`, not `LEVEL-3`).
- [ ] The same ticket whose diff touches a path on `commands.md`'s `Sensitive:` line is level 3.
- [ ] `Review: full` and `Type: convert` still make a ticket level 3. The flow-edit ticket still may change the flow's own code.

### Story 7: The eval counts stories, skipped full runs and quick checks

**As a** maintainer, **I want** `feature-flow eval` to count the new savings, **so that** the next field run shows what they bought.

- [ ] `eval.json`'s `totals` has `stories` (the `STORY-DONE` events), `full_runs_skipped` (the `GATE-SKIP-UNCHANGED` events) and `quick_checks` (the `GATE-QUICK` events), each a whole number, 0 for a run without them.
- [ ] The eval's text summary has one more line with the three counts when any is above 0.

## Scope

In: the `Story:` grouping, its lint and the story BUILD, quick check, full run and review depths; the Quick placeholder and test first through it; the unchanged-tree skip; the flow-edit level change; the eval counts; the planner guide, the plan reviewer, the templates, the docs, the skill, the release note and version 0.55.0; the stdlib import check in `tests/run.sh` reading real import statements only; this repo's own Quick (`python3 tests/shard.py only {changed:tests/py/test_*.py}`) as a documented example and a line in `CONTRIBUTING.md` (ticket 07; a documentation fact, not an acceptance test).

Not in scope:
- The orchestrator changing depth or lightening the flow mid-run (feature 4).
- What the floor guard, the acceptance tests and the final feature review check.
- Lanes with stories: a plan with stories runs one story at a time, and says so (Edge cases).
- A story's tickets built by `Mode: careful` or `Mode: fix`: those modes' gate runs after each ticket, which a story replaces.
- The Block Flow templates (`feature_flow/plan/block_modes.py`): a story build reuses the `build` step, the quick gate and the checkpoint steps feature and small mode already have, so no `flow.json` is written.

## Happy path

1. The planner writes `Story: <name>` in each ticket's header and `Story <name>: <depth>` in `commands.md`; `--lint` accepts the plan.
2. `next` hands out `BUILD` for a story's first ticket; its prompt lists the story's tickets in order; the builder builds and commits each, resolving each.
3. `next` judges each ticket on its own commits (Smoke, quick check, floor guard, footprint, test first) and defers its review.
4. When the story's tickets are all resolved, the conductor runs the full gate (skipped when the tree is unchanged since a green run), each ticket's Done when checks, then hands out the story review at its depth.
5. A pass logs `STORY-DONE` and the next story starts; a failure reopens the ticket it names, which is built, then the story's full run and review run again.

## Edge cases

| Trigger | Expected behaviour | Handled in ticket |
|---|---|---|
| Plan has no `Story:` line | No story code runs; every output is as before | 04, 05 |
| Story ticket is level 3 (Sensitive path, `Level: 3`, `Review: full`, convert) | Built alone, own gate and reviews; the story review covers the rest | 05 |
| Builder stops before the story's last ticket | The unbuilt tickets are built alone, one BUILD each; the story still ends once all are resolved | 05 |
| Story has one open ticket left (a reopened one) | Built as one ticket; the story end runs again | 05, 06 |
| Quick has `{changed...}` and no changed file matches | Quick skipped, Build and Lint still run; test first falls back to Test | 02 |
| Full run at a commit already proved green, clean tree | Skipped and logged | 03 |
| Tree dirty, new commit, other `commands.md` or other changed-file set | The full run happens | 03 |
| Plan has stories and `FLOW_LANES` above 1, a `Lanes:` number above 1, or `FLOW_RELAY=1` | The run stops with a message naming the setting; `Lanes: auto` takes one lane | 05 |
| Ticket outside any story in a plan with stories | Checks as in a checkpointed plan; its review waits for the end of the run | 05 |
| `none` story | Full run and Done when run at its end; the tickets stay deferred to the final feature review | 06 |
| Story review fails five times | The run stops for the user, as the checkpoint's round limit does today | 06 |

## Design

A story is a batch the plan defines, ended by a checkpoint the plan defines. Nothing here adds a new phase.

```
 plan: Story: s (tickets 3..5)         commands.md: Story s: light
        |
        v
 BatchScheduler.begin(first)  ---- story tickets ----> c.st["batch"]   (STORY-BUILD)
        |
        v   BUILD (one builder, commits each ticket)
 judge_batch (story)  per ticket, at its last commit:
        Smoke -> quick gate ({changed:GLOB}) -> floor guard -> footprint -> test first
        |  fail: ticket reopened, built alone        pass: ticket deferred
        v
 checkpoint.due(): story complete?  ---> checkpoint.run(story tickets):
        full gate (skipped when unchanged)  -> Done when of each ticket
        |  fail: culprit ticket reopened with the report
        v
 story review by depth:  strict pair | light single | lightest diff only | none (stay deferred)
        |  fail: ticket the finding names reopened       pass: STORY-DONE
        v
 next story / end of run (acceptance run, final feature review of what is still deferred)
```

What each part reuses:

- **The build.** The existing batch: `BatchScheduler.begin` sets `c.st["batch"]` to the rest of the story, `Build.prompt` adds `batch_note`, one `BUILD` line goes to one builder (so under `drive` it is one agent for the story, as a batched small build is today), and `Build.judge` hands the end of the build to `judge_batch`. A story differs from a fast-mode batch in who picks the tickets (the plan, not the `Touches:` overlap) and in the per-ticket checks.
- **The end.** The existing checkpoint (`feature_flow/conductor/checkpoint.py`): `due` fires when the story is complete rather than after N deferred tickets, `run` takes only the story's tickets, a red gate is blamed on the first ticket whose end fails it, a failed Done when check reopens its ticket. The review is the feature review phase (`Final`), scoped to the story and given a depth.
- **Quick.** `has_quick`, `Gate(quick=True)` and `TestFirst`'s Quick-first path already exist. The new part is filling the placeholder from the ticket's changed files (`feature_flow/verify/quick.py`, new) and not falling back to the whole Test.
- **The skip.** `record_gate` already records the last full pass as `gate_at`. A second record, the commit plus a digest of `commands.md` and the changed-file set, decides the skip; a clean tree is checked at the time.
- **Eval.** Log events counted by `run_summary` in `feature_flow/commands/evaluate.py`.

### Decisions

- **Where a story's depth is written** — options: A) a `Story <name>: <depth>` line in `commands.md`; B) a `Story depth:` line repeated in each ticket. Chosen: A. Why: the depth is a plan-level choice the user approves with the commands, `commands.md` is frozen by the floor guard, and B can disagree with itself across tickets.
- **How a story is built** — options: A) reuse the batch (`c.st["batch"]`, `judge_batch`); B) a new story scheduler and phase. Chosen: A. Why: the batch already hands one builder several tickets, judges each on its own commits and survives resets and repairs; B would copy it.
- **How a story ends** — options: A) reuse the checkpoint and the feature review phase, scoped to the story; B) a new story phase. Chosen: A. Why: the checkpoint already runs the gate once, blames a ticket, reopens it and reviews the combined diff.
- **How Quick names files** — options: A) a placeholder `{changed}` / `{changed:GLOB}` the plan writes; B) the conductor guesses test files by name. Chosen: A. Why: only the plan knows which files its runner can take (this repo's `tests/viewer-logic.test.js` is a test file `shard.py` cannot run); a guess fails quietly.
- **Test first with a placeholder Quick** — options: A) when Quick ran and did not fail, fail the check; B) fall back to the whole Test as today. Chosen: A when Quick ran at least once, B when it was skipped for every candidate. Why: the brief says test first runs only the new test; a fall back would cost the suite the story exists to avoid.
- **What `lightest` means** — options: A) the reviewer is told to read the diff only and run no command, while the conductor's full Test still runs at the story's end; B) no full Test either. Chosen: A. Why: the depth names how the story is reviewed ("one reviewer, diff only"); dropping the full run would remove the check that blames a ticket. The user can overrule (map.md, Open questions).
- **A failed story review** — options: A) reopen one ticket, as the checkpoint does for a red gate; B) write a fix ticket, as the final feature review does. Chosen: A. Why: the brief says the story goes back to the builder naming the ticket, and a fix ticket numbered after the last would be built after the next story.
- **Strict at a story's end** — options: A) the two reviewers side by side (quality, then spec and fit), recorded by the pair machinery the ticket review has; B) two reviews in a row. Chosen: A. Why: it is what `strict` means today, and it halves the wait.
- **Unchanged-tree skip** — options: A) a record in the run state (commit, digest, clean tree checked live); B) trust only `gate_at`'s commit. Chosen: A. Why: `gate_at` says nothing about the command, the changed-file set (which picks `Check <path>:` commands) or a dirty tree.
- **Level and flow-edit** — options: A) `declared` ignores flow-edit; B) keep a flag that lowers it for some tickets. Chosen: A. Why: the brief says only a `Sensitive:` path (or the size rules) raises it; the floor guard still reads the `Floor:` line.
- **This plan's own levels and stories** — the conductor that builds it has no stories, so every ticket gets its own review, and flow-edit raises each to level 3 there. Ticket levels are set by risk: 01 to 06 change the flow's own code (level rules, gate, test-first proof, plan parser and lint, scheduler, review skipping), so all six are 3; 07 (guides, docs, release) is 2 and 08 (run the bar) is 1. Story `cheaper-checks` (01 to 03) is `light`: three independent, unit-tested changes in separate files; every ticket is level 3 and keeps its own reviews. Story `story-builds` (04 to 07; 08 runs the bar and is in no story) is `strict`: it holds the scheduler and the review skipping.

## Interfaces

- **Ticket header:** `Story: <name>`; name is lower case letters, digits and hyphens. Read by `tickets.Graph` (`story[<ticket number>]`).
- **commands.md:** `Story <name>: strict|light|lightest|none`, one per story. Read with `tickets.commands_text_value(text, "Story <name>")`.
- **Plan lint:** `python3 scripts/flow-status.py <feature> --lint` prints each problem as one line and exits 1. Each story problem line contains `Story <name>` and, for a ticket problem, starts with the ticket number.
- **Quick placeholders:** in the `Quick:` value, `{changed}` and `{changed:GLOB}`. `feature_flow.verify.quick.fill(command, changed)` returns the command with them replaced, or `None` when one matches no existing file. GLOB follows `tickets.matches_sensitive`: `*` crosses folders.
- **Shard runner:** `python3 tests/shard.py only <path to a tests/py test file>...`.
- **Conductor lines** (`scripts/flow.py <feature> next`): `BUILD <ticket> <num> <base>` for a story's first ticket (the prompt lists the rest); `REVIEW <plan> all <base>` for a story review, with ` pair` for `strict`.
- **Log events** (`.feature-flow/state/flow-<feature>.log`, column 3): `STORY-BUILD <name> <n>`, `GATE-QUICK`, `GATE-FULL`, `GATE-SKIP-UNCHANGED <sha12>`, `STORY-FAIL <name>` (logged against the reopened ticket), `STORY-DONE <name> <depth>`.
- **Eval:** `feature-flow eval <feature>` writes `totals.stories`, `totals.full_runs_skipped` and `totals.quick_checks` to `plans/<feature>/eval.json`.

## Acceptance tests

The tester writes them from this file alone. `Acceptance:` in `commands.md` runs only `plans/stories/acceptance/`. A story's tests that need a conductor run build a throwaway repo with a plan of `Story:` tickets, the way `tests/py/test_batch_drive.py` does, and read the conductor's lines and the run log.

## Risks

- The gate skip is a correctness boundary: a skip on a tree that changed would let a red change pass. Its key is the commit, a clean tree, the `commands.md` text and the changed-file set, and every negative case has a test (ticket 03).
- A story review at `none` or `lightest` reads less. The planner guide asks for a reason per depth, and the plan reviewer checks it (ticket 07).
- `checkpointing()` turning on for a plan with stories changes which tickets defer their review. Level 3 tickets keep their own reviews, as at a checkpointed gate today.
