# Build evidence and the cost of a run

## Problem

A plan edit currently masks a change to an acceptance test when the gate considers reusing a pass. Code health can split a single filename into pieces and record a different repository's HEAD. Operators also have to piece together build activity from a graph and long evidence sections. New readers encounter routing details before seeing a first run, and lack paired data for judging the extra work.

## Goal and the bar

Use Feature Flow 0.65.0 on itself. Make both reports accurate, give both live views a readable answer to what, why and next, and let readers compare measured outcomes on two small Python tasks. The single command in map.md must end with `flow-quality checks passed`, including the targeted offline tests, viewer logic, Ruff, Forkboard, Chromium and report reconciliation. Inspect desktop and phone renders and use real measurements for the report. The conductor separately runs acceptance.

## Stories

### Compare paired runs

As an operator I want a reproducible comparison that spends nothing until I explicitly opt in.

- [ ] An offline dry run shows exactly eight distinct trials. Each task uses the same starting files, task text and scope across two engines and two conditions. The scoring checks remain outside each disposable Git repository.
- [ ] Running without the paid opt-in or requesting a dry run never starts a provider. Offline tests can reproduce the matrix and exercise usage, failures and hidden scoring with synthetic data.
- [ ] A real run measures wall seconds through the end of each direct session or small-mode drive including review. It reports all provider calls, usage coverage, failed hidden behaviors, interventions and completions, including permission errors and timeouts.

### Trust changed files

As an operator I want the gate and the audit to use exact paths.

- [ ] After a full pass, a commit changing an acceptance file plus the map or a ticket reruns the gate. A now-failing check clears the pass. Metadata-only edits retain reuse. Moving an acceptance file into or out of that directory also invalidates the pass.
- [ ] The final audit attributes a finding to the whole changed filename, including spaces, Unicode and separator characters, excludes substring matches and records the audited repository's HEAD even from another working directory.

### Understand the build

As an operator I want to see which work is underway, what caused it and who acts next before opening the details.

- [ ] On an accepted plan the Build tab and graph show the same prominent current activity, reason and next action. They distinguish a builder, reviewer or final review, a human question, an outstanding decision or change, an active or failed check and completed work. Include ticket number and title when available and identify each active lane. Human attention or failure stays visible alongside routine activity.
- [ ] Missing evidence gives a clear fallback using only available ticket facts. A legacy phase is labeled as recorded or unverified as appropriate. An invalid or stale manifest prompts inspection and cannot supply a success claim. A closed ticket count cannot hide outstanding verification.
- [ ] Watch refreshes through recorded active work after all tickets close, then writes a non-refreshing page on completion. Resolved legacy plans without a recorded run keep their existing watch exit. Replay shows historical ticket state without attributing today's activity to earlier frames. Now restores the live summary.
- [ ] The main status is visible without scrolling on a representative accepted plan at 390×844 and 1280×900. Navigation, keyboard access, reduced motion, ticket details, literal Flow evidence and replay controls remain usable. Hostile evidence stays inert. No raw session, owner, prompt, command output or trust data enters the summary.

### Read the evidence

As a reader I want the basic workflow first and an honest account of what the extra steps cost.

- [ ] README.md presents Quick start and Modes before advanced templates, specialty selection, versions 2 and 3, routing and agent context. Advanced links remain discoverable.
- [ ] A linked report gives reproduction steps, exact conditions, measurements grouped by engine and condition, and the limitations of two tasks. It discloses incomplete runs and unknown totals, separates observed behavior failures from launcher errors, and makes no claims of statistical significance.

## Scope

Only the two regressions, both views, the README and reproducible benchmark with its local report. Keep production dependencies, conductor scheduling, trust loader, public Block Flow schemas, versions, CI and user research unchanged. No external publication. Only the operator may start real benchmark sessions.

## Design

```
Git names ──► full gate reuse / health scope
saved evidence ──► block_progress.collect ──► summary
                                             ├─ Build
                                             └─ graph Now
invalid record ──► inspection advice, no inferred success

two tasks × two providers × two conditions
    └─► fresh repositories ──► hidden checks ──► report
```

### Decisions

