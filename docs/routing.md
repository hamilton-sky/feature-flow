# Routing work from an agent or CI

Use `feature-flow run` at the root of a clean Git worktree on a working branch. Install the same Feature Flow version for the project or user and authenticate the agent CLI first. Builders edit files and commit changes. Only use a trusted checkout, runner, project configuration and agent. Keep credentials out of task text. Run external contributions in an isolated job with restricted permissions.

## Choose how decisions are handled

Use the same command from a terminal and a pipeline. Add `--ci` for an unattended run.

```sh
feature-flow run --ticket request.md --launcher codex
feature-flow run --ticket request.md --launcher codex --ci
```

| Execution mode | What happens when a decision is needed |
| --- | --- |
| Interactive (default) | During assessment and planning, read the question and answer in the terminal. Before executing a plan, inspect the named folder and project commands, then type `yes` to approve the displayed digest. Enter pauses. |
| CI (`--ci`) | Never reads terminal input. Uses the supplied approval for the exact digest. Returns a status and exit code when the decision cannot be made. |

Both modes write JSON to stdout. Interactive prompts use stderr and require both stdin and stderr to be terminals. Redirecting a file containing `yes` cannot approve a plan. A question during an active planned build can still pause the driver. Follow the instructions in the private driver result, then resume with the same feature and mode. New checkpoints reject a switch between interactive and CI execution before launching a worker. A legacy checkpoint without a mode uses its saved driver when available.

Answers from the assessment and planning steps are private. A retry restores them only for the same feature, task, starting commit and execution mode. A resolved discovery question can proceed to implementation while retaining the original risk and file constraints. An answer never authorizes a plan.

The result includes `execution_mode` and, once routed, `strategy`. Direct edits use `quick`. Discovery uses `explore`. Planned work keeps the `fix`, `small`, `feature` and `careful` profiles so existing plans retain their checks. Normally let the router choose. An assessment must be a single JSON object with unique keys. A consultation cannot lower the assessed risk or change a known file list.

Existing `--non-interactive` and `FLOW_UNATTENDED=1` callers select CI. The run command sets the driver and automatic block behavior from this choice. The standalone driver still accepts its existing settings. In CI, delegating a ticket question to the product owner and allowing bounded plan repairs remain separate opt-ins. Neither grants plan approval or permits a full replan.

## Engineering decisions

The planner checks for reuse and includes justified refactoring in the proposed plan. Builders and reviewers use the same policy, including direct builders and paired or final reviews. An exact change already authorized by the approved plan can proceed. An adviser can clarify intent but cannot grant more authority.

| Action | Example | Interactive and CI behavior |
| --- | --- | --- |
| PROCEED | Simplify a local condition or reuse a helper | Continue through normal checks. No report needed. |
| INFORM | Replace duplicate validation with the existing service | Continue and explain the choice in the result. |
| ASK | Change an unapproved public contract or add a production dependency | Preserve work and request explicit approval of a revised plan. Exit 10 with `approval_required`. |
| DEFER | Separate an optional recommendation or unrelated debt | Keep working and return the follow-up. Planned runs also use `followups.md` when the ticket or final review passes. |
| BLOCK | A required upstream capability is unavailable | Preserve work and return evidence with `blocked` and exit 12. |

For example, an interactive builder can reuse a parser and explain the change without a prompt. If the parser's public signature would have to change, the builder should stop first, explain which callers would break and recommend an alternative. In CI the same stop returns JSON without reading input. A PO answer, repair retry or review limit cannot dismiss it.

The optional `engineering_decisions` array extends both version 1 results. One list carries decisions and discovered work. The engine supplies the phase. A deferred record has `kind` equal to `recommendation` or `debt`. Ask and block records include evidence. An ask also has alternatives, impact and a recommendation.

```json
{"engineering_decisions":[{"action":"inform","phase":"implementation","summary":"Reused the validation service","reason":"Keep both import paths consistent"},{"action":"defer","phase":"review","kind":"debt","summary":"Simplify the legacy exporter","reason":"Independent of the requested import change"}]}
```

Agents put one `ENGINEERING: <JSON object>` line per discovery before the normal status and evidence, omitting phase. Use up to eight lines, with printable strings of at most 400 characters each. For ask or block use `STATUS: blocked` and evidence without a verdict or consultation. Invalid combinations stop execution. Unmarked legacy replies remain valid. Identical records are deduplicated. Common credential patterns are redacted, but free text can still contain sensitive information. Keep results private. An external caller decides what to publish or track.

