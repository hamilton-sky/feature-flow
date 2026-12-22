# Releases

What each version added, newest first. The [README](../README.md) and the [docs](README.md) describe how each part works today. Versions with a tag are on [PyPI](https://pypi.org/project/feature-flow-cli/) as `feature-flow-cli`; the others were merged to `main` and first published in the next tagged version.

Upgrade between features, not in the middle of a run (see [Upgrading](install.md#upgrading)).

## 0.78.0 — Fixes from the 0.76.0 review

- **No false completion.** A suite that exits 0 with no passing test (only expected failures, or only skips and expected failures, in unittest or pytest) is "no checks executed", so an interactive run blocks instead of completing. `run --ci` already required test evidence and is unchanged.
- **A plan repair that changes approved inputs waits for the person.** Widening a ticket's `Touches:` (or any other change to approved inputs) is no longer left in the checkout: it is saved as `.skywrights/state/repair-<feature>.patch`, the plan stays as approved, and the run stops with exit 10. A plain `--resume` still runs the approved plan. To accept it, apply and commit the patch, then approve it with `--amend`.
- **`--amend` can revise open tickets** that are not built yet, as the re-plan guide asks, and the accepted repair of the ticket a run stopped on. Built tickets, checks and spec still need a new plan. The preview lists them as `revised_tickets`.
- **A fresh approval of a partly done plan builds the open tickets.** Tickets the reviewed plan already shows resolved are earlier work (`done_before` in the obligations); a ticket resolved by hand after approval still stops the run.
- **Plugin-only setups find their runner.** With no repo install and no `install --user`, the run uses the runner the CLI ships, as the engine build does.
- **The reviewer may run the plan's own checks.** Its Claude allowlist takes `Test:` and `Quick:` from the plan's `commands.md` when there is one, as the gate does.
- **Cancelling a run ends its agent.** SIGTERM, SIGHUP or Ctrl-Break ends the builder or check the run started, the run reports exit 12, and it can be resumed at once.
- **The repair guard sees whole files**, so removing a check or changing an expected `exit 0` far down a long check block is refused.
- Docs: `careful` runs a reviewer pair per story (every 3 tickets without stories), not per ticket.

## 0.77.0 — A smaller test suite

- Tests only, plus two always-empty eval fields. Drop two unattended-run tests that repeat the stop-policy runs (a CI question stops with exit 10; repair is off by default), and the stop-policy run that repeats the PO's unattended answer. The story round-limit test seeds the rounds it used to play (about 50 s less). Rename the checkpoint test that still said "fast profile" and "standard". Remove the lane helpers left in the golden harness.
- `eval.json` totals no longer carry `lanes` and `rebuilds_by_lane`: lanes are gone, so they were always false and empty.

## 0.76.0 — Renamed to Skywrights

- Feature Flow is now Skywrights by Sky Studio. **Breaking:** the PyPI distribution is `skywrights` (was `feature-flow-cli`), the command is `skywrights` (the `feature-flow` and `feature-flow-cli` commands are gone), the Python package is `skywrights`, the Claude Code skill is `/skywrights`, the state folder is `.skywrights/` (user install `~/.skywrights`), `FEATURE_FLOW_HOME` is `SKYWRIGHTS_HOME`, and `flow-trust.py` is re-pinned. Entries below are history and keep the old names. See [the rename](rename-skywrights.md) and `skywrights migrate`.

## 0.75.11 — Distinguish missing controls from runner interruptions

- Teach testers to verify readiness and assert observed UI counts. Recognize corroborated appearance assertions in named pre-build acceptance reports while preserving interruption checks for commands and final verification.

## 0.75.10 — Correct source links before final plan review

- Allow one opt-in citation correction after the regular revision when only check 10 fails. Preserve the rejected plan privately and require a complete independent review before human approval. See [supervised planning](planning-contract.md).

## 0.75.9 — Preserve planner introductions

- Accept a brief explanatory introduction before one terminal JSON fence in Claude planner replies. Preserve the introduction in the findings and reject conflicting controls, multiple payloads and invalid fields.

## 0.75.8 — Check drafts and reconcile review findings

- Validate planning evidence before approval. A fixed ticket budget can include the full project bar in the final implementation ticket while the tester owns acceptance.
- Add [browser draft checks and numbered reviews](planning-contract.md) for supervised pilots. Preserve findings across one bounded revision, reject incomplete or conflicting decisions and recheck the approved receipt.

## 0.75.7 — Keep ticket review and resolution consistent

- Recognize a positive scope result followed by a period and evidence. Explicit violations still block review.
- Distinguish a clearly attributed advisory failure for an open dependent from an unmet check on this ticket. Whole-delivery acceptance remains mandatory.
- Reopen rejected tickets when the check or review budget runs out. Exclude the blocked ticket from retrospective completion counts.

## 0.75.6 — Repair draft grouping before review

- Accept punctuation after the declared grouping when a reason follows. The choice must still match the ticket graph.
- Share one optional revision across grouping, story structure, hidden proof and negative plan review. Save the original evidence, validate the revised draft and require fresh review and approval.

## 0.75.5 — Keep review decisions with their findings

- Parse valid engineering records interleaved with findings before the terminal status in a named Claude text reply. Retain their order and the original response in configured private diagnostics. A negative review still requires revision and a fresh independent review.
- Require planners and reviewers to specify executable test-first proof on the test-only commit, exact file checks and unambiguous mutation targets in disposable copies.

## 0.75.4 — Supervised ticket status recovery

- Tell builders which completion status applies to the assignment. A standalone ticket marked submitted gets a recorded explanation and one bounded correction when eligible. Managed agent runs pause first for inspection. Repeated submissions stop.
- Expose the mismatch in the event log, JSON outcome and Retro. Keep test and review gates in force on the corrected revision.
- Ask acceptance authors to check native control behavior before asserting incidental focus changes.

## 0.75.3 — Preserve long informational explanations

- When an informational reason exceeds 400 characters, keep the original explanation in the role reply and use a sentence ending within the limit for the short notice. The same single-correction budget applies. Decisions and authorization requests are unchanged.

## 0.75.2 — Bounded response correction

- Correct one redundant Claude field or terminal verdict before full validation. Private diagnostics retain the original reply and correction code. This takes no additional model calls.
- Include the current revision when recording early decisions so Retro can reconcile the delivery ID, attempt and outcome before the driver starts.

## 0.75.1 — Named Claude role compatibility

- Validate the full Feature Flow text footer when a successful Claude Code named agent returns the original role contract despite the JSON request. Require explicit status, evidence, engineering validation and any required verdict. A malformed structured field still stops the run.

## 0.75.0 — Structured Claude responses and draft recovery

- [Opt into JSON role responses](ci.md#claude-response-validation-and-draft-revision) for routing, planners, builders and reviewers. Retain rejected replies in private diagnostics.
- Allow one revision after a negative draft review, preserve the original findings and require a new independent review before approval.

## 0.74.0 — Managed deliveries across CI jobs

- [Run and resume a delivery](ci.md) with one identity, an approved baseline and an ordered history of attempts. Approve additional open tickets at clean handoffs and review the complete change from the original baseline.
- [Routing and planning](routing.md) check the selected mode, protected files, required acceptance criteria and effective review policy. A restored job checks its approval, saved state and pending assignments before dispatch.
- [CI verification](verification-contract.md) requires evidence of executed tests. Conflicting runner summaries and unresolved negative reviews block acceptance. A Quick edit reports success only for its approved scope.
- Inspect the [per-attempt reports](retro.md) for status, outcome, Retro JSON and Markdown. Use `feature-flow publish` to check a saved decision locally or open a draft for a verified branch with independent project checks.
- Finish active runs before upgrading. Refresh the project installation and review a fresh approval digest for new managed deliveries.

## 0.73.0 — Verification and unattended recovery

- A planned run checks the reviewed source revision and plan inputs before it starts. Completion checks earlier ticket behavior against the integrated revision. An interrupted builder keeps its changes for inspection.
- [Verification](verification-contract.md) rejects contradictory results and infrastructure failures. Projects can identify nested child summaries explicitly. Unattended gates rerun by default unless the worker declares its external inputs.
- After a story repair, both reviewers compare the integrated result with the original story base, including work from earlier attempts.
- Paired reviews keep the original findings when a negative reply loses its final verdict line. Repeated conflicting API requirements can trigger a single architect comparison within the story repair limit.
- [Retrospectives](retro.md) distinguish project checks, review failures and external assignments. Use `--strict` to detect missing or stale evidence. [Unattended workers](ci.md) can return 18 while waiting for an existing job.
- Finish active runs before upgrading. Review the plan and use a fresh approval digest on the new version.

## 0.72.0 — Model routing by role

- Use [capability tiers](model-routing.md) across planning, building, testing, consultation and review. The balanced default selects lightweight scouts, standard implementers and a higher reasoning effort for planning and advice.
- Preview all assignments with `feature-flow models --launcher codex` or `feature-flow models --launcher claude`. Pin a provider inventory in CI and use role or tier overrides when model names change.
- New approved runs check their assignments on resume. Finish active runs before upgrading and refresh installed skills in each project.
- Inspect requested and reported models, elapsed time, tokens and provider-reported cost in the retrospective. Enable bounded advice on repeated check failures with `FLOW_MODEL_ESCALATION=advisor`.

## 0.71.0 — Verified story tickets and engineering decisions

- The conductor claims one [story ticket](speed.md#stories) at a time and verifies the submitted change before resolving it. Keep the previous handoffs and resume from the first unfinished ticket. Finish existing story batches before upgrading.
- Run Smoke and targeted checks per ticket, falling back to Test when Quick has no usable match. Run the full suite and the configured review at story completion. Independent stories can use separate interactive lanes. The unattended driver stays serial.
- Explain grouping in new multi-ticket drafts. Existing supplied plans keep their format. Each story needs at least two consecutive tickets and enabled checks.
- Preserve [engineering decisions](routing.md) across retries. Keep optional follow-ups, stop for missing prerequisites and require explicit approval for expanded scope. Thanks to @yafitha for [PR #152](https://github.com/hamilton-sky/feature-flow/pull/152).
- Inspect story claims, interruptions, retries, verification and review outcomes in [retrospectives](retro.md).

## 0.70.0 — Interactive and CI execution with stronger verification

- Use [the same router](routing.md) in a terminal and in CI. Add `--ci` for unattended runs. Existing `--non-interactive` callers remain supported. Resume in the original execution mode.
- **Review plans again after upgrading.** Approval now covers the Git revision along with the plan, commands and layout. A new commit requires a fresh approval.
- Add optional [preflight checks and explicit requirements](commands-and-settings.md#check-the-runner-and-map-requirements). Project runners can emit [structured verification evidence](verification-contract.md) in any language. Contradictory results, skipped checks and recognized startup failures invalidate acceptance evidence.
- Inspect [attempt history and recovery guidance](retro.md) in CI. Detailed reviewer findings and tester diagnostics stay local. Tester retries retain a link to private output on Windows when the checkout path uses an alias.
- [Verification reuse](performance.md) checks ignored local inputs within bounded limits. Large input sets trigger fresh verification.

In a follow-up to the 0.69.0 Baatra trial (its report lives outside the repository), independent browser checks passed, but the driver withheld acceptance after a test changed during implementation. Keep human review in place for similar runs. Require both exit code zero and `status == "completed"` before treating a run as delivered.

## 0.69.0 — Unified routing, direct edits and retrospectives

- Use [feature-flow run](routing.md) for tasks, tickets, approved plans and saved sessions. A configured launcher can assess scope and consult a product owner, designer, architect or tester. Review the plan digest before starting a build.
- For low-risk edits, the quick route verifies the committed change against the original scope. A missing targeted match falls back to the project test command. Failed direct checks keep the original baseline for verification on resume.
- Share checks by committing [one project commands file](commands-and-settings.md#project-lines-in-commandsmd) at `.feature-flow/commands.md`. Put a new plan’s mode in `spec.md`. Existing plans keep their own commands. Migrate between runs.
- Read the latest [retrospective](retro.md) in the terminal or export it as Markdown or JSON for CI.

## 0.68.0 — Project-defined checks and safer verification

- Keep using `commands.md` for project commands and coding rules. Give each command once, use a project script for multiple suites and repeat `Check` lines for path-specific checks. Quote paths containing spaces or commas. Malformed path quotes stop validation.
- Parallel scheduling and plan previews use the same project paths. Teams can work in nested directories and share files across components.
- When the changed files are unknown, the gate can no longer reuse a result for an empty change. Test-first verification also checks that the failing test stayed unchanged during the fix.
- Reviewers check maintainability against the project's conventions. Custom review prompts retain their existing format.

## 0.67.1 — Protect work and verify approvals

- On Windows, concurrent live-page writers retry brief access errors while acquiring the state lock. A persistent error still stops the write.
- Lane cleanup checks all worktrees for unsaved files, including ignored files. Save the named files outside the lane and retry `next` or `reset`. Existing branches and branches that moved outside the run are retained. An interrupted merge keeps both commits if the branch diverges.
- Paired ticket and story reviews require two separately assigned replies. `drive` handles this automatically. When running by hand, save each reply using its prompt’s filename with `.reply` in place of `.md`, then run `verdict` on the first file. Combined files need a fresh review.
- A new commit reruns the full gate, even for a plan edit. A repeat at the same clean commit preserves the original test record. A pending test ruling applies only to the configured acceptance command on a covered ticket.
- Historical tests use private copies of ignored dependency folders (`.venv`, `venv`, `node_modules`, `deps`, `vendor`). Other ignored files and dependency links stay out of the temporary checkout. Large installations require more time and disk space.
- Checkpoint reports keep numeric test identifiers. Config shows approved handoff limits. Release checks use the latest attempt of the newest workflow run.

## 0.67.0 — Preview parallel work and verify failing tests

- Run `python3 scripts/flow-status.py FEATURE --width` to see which tickets can start together and why others wait. The plan page shows the same preview. Automatic scheduling chooses the largest compatible group that fits the free lanes. Explicit lane limits, grouped stories and shared paths still apply. [First assignments](commands-and-settings.md#check-the-first-assignments)
- The planner explains serial choices. Builders follow their assigned ticket. Ticket reviewers can ask a question, and they can credit a gate result only for the same command, revision and relevant inputs.
- The tester returns setup errors, timeouts and unexplained exits for diagnosis. **Upgrade note** — Mixed suites and custom runners without supported Python assertion output need a named acceptance report. [Acceptance format](commands-and-settings.md#verify-acceptance-before-building)

## 0.66.0 — Approve the plan in chat

- Describe the change in Claude Code or Codex and invoke Feature Flow. For clear requests, approve the scope, checks and build together. Get the result in chat. Feedback, Forkboard and the live dashboard are optional. [First run](../README.md#quick-start)
- Clear, low-risk changes can use `small` automatically. Feature runs avoid duplicate checks, independent tickets can use separate test files in parallel, and a review limit in one lane lets independent work continue. [Scheduling](speed.md)
- The orchestrator can propose an edit to one step of a running version 3 flow. The existing validation and approval rules apply to the resulting flow. [Block Flow](block-flow.md)
- Changes to acceptance tests invalidate a cached pass even alongside plan edits. The final audit matches exact paths, and historical test runs exclude stale bytecode.
- The optional graph and Build tab show current work, its reason and any decision needed. A [paired pilot](paired-benchmark.md) reports time, tokens, hidden checks and human interventions for two tasks on 0.65.0.

## 0.65.0 — Code health in a run

A run reports whether it left the repo with fewer checks or new findings, using [pyrepnix](https://github.com/hamilton-sky/pyrepnix) when it is installed. [Commands and settings](commands-and-settings.md#code-health)

- `pyrepnix audit` at the run's first start and again before `DONE`; `pyrepnix check <category> --changed <start>` on the changed files at the end, tests and coverage left out, five minutes in all. Report in `flow-<feature>.health`, `HEALTH-START` and `HEALTH-END` in the log.
- A check lost during the run stops a `careful` run unless `Floor: allow config, reason: ...` allows it; other modes log `HEALTH-LOST`.
- `eval` prints a `code health:` line and keeps a `health` block; `result-<feature>.json` has `health`. `feature-flow config` shows a `code health` row.
- `Health: off` in `commands.md` turns it off. `pip install 'feature-flow-cli[health]'` installs pyrepnix (Python 3.10+).
## 0.64.0 — Small mode, measured

From the first measured `small` run outside feature-flow's own repo: 3 tickets, no stops, 3 active minutes. [Modes](modes.md)

- `small` has no tester and no acceptance ticket: the planner leaves out the `Acceptance:` line, and the last ticket's check block runs the bar. `mode-fit` says so when a small plan still has an `Acceptance:` line. In that run the tester and the extra ticket were about a third of the tokens.
- `feature-flow mode-fit <feature> [set <mode>]` runs the check from the command line too, not only through `flow-trust.py`.
- `drive` prints a `PROGRESS` line every `FLOW_PROGRESS` seconds of the whole run. Before, each new step started the interval again, so a run of short steps printed none.
- `feature-flow usage <feature>` prints what the run recorded, by role, model and ticket. `drive` now records the ticket each agent worked on.
- `eval`'s tokens are the flow's own when the run recorded them: the Claude Code transcripts also hold the session that drove the run, so they go on a second line, `tokens with the driving session`, and under `tokens.with_driver` in `eval.json`.
## 0.63.0 — Fixes from an outside review of 0.59

An outside code review of 0.59.0 found 16 problems (FF-01 to FF-16). All 16 are fixed.

- Reviews tell the truth: findings are kept whole, a gate without a `Test:` command no longer reads as "Test command passed", and a pair review's question comes from the reviewer who asked it.
- Your files are safe: `reset` removes only the lanes and `ff/<feature>/<NN>` branches the run made, and stops first if a lane has your changes in it. The test-first red run happens in a throwaway worktree, so your working tree is never cleaned.
- A lane merge killed part way finishes on the next run instead of stopping.
- Windows checkouts with CRLF line endings pass Block Flow admission, repair and discard. `FLOW_SESSION_TICKETS: 2.0` counts as 2. `feature-flow config` shows the session limit of the run's own driver. The checkpoint says "most likely" when it can't be sure which ticket broke the suite.
- CI runs the Block Flow tests (they used to be skipped), `tests/run.sh` fails when its node checks fail, a release waits for the tests on its commit, and the docs no longer list retired settings. README links work on PyPI.
- The checkpoint's blame and `eval` are faster on long runs: about 400 git calls instead of about 5,100 at 100 tickets, and eval reads its transcripts in one pass.

## 0.62.0 — Stops counted by kind

The eval tells feature-flow's own friction apart from the stops that are its job. [Field run](field-run.md)

- Each STOP in `eval.json` has a `kind`: `work` (still failing after its rounds), `plan` (a gap in the plan, a repair), `budget`, `question` (an agent asked you) or `flow` (anything else: state, trust, install, bookkeeping). `you.stops_by_kind` counts them, and the `needed you` line reads, for example, `4 stop(s) (1 work, 3 flow; the aim is 0 flow)`.
- `totals.mode_fit` and `totals.mode_escalations` record 0.61.0's `MODE-FIT` and `MODE-ESCALATE`, with a summary line when either is there.

## 0.61.0 — The plan picks its mode, and `small` is one yes

The mode is checked against the drafted plan, and `small` becomes the quick path. [Modes](modes.md#checking-the-mode-against-the-plan)

- `mode-fit` prints `MODE-FIT ok|raise|lighter <mode>: <reason>` from the draft's ticket count, level 3 tickets and `Sensitive:` paths. A `small` or `fix` plan that is heavier than its mode is switched to `feature` by itself; a tiny `feature` plan is offered `small`, which only the user's yes takes. `mode-fit set <mode>` writes the draft's `Mode:` line. `plan-accept` logs `MODE-FIT`.
- `small` asks one yes, for the brief and the plan together.
- A `small` run whose full suite fails twice switches fast off by itself (`MODE-ESCALATE`): each ticket from then on gets its own review. A new session's `start` keeps it off.

## 0.60.0 — Fewer suite runs, fewer stops, counted tokens

From the orchestrator-depth run's eval: where its time and stops went.

- A full gate run is skipped when only plan files changed since the last green run, such as a ticket that only records its results ([Speed](speed.md)).
- A Done when check that runs the acceptance suite is referred, not failed, while the tester still owes a product owner's TEST WRONG ruling; the conductor's acceptance run at the end judges the suite (`DONEWHEN-REFERRED`).
- An `Extra file:` line in a bullet (`- **Extra file:** ...`) now counts.
- Tokens without transcripts: `drive` records each agent's usage from `claude -p`, and `feature-flow usage <feature> <role> <tokens>` records a subagent's; `eval` reads them when it finds no Claude Code transcript.

## 0.59.0 — Unattended answers and plan repairs

A run nobody watches (`SKYWRIGHTS_UNATTENDED=1`) can be allowed to go past two stops by itself. Every default is `stop`, so nothing changes unless you opt in. [Commands and settings](commands-and-settings.md)

- `SKYWRIGHTS_ON_ASK_USER=po`: when a ticket asks you, the product owner gives the final answer. It is written under `## Consulted (user)` marked as an assumption made in an unattended run, committed, and logged `ASSUMPTION <ticket> <answer>`.
- `SKYWRIGHTS_ON_REPAIR=allow`: a ticket stopped by a plan gap gets a plan repair with no person. `repair-check` must pass, and a repair that relaxes any check is refused and undone. Logged `REPAIR-UNATTENDED <ticket> <why>`, at most `FLOW_REPAIR_MAX` (3) per run and one per ticket.
- `FLOW_ON_REPLAN=stop`: a re-plan always waits for a person.
- `result-<feature>.json` lists the run's `assumptions` and `repairs` (also kept in `.feature-flow/state/unattended-<feature>.json`), so the draft PR can name them for review.

## 0.58.0 — Carry a run on a fresh machine

A CI job that is thrown away after each run can start drive from a shell and carry the run on in the next job. [Commands and settings](commands-and-settings.md)

- `drive --start` takes the feature itself (`FLOW_TRUST=new`, `FLOW_DRIVER=agent`), so a shell can start the build after the planning session has ended. `drive --from-state` reads the digest and token from `.feature-flow/state/session-<feature>` (mode 0600, refused when it is a link, not yours or readable by others), which drive writes after every call with either flag or `SKYWRIGHTS_UNATTENDED=1`.
- The flow code's fingerprints (the TRUST digest's code half and the conductor's code snapshot) name a file outside the repo by where it is installed (`<install>/...`, `<claude-home>/...`, `<package>/...`) instead of its absolute path, so the same version installed again on another machine or Python matches. The digest changes once with this version: upgrade between features. flow-trust.py's pin changes in the skills.
- `SKYWRIGHTS_DRIVE_MINUTES=<n>`: drive hands back with `WAKE time` (exit 14 with exit codes) between steps once n minutes have passed, so a job's time limit never cuts a conductor call in half.
- `feature-flow doctor <feature> --portable`: read-only check of a restored machine: state files, full Git history, the run's commits, no cut-off step, the session file and the digest; exits 1 with one fix per failing row.

Needed on the new machine: all of `.feature-flow/state/`, the pushed branch with full history (`fetch-depth: 0`), and the same feature-flow version installed the same way.

## 0.57.0 — Results for scripts and usage limits

`drive` can be run by a script or a CI job that reads its result instead of a session that reads the WAKE line. [Commands and settings](commands-and-settings.md)

- `.feature-flow/state/result-<feature>.json` on every WAKE: the reason, its text and conductor line, each ticket with its status (and story and level), the `eval.json` path, `limit_reset`, the version. No session token and no TRUST digest.
- `drive --exit-codes`, or `SKYWRIGHTS_UNATTENDED=1`: 0 `done`, 10 `ask-user`, 11 `replan`, 12 `stop`, 13 `limit`, 14 `time`, 15 `handoff`, 16 `launcher`, 17 any other. Without either, `drive` still exits 0 after a WAKE. With `SKYWRIGHTS_UNATTENDED=1` a `done` run is evaluated first.
- `WAKE limit`: when a launched agent fails on a usage or rate limit (Claude Code's "You've hit your ... limit · resets ...", a 429, Codex's usage limit), drive stops before the reply reaches the conductor, so the step is not counted as a failed attempt and the next `drive` repeats it. The reset time, when given, is in the WAKE line and the result file. Agents' stderr is now read for this.

Interactive runs behave as in 0.56.0.

## 0.56.0 — Orchestrator depth

A level 3 ticket now shares its story's build, and the orchestrator can lighten or add review inside a fixed floor. [Orchestrator depth](speed.md#orchestrator-depth)

- Level 3 stories: a level 3 ticket stays in its story's build; the story is reviewed at least `strict` with a checklist line per level 3 ticket (`STORY-LEVEL3`).
- Handoff notes: each ticket's `## Answer` ends with `Handoff:`; a fresh builder resumes at the first open ticket with the earlier notes in its prompt. A reopened ticket keeps its test-first pass (`TESTFIRST-KEPT`).
- Rebuild from the failing ticket: a failed story review or story-end full run reopens the failing ticket and every later ticket of its story, once per round.
- The `depth` command: `depth <story> lighten|add|remove ... <reason>` moves a story along `strict`, `light`, `lightest`; the safety floor (`smoke`, `quick-check`, `floor-guard`, `footprint`, `full-test`, `acceptance`, `final-review`, and `light` for a level 3 story) is refused with `DEPTH-REFUSED`; `FLOW_DEPTH_LOCK=1` refuses lightening. `drive --depth` makes the call before its loop.
- Re-tightening and the eval: a failing lightened story goes back to its planned depth (`DEPTH ... re-tighten:`); `eval.json` totals gain `depth_changes`, `depth_retightens` and `level3_stories`.
- `drive` waits as long as the gate: its call timeout is (3 x `FLOW_GATE_TIMEOUT` + 5) minutes, `--print-timeout` shows it, and the skills have the orchestrator relay `PROGRESS` every 3 minutes.
- A repair of a ticket whose review findings hold a `STATUS: done` line is checked like any other (a ticket counts as resolved only by its own `Status:` header).

A run without depth changes and without a level 3 story ticket runs as in 0.55.0.

## 0.55.0 — Stories

A plan can group its tickets into stories, and the build checks less after each ticket and more at the end of each story. [Stories](speed.md#stories)

- The plan: `Story: <name>` in each ticket of a story (3 to 5 tickets, numbered one after another) and `Story <name>: strict|light|lightest|none` in `commands.md`; the planner asks for stories from about 5 tickets and gives each depth a reason, the plan reviewer checks them, and `--lint` reports a story problem.
- The build: one builder session builds a whole story as one `BUILD`, committing each ticket. After each ticket only Smoke and the ticket's quick check run; `Quick:` may hold `{changed}` or `{changed:GLOB}`, filled with the files the ticket changed (this repo's own: `python3 tests/shard.py only {changed:tests/py/test_*.py}`).
- The checks: the full Test runs once per story, and a full run on a clean tree at a commit already proved green is skipped and logged (`GATE-SKIP-UNCHANGED`). A failure at the story's end reopens one ticket, named in the report.
- The review: one review per story at its depth: `strict` a pair, `light` one reviewer, `lightest` one reviewer who reads the diff only, `none` none (the final feature review still runs).
- The level: `Floor: allow flow-edit` no longer makes a ticket level 3 by itself; a `Sensitive:` path does. `feature-flow eval` counts stories, skipped full runs and quick checks. The stdlib import check in `tests/run.sh` reads real import statements only.

A plan without stories runs as in 0.54.0.

## 0.54.0 — A thin orchestrator

The routine build loop now runs in `feature-flow drive <feature>`, so the orchestrating session spends its context only on what needs it. `drive` starts each agent itself (Claude Code, Codex, or the orchestrator's own subagents) and ends with one `WAKE <reason>: <what to do>` line when a question, a stop, a re-plan, a handoff or the end needs the session. [The drive script](how-it-works.md#the-drive-script)

- The launchers: `claude`, `codex` and `subagent` (`SKYWRIGHTS_LAUNCHER`), each role on its own tools and hooks, with models from one table that `SKYWRIGHTS_MODELS` changes per run.
- The subagent fallback: on a host without an agent CLI, `WAKE spawn` hands a step's roles to the session, and the next `drive` carries on from the saved replies.
- Progress and handoff: `PROGRESS` lines every `FLOW_PROGRESS` seconds, `.feature-flow/state/progress-<feature>.log`, and a handoff file the session reads after clearing its context.
- `drive_status`, a read tool of the block MCP server, and `wakes` in `eval.json`. [MCP](block-integrations.md)
- The skills send the routine run to `drive`. Lanes and the step-by-step loop stay as they were.

A run without `drive` runs as in 0.53.0.

## 0.53.0 — Every agent ends the same way

Every agent prompt now carries a `## Do and don't` section and ends with the same lines: `STATUS:`, `EVIDENCE:` and, where the role may ask, `ASK:`. The old last lines (`REVIEW: PASS`, `PLAN: READY` and the rest) still work. [The agent contract](how-it-works.md#the-agent-contract)

- The `--after-build` stop: `flow-trust.py` now refuses with a clear message when it cannot read the ticket at the commit you pass, instead of going on.
- The gate note for reviewers: a reviewer is told whether the conductor's gate passed the whole Test command at exactly the commit it reviews, or that it was off or did not pass.
- The lint rule: `--lint` rejects ticket text that sets a conductor state or runs a conductor command. [Plans and tickets](plans-and-tickets.md#starting-from-spec-kit-or-openspec)

A plan without such ticket text runs as in 0.52.0.

## 0.52.0 — A note for an agent step

A version 3 flow can now put a note on a step. A plan without a context, and version 1 and 2 flows, run as in 0.51.1.

- An `agent`, `review`, `scout`, `tester` or `consult` step takes `inputs.context`, a plain text note of up to 2000 characters. It goes into that step's prompt under `## Context from the flow for this step`, and the guide wins where they differ. [Context for an agent step](block-flow.md#version-3-the-flow-is-the-program)
- Every change to a context is `looser`, so it needs your yes, and it is shown in the plan lint and at approval. The [book of blocks](../guides/flow-book.md) has a `context` page with a whole example flow.

## 0.51.1 — Reviewers read the repaired ticket

After a plan repair that keeps a ticket's start, the ticket's reviewers now read the ticket as the repair left it, the text the conductor checks, instead of the ticket from before the repair. The feature review reads every ticket at the run's approved plan, so a repair or re-plan during the run counts there too. The diff a reviewer judges still starts where the work started, and the review guides leave out the ticket's `## Answer`, which after a repair can hold the stopped attempt's claim. [Speed and recovery](speed.md#when-a-run-stops)

## 0.51.0 — The flow is the program

The conductor now runs the Block Flow document step by step. A plan without `flow.json`, or with a version 1 or 2 flow, runs as in 0.50.0, with the same `next` lines. [The version 3 flow](block-flow.md#version-3-the-flow-is-the-program)

- A version 3 flow lists every step of a run as a block, and all five modes are written out fully (`feature-flow blocks mode MODE --version 3`). Eight new blocks (`brainstorm`, `tester`, `acceptance_run`, `fix_tickets`, `scout`, `consult`, `plan_repair`, `handoff`) are in `blocks list --version 3` and the [book](../guides/flow-book.md).
- A flow can place the tester after a named ticket, add a consult before a review, and put the acceptance run where the document says. The log shows `BLOCK-STEP <id>` at each. [Lifecycle](block-flow-lifecycle.md#block-step-in-the-log)
- The floor still holds: `blocks validate` refuses a version 3 flow that drops or reorders `floor-guard`, `footprint` or `test-first`, and the ratchet sorts a reordered flow as stricter, scope, looser or forbidden at `start`. [Limits](limits.md)
- The brainstorm is a step of the mode's template (careful, explore, and feature when offered); `plan-steps` prints the pre-plan steps. [Commands](commands-and-settings.md#block-and-specialist-commands)

## 0.50.0 — Dynamic flows

An approved Block Flow can now route a run and change while it runs. A plan without `flow.json`, or with a version 1 flow, runs exactly as in 0.49.0. [Route a run](block-flow.md#route-a-run)

- A version 2 flow routes at five boundaries (before build, after build, after review, on fail, after tickets) by facts the script measures, by a fresh read-only role's pick (`decide`) or by yours (`ask_human`, which takes its default when the run is unattended with `FLOW_AUTO=1`). The validator refuses any flow with a path to done that skips the floor.
- `blocks propose` (CLI and MCP) lets a run propose a change to its flow or a new ticket. A ratchet sorts it as stricter, scope, looser or forbidden; stricter changes are adopted when the flow says `adopt: stricter`, the rest wait for your yes or are refused. [Change a running flow](block-flow.md#change-a-running-flow)
- `blocks diff`, `blocks pending` and `blocks book` read the classification, the waiting decisions and the book of blocks, which is also served as `guides/flow-book.md`. `blocks mcp --write` adds the tools behind them, with the run's session and trust token; no tool approves. [CLI and MCP guide](block-integrations.md)
- Routes, decisions and changes show in `blocks progress`, `blocks replay`, `feature-flow report`, the evaluation and the Build tab's Flow section. [Lifecycle](block-flow-lifecycle.md#routes-decisions-and-changes-in-a-run)
- A fix ticket the conductor writes (an acceptance fix or a feature review fix) takes `Floor: allow flow-edit`, and nothing else, when a ticket of the approved plan allows it. A feature that changes feature-flow's own code no longer stops at its first acceptance fix. [Limits](limits.md)

## 0.49.0 — Project settings without editing the engine

A project that vendors feature-flow sets three things in the plan's `commands.md` instead of editing engine files. Without these lines a run behaves as in 0.48.0. [Project lines in commands.md](commands-and-settings.md#project-lines-in-commandsmd)

- `Rules:` lists the project's standards and architecture files. The builder reads and follows them. Each reviewer cites the rule behind each finding, or `no rule` for a general correctness issue. `--lint` warns about a listed file that does not exist.
- `Floorguard:` names a JSON file of the project's own floor guard patterns (`SKIP`, `SUPPRESS`, `THRESHOLD`, `DELETED_TEST`, `CONFIG`). They are added to the built-in Python and JavaScript patterns, which stay unchanged. The guard reads the file at the plan commit and treats a change to it as a config finding. A missing or malformed file fails `--lint`. The docs include a C# and .NET example.
- `Python:` sets the interpreter in the script commands that the conductor writes into prompts, for example `python` on a Windows host without `python3`. The default is `python3`.

## 0.48.0 — Recover interrupted runs and schedule repaired tickets

- If the session disconnects while an approved gate is running, the trusted runner can finish it in the background. Doctor identifies a completed step and explains how to recover its original reply. Each gate attempt has its own log. [Run recovery](speed.md#when-a-run-stops)
- When plan repair adds an unfinished prerequisite to the active ticket, the conductor schedules the prerequisite first. The original ticket resumes with its own work and review scope. [Plan repair](speed.md#when-a-run-stops)
- The evaluation counts numbered tickets separately from the acceptance-test stage and the whole-feature review. This corrects the inflated total observed in a two-ticket Codex run. [Field trial](field-run.md#two-ticket-codex-pilot-on-a-separate-application)

## 0.47.1 — Add a check during a run

Use `feature-flow blocks add-check FEATURE CHECK_ID --after tickets` to add a feature-wide check from the approved plan. The command shows the exact change, asks for a decision, and continues the run on approval. Noninteractive clients can approve or discard the reviewed draft by digest. [Operator guide](block-flow.md#add-a-check-during-a-run)

## 0.47.0 — Block Flow

- Inspect the five built-in modes as block templates. An approved plan can use `flow.json` to run named checks at a ticket or feature boundary. The conductor records the checkout, result and reason for each check. [Block Flow guide](block-flow.md)
- Inspect progress, replay check attempts and repairs, and read consultation history through the CLI or the read-only MCP tools. [CLI and MCP guide](block-integrations.md)
- Select a builder, reviewer, tester or consultant specialty for a feature or ticket. [Role assignments and full flow diagram](block-flow-lifecycle.md)
- Approve a routine feature in chat. The brief includes the suggested mode and its reason. The plan shows ticket dependencies, checks and review status. Ask for a Forkboard page when you want a visual review. [Routine planning](../README.md#what-a-run-looks-like)

## 0.46: a ticket's own acceptance tests

| Version | Added |
|---|---|
| 0.46.0 | **A ticket is gated on its own acceptance tests** ([docs](plans-and-tickets.md)): a ticket's optional `Acceptance:` header line names the command that runs the acceptance tests of the spec story it completes. The conductor runs it after the Done when checks, once the tester has committed the tests, and sends the ticket back with the output while it fails (and again at a checkpoint). The builder cannot change the tests; one it believes is wrong goes to the product owner with `## Ask: po`. The tester now writes one test file per story, named after the story's heading, so the planner can name the file before it exists. A ticket without the line still gets the advisory acceptance run, which now reaches a spec or single review too, not only a pair review. In a field run two tickets passed both reviews while five of their own acceptance tests failed; that cost an extra ticket and three review rounds at the end. |

## 0.45: the mode on the start card

| Version | Added |
|---|---|
| 0.45.0 | **The mode on the start card** ([docs](modes.md#on-the-guided-page)): a brainstorm's Style tab starts with a Mode row, `feature` or `careful`, how the plan is built once the brainstorm ends, with the session's guess picked. It writes the brainstorm's new `Mode:` header line, which the brief and then `commands.md` take. A `careful` brainstorm allows the careful helper limits (3 consultants, 3 lenses), unless `SKYWRIGHTS_MODE` names another mode. `fix` and `small` still never open a page. |

## 0.44: feature-flow config

| Version | Added |
|---|---|
| 0.44.0 | **`feature-flow config [<feature>] [--all]`** ([docs](modes.md#see-what-a-run-will-use)): the plan's mode, then every setting a run will use, its value and where it came from (the mode, `commands.md`, your shell or built in), the plan lines it has, and an `Ignored:` line. Without a feature it shows what a new plan gets. Read-only, and it reads the settings the way the conductor does. **Fewer settings**: the eight settings 0.43.0 warned about (`FLOW_FAST`, `FLOW_REVIEWERS`, `FLOW_ROUND_REVIEW`, `FLOW_BASE_GATE`, `FLOW_GATE_FULL`, `FLOW_BATCH`, `FLOW_MAX_RETRIES`, `FLOW_MAX_REVIEW_ROUNDS`) and `FLOW_GATE=off` are now ignored when set by hand; the mode sets them, and only `Gate: off unsafe` turns the gate off. `start` names each one it ignored. |

## 0.43: modes

| Version | Added |
|---|---|
| 0.43.0 | **Modes** ([docs](modes.md)): one word says what kind of work a run is, `fix`, `small`, `feature` (the default), `careful` or `explore`, and sets the reviews, the gate, the lanes and the scouts. They replace the profiles and the `fast` word: each mode stands on an old profile (`small` on fast, `feature` and `explore` on standard, `fix` on normal), so nothing builds differently. The plan says it on a `Mode:` line in `commands.md` (the template says `feature`, a fix plan `fix`), `SKYWRIGHTS_MODE` overrides it, and `FLOW_PROFILE` and `Profile:` are still read. The session guesses the mode from your words when you name none and says why. The plan-yes card picks a mode. Mid-run, `mode small` is `fast on`, and `mode <the plan's mode>` goes back; a heavier mode needs a re-plan. **Fewer settings**: `start` warns when `FLOW_FAST`, `FLOW_REVIEWERS`, `FLOW_ROUND_REVIEW`, `FLOW_BASE_GATE`, `FLOW_GATE_FULL`, `FLOW_BATCH`, `FLOW_MAX_RETRIES` or `FLOW_MAX_REVIEW_ROUNDS` is set by hand, or `FLOW_GATE=off`: from 0.44.0 the mode sets them alone, and only `Gate: off unsafe` turns the gate off. A shorter `commands.md` template: the required lines first, then the optional ones. |

## 0.42: a local live page

| Version | Added |
|---|---|
| 0.42.0 | **The live page without Claude** ([docs](brainstorm.md#local-live-page-with-codex)): `feature-flow brainstorm-page <feature> --serve <dir> --port 0 --agent-label Codex` serves the flow's one page from a loopback server, so Codex (or any agent) and plain browsers get the live page that 0.25 gave Claude artifacts. The page follows brainstorm, draft and build, keeps diagram edits, pending saves and typed requests across disconnects, and recovers a stale diagram source without a blind replay. Saves go through Forkboard's transactional storage (`server.py`, `storage.py`), which rejects a write that races plan acceptance and never leaves a new state beside an old page. The agent answers with `--asks`, `--answer`, `--answer-graph` and `--picks`; the server never runs builds or commits. Built as the portable-live-page feature: its field run is what 0.41.0 fixed. |

## 0.41: recoverable stops

| Version | Added |
|---|---|
| 0.41.0 | From the portable-live-page field run, whose stops came from the workflow's own recovery, not the code. **Doctor** ([docs](speed.md#when-a-run-stops)): `feature-flow doctor <feature> [--trust <digest>]` (or `flow-status.py <feature> --doctor`) says where a run stands and the safe next command, read-only, and says `cannot determine` where the evidence does not support a conclusion. **The trust check says why**: a stale digest (the code half proves the flow code unchanged; `FLOW_TRUST_ACCEPT=saved-state` on the user's yes), files that really changed (named and proven), or that it cannot tell. `flow-trust.py <feature> --diagnose` says the same and runs nothing. **Safe resume**: `--dry-run` shows what it would do, changed flow code needs `--accept-code`, and a session that owns the feature keeps it. **Repair mode**: a repair is measured against the plan it started from (recorded commit and tree): inherited problems stay visible and never block, new ones block (`repair-check`, `flow-status.py <feature> --lint --baseline <commit>`), the footprint each ticket gains is listed and logged (`REPAIR-FOOTPRINT`), and `consult-prompt` works on the existing plan during a repair, with `replan-prompt repair <answers>` for the next round. **Timing**: the test-first check logs `TESTFIRST-TIME`, and `feature-flow eval` reports gate runs, test-first checks and finding-to-fix minutes (back at review, and to a pass), a baseline for the speed work to come. |

## 0.40: a repair keeps the start

| Version | Added |
|---|---|
| 0.40.0 | **A plan repair keeps the ticket's start** ([docs](speed.md#when-a-run-stops)): after `replan-prompt repair` the ticket is built again from the repaired plan (its text, `commands.md` and the floor guard's allow lines are read at the repair, `plan_sha`), but its work still counts from where it started, so its failing test commit and code stay in the checks and the review. It no longer stops with "run reset". `resume` takes over a pending repair. **Attempt notes**: a build that ends unresolved with only its ticket changed has the ticket committed (`chore(<feature>): NN attempt note`). **No identical rebuilds**: the same test-first failure twice stops with the `resume … --from` line. **Old conductor warning**: `feature-flow status`, `reset`, `resume` and `report` say when the repo's own conductor is older than the installed feature-flow. `floor-guard.py` takes an optional plan commit. |

## 0.39: resume

| Version | Added |
|---|---|
| 0.39.0 | **Resume** ([docs](speed.md#when-a-run-stops)): `feature-flow resume <feature> [NN] [--from <commit>]` carries on after an upgrade, a change to the flow's own code, or a reset, without losing where the ticket started. It accepts the flow code as it is now and keeps the ticket's start: the run's, else the one the last `reset` dropped, else the commit just before the ticket's `test(<feature>): NN failing test` commit. Every check still runs from there, test first included. `reset` now says when a ticket's own commits would stop counting and names the `resume` line that keeps them. The `flow code changed while building` stop names `resume`, and a test-first check whose failing test is before the ticket's start stops with the `resume` line instead of sending the ticket back again and again. |

## 0.38: faster gates

| Version | Added |
|---|---|
| 0.38.0 | **The conductor owns the full suite** ([docs](speed.md#who-runs-the-full-suite-and-how-long-it-takes)): a builder runs only the tests its change touches (and `Quick:` and its `Check <path>:` commands); the conductor's gate runs the whole Test command once per ticket or checkpoint. With the gate off, the build prompt asks the builder to run it. **The gate says what it is doing**: each command's output goes to `.feature-flow/state/gate-<feature>.log`, a `still running` line comes every minute, the gate ends with each command's time, and the run log's `GATE-TIME` lines show up in `feature-flow eval` as `gate minutes by command`. **Local test shards**: `python3 tests/shard.py all 4` runs the four CI shards side by side, each in its own temp folder, and `tests/run.sh` uses it. |

## 0.37: plan vs reality

| Version | Added |
|---|---|
| 0.37.0 | **Plan vs reality** ([docs](source-of-truth.md#plan-vs-reality)): after each build the footprint check logs the paths it changed (`CHANGED [...]`). `feature-flow report` and the guided flow's Build tab show, per ticket, its planned `Touches:` and level next to what it changed: paths outside `Touches:`, planned paths left untouched, a level raised in review, rebuilds, questions decided by a role and findings left for later, and whether the plan was re-planned or repaired. **Files are the truth** ([docs](source-of-truth.md)): the contract between the files and the page, written down. |

## 0.36: fixing a bug

| Version | Added |
|---|---|
| 0.36.0 | **The fix path** ([docs](fix.md)): `/feature-flow <name> fix` reproduces a bug, finds its cause without changing anything, and on one yes writes a plan of one `Type: fix` ticket (`flow-status.py <name> --fix <diagnosis>`), with no brief, planner or plan reviewer. The ticket is test first, its check block runs the reproduce command, `commands.md` takes the newest plan's command lines under `Profile: normal`, and its builder gets the debugging guide from the first attempt. `fix diagnose` stops after the diagnosis. |

## 0.35: the guided flow's page as tabs

| Version | Added |
|---|---|
| 0.35.0 | **Tabs and Approve** ([docs](guided-flow.md#the-guided-flow-in-full)): the guided flow's page has a tab per step, Style, Team, Options, Plan and Build. Setup is split: you start in a style (the type and the scout levels), and the team (the helpers) opens after you approve it, from that style's defaults. A pick waits on the page until you press the tab's Approve, which saves the tab's picks and its approval in one save and wakes the session; the session writes them with `--page --picks` and opens the next tab. Approving the Plan tab is the plan's yes; Options has an option pick. Every choice explains each of its options. Change on a done tab takes back its approval and the ones after it. **Ask about one**: each option and each of the plan's tickets has an Ask Claude button (an ask with `about`). Forkboard 0.4.0 (`approved` in `state.json`, tabs, Approve). |

## 0.34: checkpoints for the gate

| Version | Added |
|---|---|
| 0.34.0 | **When the gate runs** ([docs](speed.md#when-the-gate-runs-checkpoints)): `Gate: each`, `Gate: batch N` or `Gate: end` in `commands.md`, a choice on the plan-yes card. With `batch N` or `end`, each ticket gets only the cheap checks (Quick, the floor guard, the footprint, test first) and no review below level 3; every N tickets and at the end a checkpoint runs the full gate and the Done when checks at HEAD, then one reviewer reads those tickets together. A red gate is traced to the first ticket at whose commit it fails, and only that ticket is built again (`CHECKPOINT-PASS`, `CHECKPOINT-FAIL`). Defaults: `fast` end, `standard` batch 3, `careful` and `normal` each. Lanes stop leasing until a due checkpoint has run; a merge runs only Quick. `Gate: off unsafe` and `FLOW_GATE=off` work as before. |

## 0.33: the build setup on the plan's yes

| Version | Added |
|---|---|
| 0.33.0 | **The Plan step** of the flow's page ([docs](brainstorm.md#brainstorm-before-planning)): the drafted plan's tickets, order, build flow, width and checks, with the profile, the lanes, full reviews and builder notes as choices that `--page --picks` writes into the draft, so one yes approves the plan and its build flow. **Width from the plan**: `flow-status.py <feature> --width`, and `Lanes: auto` in a new plan's commands.md (at most 4, `careful` 2, `fast` batches; `FLOW_LANES` overrides, no line keeps one lane). **More checks**: `Typecheck:`, `Security:` and per-path `Check <path>:` gate commands, and the checks get their own 3 send-backs apart from the review rounds. **Relax with a reason**: a plan-level `Floor: allow <category>, reason: <why>`; **off is unsafe**: `Gate: off unsafe`, named in the report's and eval's first line. Eval records rebuilds after a merge conflict per lane. **Builder notes**: a ticket's optional `Builder: frontend|backend|docs` adds `guides/builders/<name>.md` to its build prompt, suggested from its paths. **`--clean`** lists and deletes the brainstorm's spent files once the plan exists. |

## 0.32: one page and the helper picker

| Version | Added |
|---|---|
| 0.32.0 | **One page for the guided flow** ([docs](brainstorm.md#brainstorm-before-planning)): the brainstorm page has four steps, Setup, Options, Plan and Build. A finished step folds into its summary with a Change button, and the session publishes the page to the same link at each stop. **The picker**: Setup shows the type, the code and web scout levels, and the helpers as buttons and boxes capped by the limits. On the live page your picks are saved, and `--page --picks` writes them into the brainstorm's `Type:`, `Scouts:` and `Helpers:` lines. **The start card**: one question ("Do you know the domain, the codebase, both, or are you just exploring?") and one line where "ok" takes the setup. **`Helpers:`**, a new header line, limits the brainstorm to the helpers it names. Forkboard 0.3.0 adds the steps and choices (`steps`, a section's `choices`, `picks` in `state.json`, `forkboard picks`). |

## 0.31: brainstorm types

| Version | Added |
|---|---|
| 0.31.1 | **Measure the guided stops and the helpers** ([docs](brainstorm.md#brainstorm-before-planning)): the session runs `asked setup`, `asked options` and `asked plan` before each of the three stops (the start card, the brainstorm's pick, the plan's yes), and eval prints `guided stops: N`. Each idea in a brainstorm ends with the helper it came from in brackets (`[architect]`, `[ux]`), and eval prints, per helper, how often it was asked, how many of its ideas went in and how many reached the pick. |
| 0.31.0 | **Brainstorm types** ([docs](brainstorm.md#brainstorm-before-planning)): `brainstorm learn` (new to the domain: ideas explained as they come, a cited Glossary, deep web scouts), `brainstorm map` (new to the code: a Repo map first, deep code scouts), `brainstorm quick` (one or two options, few helpers) and `brainstorm explore` (ends in a Go or No-go). **Scout levels**: `code=` and `web=` take `off`, `light`, `normal` or `deep`. Both are header lines of the brainstorm (`Type:`, `Scouts:`), so the plan's and the build's scouts follow them. `FLOW_SCOUTS=off` still turns every scout off, and a brainstorm with no type works as before. |

## 0.30: the standard profile

| Version | Added |
|---|---|
| 0.30.0 | **`standard`, the profile a new plan names** ([docs](speed.md#profiles)): slower than `fast`, faster than `careful`. Where one review would run, a quality reviewer and a ticket reviewer read the ticket side by side, both read only (`REVIEW ... pair`, `FLOW_REVIEWERS=2`); on a level 1 or 2 ticket only a blocker sends it back to its builder, and smaller findings go to `followups.md` for later tickets. One reviewer reads the whole round at the end (`FLOW_ROUND_REVIEW=on`). The gate runs once at the base before the first ticket, so a red base stops the run instead of failing a builder (`FLOW_BASE_GATE=on`). With an `Acceptance:` line the tests run after each ticket and their output goes to the reviewers. **Questions stay with the roles**: a question for you goes to the product owner first, the architect, designer and product owner decide what the spec leaves open, and every answer and its reason is kept in `plans/<feature>/decisions.md`. **A repair re-plan** (`replan-prompt <feature> repair`) rewrites the open tickets when one cannot be built as planned, and the run goes on. **Run fixes** from two field runs: fast batches honour `Shared:`, a builder's question in a batch is routed, a Done when check that is the gate's own command is not run twice, the test-first proof tries `Quick` first, one declared `Extra file:` outside `Touches:` is allowed, `install` refuses while a run is open, `reset` keeps the tester's work, `prompt <feature> file` writes long prompts to a file, and `eval` records where the time went (`timing`, `--compare`). Plans written before 0.30.0 keep their old behaviour. |

## 0.29: debugging before fixing

| Version | Added |
|---|---|
| 0.29.1 | The debugging guide now also comes with a rebuild after an attempt that left the ticket unresolved, not only after a send-back. |
| 0.29.0 | **A fuller debugging guide.** The guide a builder gets after a send-back now also has it look at its own diff first, compare with similar code that works, rerun a flaky test to see how often it fails and wait on a condition instead of a fixed time, read the last Attempt note so it does not repeat a failed fix, and write a failing test for the cause before a logic fix. An Attempt note now lists each hypothesis tried and what it showed. When each fix moves the failure somewhere else, the builder asks the architect instead of patching a third time. The build guide's own failure handling asks for the cause first too. |

## 0.28: arranging and styling the review page

| Version | Added |
|---|---|
| 0.28.0 | **Forkboard 0.2.0.** An **Arrange** button on each diagram lays the boxes out left to right, top to bottom, radial (the most joined box in the middle) or as a grid; it is an edit like any other, so Undo puts the boxes back and a saved version keeps it. Four new styles beside `route` and `blueprint`: `sketch` (hand drawn, for early ideas), `paper` (editorial, prints cleanly), `terminal` (for infra and dev tools) and `bright` (for UI and consumer features). A style can now shape the boxes too: corners, line weight, shadow, font. `forkboard themes` says what each style suits, and the brainstorm guide has the agent pick the style from the subject unless you name one, and colour boxes by role (people, screens, services, data, outside systems, risk). |

## 0.27: codeintel for the agents

| Version | Added |
|---|---|
| 0.27.0 | **codeintel, optional** ([docs](helpers.md#codeintel-optional)): when [codeintel](https://github.com/hamilton-sky/codeintel) is installed and has the repository indexed, scouts are told to ask it who calls what and where code lives, and reviewers to ask it which callers the change left behind (`--op changed`). Each ends its reply with a line per question saying whether the answer helped, and `eval` counts them; the verdict form asks whether codeintel helped. `pip install "feature-flow-cli[codeintel]"` installs both; `FLOW_CODEINTEL=off` leaves it out. Nothing changes without it. |

## 0.25: reviewing the brainstorm together

| Version | Added |
|---|---|
| 0.26.0 | **Forkboard**: the review page is now its own package, [packages/forkboard/](../packages/forkboard/) (Forkboard 0.1.0), with its own tests, browser tests in CI and its own PyPI build. feature-flow turns the brainstorm into a review document (`bundle/1`) and Forkboard renders it; `brainstorm-page`, its flags and the pages it writes are unchanged. The page's script and CSS are now real files instead of Python strings. Every install carries Forkboard inside the package. Styles moved from `guides/styles/` to Forkboard's themes. A walkthrough of the brainstorm and the page: [docs/brainstorm.md](brainstorm.md). |
| 0.25.0 | **Live brainstorm page** (Claude only; `brainstorm-page <feature> --live <folder>`, published as an artifact that saves itself). Everyone it is shared with can save their own version of each diagram, switch between the original and anyone's version, and **compare with original** (added, removed and renamed boxes and arrows marked). **Ask Claude** in the page redraws a diagram with that person's own Claude. **Talk to Claude** sends the session questions; the session answers on the page (`--asks`, `--answer`) and can put a version into the brainstorm (`--apply`). **Sketch first** (`/feature-flow <feature> brainstorm sketch`): you draw the idea, and the options build on it. |

## 0.24: seeing the brainstorm

| Version | Added |
|---|---|
| 0.24.0 | **Brainstorm review page** (`feature-flow brainstorm-page <feature>`): one HTML file with a section sidebar, a light or dark switch, and flowchart diagrams you can edit (drag, add boxes of seven kinds, 12 colours, rename, connect, delete, undo and redo) and copy back as mermaid. **Lenses**: a read only `flow-lens` helper looks at the options as `positive`, `researcher`, `open-minded`, `artistic`, `ux` or `security`, limited per profile. **Styles**: `route` and `blueprint` token files in `guides/styles/`, picked by `--style`, a `Style:` line or `FLOW_STYLE`. |

## 0.19 to 0.23: from the first field run

A field run on a separate application repo (two features) found 7 issues in review, all real, and listed the friction. These releases answer it.

| Version | Added |
|---|---|
| 0.23.0 | **Acceptance tests.** With an `Acceptance:` line in `commands.md`, a `flow-tester` writes acceptance tests from `spec.md` before the first ticket. Builders cannot change them (`acceptance-edit`), they run once every ticket is resolved, and a failure becomes a fix ticket. A builder can dispute a test with the product owner, who rules `TEST WRONG` or `CODE WRONG`. **One review at level 3**: the spec checklist and the quality review with the hostile caller probe in one pass, since the 19 separate spec reviews of the field run caught nothing. `Review: full` keeps two passes. |
| 0.22.0 | **Brainstorm** before the brief (`/feature-flow <feature> brainstorm`): up to three questions, two or three options with diagrams, pros, cons, size and risky areas, a recommendation, and `brainstorm.md` in the plan. Six read only helpers, including `flow-skeptic`, who attacks each option. |
| 0.21.0 | **Batches in fast mode.** One builder takes up to 5 small (level 1 or 2), disjoint tickets; the conductor still checks each ticket at its own last commit, and a failing one is built alone. `FLOW_BATCH=1` turns it off. |
| 0.20.0 | **Agent-driven runs** (`agent`, `FLOW_DRIVER=agent`): no handoffs, and the eval records who drove. **`followups.md`** collects the minor findings of passing reviews and the majors a level 2 ticket passed with. **`needs <what>`** on a Done when check defers it when the host cannot run it. Argument mistakes say what to do, and a `next` without a `verdict` changes nothing. |
| 0.19.0 | **Read only reviewers.** A `PreToolUse` hook blocks file-changing shell commands for reviewers, consultants and scouts in Claude Code. Everywhere, the conductor undoes a reviewer's edit, saves it as a patch and hands the review to a fresh reviewer; a second edit or a commit stops the run. |

## 0.15 to 0.18: measuring and adopting

| Version | Added |
|---|---|
| 0.18.0 | **Import** a Spec Kit feature folder or an OpenSpec change (`feature-flow import`): one ticket per phase or section, user story phases side by side. |
| 0.17.0 | **Profiles**: `careful`, `normal`, `fast` set several `FLOW_` settings at once, from the command, `FLOW_PROFILE` or a `Profile:` line. |
| 0.16.0 | **Claude Code plugin**: this repo is its own marketplace (`/plugin install feature-flow@feature-flow`). |
| 0.15.0 | **Eval**: `feature-flow eval` writes `eval.json` (cost, tokens, every catch by the check that made it, where the run needed you) and a verdict form; `--later` finds the fixes that came after. |

## 0.9 to 0.14: review effort and speed

| Version | Added |
|---|---|
| 0.14.0 | **Time budget** (`FLOW_BUDGET`): over budget, fast mode turns on by itself; still over, the run offers a re-plan, which needs your yes. |
| 0.13.0 | **Questions** go to `flow-architect`, `flow-designer` or `flow-po` agents instead of being guessed; what changes the feature still comes to you. |
| 0.12.0 | **Scouts**: cheap read only Haiku helpers (`flow-scout`, `flow-web`) read ahead for the planner, builder and reviewer. `FLOW_SCOUTS=off` turns them off. |
| 0.11.0 | **Fast path**: tickets below level 3 skip their own review until one feature review at the end; `fast on` and `fast off` mid-run. |
| 0.10.0 | **Lanes** (`FLOW_LANES=2` to `4`): tickets with disjoint `Touches:` built side by side in worktrees, merged one at a time by the conductor. A conflict rebuilds the ticket; no agent resolves it. The footprint check sends back a build outside its `Touches:`. |
| 0.9.0 | **Ticket levels**: 1 light, 2 standard, 3 boundary decide the reviews and the rework rounds. The conductor can raise a level from what it measures, never lower it. |

## Before 0.9

| Version | Added |
|---|---|
| 0.8.0 | Run report, plan lint, the `trivial-assert` guard, the mode matrix tests. |
| 0.7.0 | The optional `Quick:` gate command. |
| 0.6.0 | One combined review for small tickets. |
| 0.5.0 | Trusted checks: every conductor call goes through the hash-pinned `flow-trust.py`. |
| 0.4.0 | `install --user`, once for every repo. |
| 0.3.x | `feature-flow uninstall`; Done when checks, the test-first proof, the debugging guide on a send-back, and two review passes. |
| 0.2.0 | Guard hardening: a tripwire for builder edits to the flow's own code. |
| 0.1.x | The one-skill interactive flow in Python, the planner and plan reviewer, the PyPI package, `--private`, `reset`. |