- Choose one binary NUL-delimited path reader over independent text splitting or a second excluded diff. An unfiltered comparison preserves acceptance paths, including both sides of moves. Keep other diff consumers' semantics intact.
- Choose one presentation helper over separate status rules in JavaScript and Python. Project the validated snapshot already used by Build. Reject raw log scraping because it could leak secrets or report old events as active. Future pending checks do not displace a real current handoff. Distinguish a saved phase from proof that a process is alive.
- Use a compact top section and responsive navigation over a new dashboard route. Users retain the controls and detailed evidence they already know.
- Use external benchmark-only CLI adapters over changes to the shipping launchers. This keeps the comparison on the installed 0.65.0 and captures Codex JSONL even though drive normally uses a reply file. Preserve reviewer restrictions and return formats. Give both conditions identical synthetic project inputs and a fixed approved task. Only the Flow condition uses its approved execution plan. Exclude installation, planning, fixture setup and final hidden scoring from the timer.
- Measure two representative standard-library tasks with fixed examples and behavioral edge cases. Reject rerunning failures until success because that would hide interruptions. Alternate which condition runs first across tasks. Report the order and any overlap. Use the same CLI default for Codex throughout and Sonnet throughout Claude, including role calls. Record the resolved model when disclosed, otherwise say default.
- The build-evidence story is strict because it covers a gate, the flow's own code and rendering untrusted input. Keep the runner independently reviewable before the real trials start. Combine README changes with the final report so links work immediately.

## Interfaces

- `python3 benchmarks/paired.py --dry-run` prints one JSON document with `trials`, each with `engine` (claude or codex), `condition` (direct or flow), `task` and `fixture_digest` for the common inputs. No arguments may show usage or the same dry run. Only `--run --output FILE` opts into paid work, outside CI. The operator places its sanitized output at `.feature-flow/state/benchmark-results.json`. `--check-report FILE` checks the recorded eight cells and aggregates against `docs/paired-benchmark.md`, prints `report matches` on success and exits nonzero for invalid data or a mismatch. Test acceptance offline through dry run, the no-opt-in behavior and published docs. Real execution and reconciliation are operator proof.
- For Codex sum `input_tokens + output_tokens` for each completed turn. For Claude sum `input_tokens + cache_creation_input_tokens + cache_read_input_tokens + output_tokens` once per result. Sum across calls and roles. Never add cached Codex input or nested details twice. Missing usage means unknown or explicitly partial. Defects count failed independent hidden behaviors out of those evaluated.
- `feature_flow.conductor.buildchecks.Gate(quick=False).run(c)` returns a failure source and clears `c.st["gate_green"]` on failure. `health.start(c)`, `health.end(c)` and `health.read(c.state_file.parent, c.feature)` expose the report's `new`, `elsewhere` and `head` fields. Use real temporary Git histories and the existing GateSkip and HealthTests fixtures with fake audit results.
- `python3 -m feature_flow brainstorm-page f --out FILE` renders the accepted Build panel. The local `--serve DIR --port 0` uses the same document. `python3 scripts/flow-view.py f --no-open --out FILE [--watch]` embeds an additive `activity` object under `#flow-data`. Both views present the labels **Now**, **Why**, **Next**. The graph object has corresponding string keys `now`, `why`, `next` and a `lanes` list of display strings. Use fixture plans and saved manifest examples in test_block_progress.py and test_block_views_v2.py. Bound watch tests with a timeout.
- README.md links to the new report with an absolute GitHub URL. No test or acceptance command requires credentials, paid execution or a network.

## UI

Same hierarchy on both surfaces. Copy is illustrative. The guided tab retains the ticket table and Flow evidence below this section. The graph retains its canvas and playback toolbar.

### Active lanes

```
┌────────────────────────────────────────────┐
│ Now   Building 02 · Export rows            │
│ Why   The builder has ticket 02.           │
│ Next  Review the change after checks.      │
│ Lane 1   02 Export rows · building         │
│ Lane 2   03 Retry · review                 │
└────────────────────────────────────────────┘
```

### Attention

```
┌────────────────────────────────────────────┐
│ Now   Your answer is needed · 03 Retry     │
│ Why   A question is open on lane 2.        │
│ Next  Answer the question in ticket 03.    │
└────────────────────────────────────────────┘
```

### Failed check

```
┌────────────────────────────────────────────┐
│ Now   Compatibility check failed           │
│ Why   Export compatibility · exit 1        │
│ Next  Inspect the check details.           │
└────────────────────────────────────────────┘
```

### Final review

```
┌────────────────────────────────────────────┐
│ Now   Final review                         │
│ Why   All 4 tickets are closed.            │
│ Next  Await the review verdict.            │
└────────────────────────────────────────────┘
```

### Missing or stale

```
┌────────────────────────────────────────────┐
│ Now   Run status unavailable               │
│ Why   The saved record could not be read.  │
│ Next  Check the saved state.               │
└────────────────────────────────────────────┘
```

### Complete

```
┌────────────────────────────────────────────┐
│ Now   Feature complete                     │
│ Why   The run recorded completion.         │
│ Next  Read the results below.              │
└────────────────────────────────────────────┘
```

### Replay

```
┌────────────────────────────────────────────┐
│ Replay   02 Export rows resolved           │
│ [ Pause ]     [ Step ]          [ Now ]    │
└────────────────────────────────────────────┘
```