**Recovery.** Revise a stopped draft before retrying the task and review its new digest. Once implementation starts, keep the checkout, commits and private state. For an engineering stop, resolve prerequisites or prepare a revised plan in a separate clean worktree from the original baseline. Use `feature-flow run --plan plans/export --launcher codex --ci --dry-run`, inspect the plan and commands and authorize that exact digest through a trusted CI job. For interactive approval, preview and execute without the CI flag. Include the original acceptance criteria and reverify any reused work. A pending stop remains on resume. Restoring an accidentally changed plan allows a normal resume when no stop is pending.

New digest-approved runs recheck specifications, effective commands, declared requirements, ticket definitions and acceptance tests while allowing ticket progress, follow-ups and verified tester writes. A new ticket, including a generated fix, requires review before a builder can work on it. A declared extra file cannot expand an owned ticket's `Touches:`. Legacy plans without `Touches:` have no per-ticket file list to enforce. The engine checks reported decisions and observable changes. Judging a design, recognizing an unreported change in compatibility and assessing the value of refactoring still depend on the agents and human review.

## Review the revision and checks

The run approval digest includes the current Git commit, plan bytes, effective commands and layout. Check out the same `reviewed_revision` in CI. Any new commit invalidates the digest, even for unrelated edits. Review again after a rebase or merge. When accepting a draft the engine verifies its own plan-only commit separately. Approval from a previous version must be renewed.

The [project preflight and requirements](commands-and-settings.md#check-the-runner-and-map-requirements) are optional. Task requirements and the acceptance checks they need follow the planned path. A failed independent plan review saves its actual findings locally. Read `review_findings` in the JSON result and keep the file private.

## Start with a task

```sh
feature-flow run --task "Align the existing Save button with Cancel" --feature button --launcher codex
feature-flow run --ticket ./requests/export.md --feature export --launcher claude
```

Use one input per invocation. A ticket file contains task text. Its contents cannot set the launcher, approve a plan or supply shell commands to the gate. Keep it tracked, ignored or outside the worktree. Without a feature name, task text determines a stable identifier. Pin a name in CI to make results easy to find.

For automatic routing, a read-only assessment recommends a route and scope. The engine checks the project rules. For a trusted external orchestrator, pass `--assessment FILE` containing the same facts. This also lets you preview routing without invoking a model.

```json
{"route":"quick","risk":"low","scope":["ui/button.css"],"reason":"Adjust existing spacing"}
```

Use `--route` or `FLOW_ROUTE` to request a strategy. The argument takes precedence. A trusted caller can provide exact scope directly and avoid the assessment call. Repeat `--scope` once per file. Only declare quick when you have assessed risk yourself.

```sh
feature-flow run --task "Align the Save button" --route quick --scope ui/button.css --dry-run
feature-flow run --task "Align the Save button" --route quick --scope ui/button.css --launcher codex
```

A preview never launches agents, takes ownership or runs project commands. Without sufficient facts it reports the missing input. A shell with no configured launcher can preview an explicit decision, supply an assessment, or hand off a plan to the existing driver. Set `FLOW_LAUNCHER` to select a default launcher.

| Strategy | What happens |
|---|---|
| quick | One scoped builder, project checks and at most one repair. No ticket or planning agents. |
| fix | Request a one-cause diagnosis and a reviewed plan. Use the [fix guide](fix.md) for interactive reproduction and diagnosis. |
| small | Prepare a short plan with final review. |
| feature | Prepare a plan for multiple tickets or broader verification. |
| careful | Prepare a plan with stronger review for high risk and sensitive files. |
| explore | Stop for clarification and [discovery](brainstorm.md) before implementation. |

## Direct verification

Commit [one project commands file](commands-and-settings.md#project-lines-in-commandsmd) at `.feature-flow/commands.md`. Replace the examples with the project's own non-interactive commands. Use `Lint` or path checks for complexity limits, unused code and other project quality requirements. On a direct edit or shared plan gate with a known change range, the engine passes the baseline revision as `FLOW_CHECK_BASE`. An analyzer can compare findings by rule and location against this revision. When the variable is absent, run the full configured check. The engine does not judge whether individual comments are useful.

```markdown
Test: make test
Quick: make affected
Lint: make quality
Rules: CONTRIBUTING.md
Sensitive: billing/, auth/
Shared: common/
Check ui/: make test-ui
```

Direct work needs a tracked Test fallback. A Quick pattern matching no files runs Test. Actual scope is checked against the original commit, including renamed files and a clean worktree requirement. A project requiring independent acceptance goes through planning. Shared files, unknown scope, reduced assertion counts and changes outside scope cannot pass as a successful quick edit. Verification cannot establish more than the configured checks cover. For visual work provide an appropriate project check.

Story scheduling reserves all paths touched by the story. Use `feature-flow status <feature> --width` to see which ticket must wait and why. For Level 3 work, different filenames in the same top-level source folder do not prove independence. Review depth and lane count are separate decisions.

When an independent story reviewer finds conflicting API requirements, use a numbered `major` or `blocker` finding beginning with `API-CONFLICT` and identify both requirements. After a prior rejection of that story the engine asks an architect once, before the next builder assignment, to compare the approved requirements and specify a combined regression. The builder and subsequent reviewers must check both behaviors. Scope changes still need a human decision and the original repair limit applies.

A failed gate keeps the original baseline. Inspect the change, correct and commit it, then run `feature-flow run --resume button` to recheck the same scope. This never launches a second builder. For escalation, keep the commits and use a separate clean branch or worktree for the broader reviewed plan. If an agent was interrupted mid-edit, inspect the work and preserve it before recovery. Never discard state to force a green result.

## Questions and planning

The assessor, builder or planner can ask a product owner about behavior, a designer about interaction, an architect about structure or a tester about proof. The adviser is read-only. The engine records decisions privately in the run state, limits pre-plan consultations to three and hands repeated or unresolved questions to the user. Existing plan execution keeps the [conductor's consultant protocol](helpers.md#questions-for-the-architect-designer-or-product-owner).

A configured launcher prepares a draft. Planning uses the configured scout steps. Careful also consults the architect on design, recovery and acceptance before planning. Feature and Careful drafts require a separate planner review. Small plans use the ordinary plan checks and human approval. Fix requires a diagnosis with evidence and one test-first ticket. Read the reproduction command before approving. Explore asks the product owner for options and stops for your decision. Inspect the returned draft path, commands, risk, requirements and approval digest. If the run paused for approval, repeat the same task and feature with `--approve` and the reviewed digest to accept and commit the draft, then start the driver. An incomplete or changed draft needs review again. A digest identifies content. Authorization comes from the person or protected CI job supplying it. Never automatically approve a digest from the job that drafted the plan. Approval covers exact bytes. Keep checkout line endings consistent between review and execution, including across operating systems. If they change, review the new digest.

If new assessment facts require a stronger route, revise the draft and request a fresh review before supplying approval. For example, a small draft can move to feature for level 3 work. The conductor also checks the saved routing decision and review when publishing a CLI draft.

For an existing committed plan, use the configured plan directory (`plans` by default). Existing plans retain their own commands. Explore must resolve to an implementation mode. Supplied Fix plans require a single test-first fix ticket with a reproduction check. Protected paths require Careful. Careful requires a base gate, full checks on each ticket, two reviewers and named acceptance criteria. The driver uses one lane even if the interactive plan allows parallel work. Leave `FLOW_LANES` unset or set it to 1. Keep `FLOW_DIR` and `FLOW_TICKETS` consistent between approval and resume. The ticket directory must be inside the plan and free of symbolic links. A plan and an active session cannot be overridden by a new task.

```sh
feature-flow run --plan plans/export --launcher codex --ci --dry-run
feature-flow run --plan plans/export --approve "$APPROVED_DIGEST" --launcher codex --ci
feature-flow run --resume export --launcher codex --ci
```

A preview binds the baseline, scope, verification requirements, execution policy and limits. To extend a delivery with new open tickets, use the [amendment procedure](ci.md#approve-additional-tickets).

## CI results and recovery

Set `--ci` to enable unattended driver behavior. In CI the router never polls stdin for approval. Pass issue text through a quoted environment variable. Route, assessment, scope, launcher and approval inputs must come from trusted pipeline settings. Use a separate checkout per concurrent job.

```sh
feature-flow run --task "$TASK" --feature export --launcher codex --ci
```

Read the JSON object on stdout. Successful execution and a successful preview both return 0. Check the [saved delivery decision and verified revision](ci.md#verify-and-optionally-open-a-draft) before publishing work. An approval or question returns 10, escalation 11, a missing planner, block or failed check 12. Driver limits, timeouts, handoff and launcher failures retain [the existing codes](ci.md#exit-codes). Invalid CLI syntax returns 2. A planned run points to the private driver result for details. Only publish the [sanitized retrospective](retro.md).

Preserve the branch, full Git history, and private `.feature-flow/state/` between CI jobs. It can contain tokens, prompts and review data. Never upload the entire state directory as a public artifact. The default timeout per assessment, planner, direct builder or consultant is 900 seconds, adjustable with `FLOW_AGENT_TIMEOUT`. The existing driver and gate keep their own limits. A lock left by a killed process needs manual inspection before cleanup.
