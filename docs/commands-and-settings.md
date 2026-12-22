# Commands and settings

[← README](../README.md) · [Docs index](README.md)

Every script command and every setting. The skill runs these for you; you need them only to run a step by hand or change a default. Most runs need none of the settings: the [mode](modes.md) sets them.

The `skywrights` command comes in two profiles ([install.md](install.md#profiles)). The lean engine answers `run`, `drive`, `status`, `resume`, `reset`, `doctor`, `config`, `models`, `retro`, `publish` (verify only) and `--version`; `install`, `uninstall`, `import`, `eval`, `report`, `blocks` and `publish --draft` need the full install, and the engine says so and exits 2.

## Check the first assignments

Run `python3 scripts/flow-status.py FEATURE --width` from the repository root. The first line estimates peak concurrency across the plan. The next line shows unleased ready tickets, how many can safely coexist with current work (up to four), and the assignments that fit the available lanes. The preview assumes startup checks pass. It does not reserve work. A ticket can be ready while another holds the same file or protected folder.

Use `Lanes: auto` for independent work. Feature mode can use four lanes and careful mode can use two automatically. Each story holds one lane. Two or more independent stories can use separate lanes in the interactive conductor. Explicit counts remain authoritative. Older plans without a setting keep one lane. Run `python3 benchmarks/lane_replay.py` in a source checkout to compare four schedules without starting agents.

## Check the runner and map requirements

`skywrights run` checks the launcher, duplicate command settings and simple executable names before starting agents for a new task. It checks the selected plan configuration after approval. Dry runs never execute probes. A resume uses the existing session and checks.

Add a read-only `Preflight` command when readiness depends on the project. It runs in the host checkout with a one-minute timeout. Exit zero only if dependencies, fixtures and required services are ready. Include a sandbox probe in the command when workers need specific permissions such as loopback or local IPC. A host check alone cannot attest to worker permissions. No hook is required for existing projects.

```text
Preflight: ./tools/check-environment
Test: ./tools/test
Requirements: requests/export.md
Acceptance: ./tools/acceptance
Acceptance criteria: export, empty
```

The optional requirements file must be committed. For an individual task you can place the same lines directly in the task or ticket. For example, the file above could contain these two declarations.

```text
Requirement: export Download the filtered rows as CSV in the displayed order.
Requirement: empty Export the column headings when the table has no rows.
```

Copy the declarations into the feature spec. Each ID must appear in `Acceptance criteria`. The engine checks the declaration text against the source and requires evidence for each named criterion. `coverage: mapped` confirms those links, while `undeclared` means the feature relies on ordinary review. The project must still assert the actual behavior. Only use the shared `Requirements` setting when the same file applies to the plan being run.

## Verify acceptance before building

The initial `Acceptance:` command should exit 1 and show the unmet behavior. Supported plain Python output includes one assertion traceback or an all-failing unittest or pytest assertion summary. A missing module counts only when the approved plan names it exactly, for example `Acceptance missing: csv_export`. A silent failure, setup error or timeout returns the work to the tester. Any runner can implement the [generic verification contract](verification-contract.md). Mixed outcomes require a named report.

```text
Acceptance: `python3 plans/export/acceptance/run.py`
Acceptance criteria: export, empty
Acceptance existing: filters
```

Have the runner collect actual outcomes and print exactly one line like `FLOW-ACCEPTANCE {"passed":["filters"],"failed":["export","empty"]}`. Each ID must appear once. The final command must exit 0 and report all three IDs in `passed` with an empty `failed` array. Never count an error or a skipped check as a criterion failure. Use a separate exit code for a broken runner.

### Evidence after the build

For an unnamed suite, return exit code 0 and a passing unittest, pytest or Mocha summary. A custom assertion script can report structured counts or print `FLOW-ACCEPTANCE: PASS` after it has executed all required assertions. An empty response, zero tests, skipped checks, expected failures and failed summaries do not prove success. Named suites still require the exact JSON report described above.

See the [large repository benchmark](performance.md) for the cost of checking gate inputs. The gate fingerprints ignored local files before and after a check. It excludes Skywrights state, lane worktrees and Python bytecode caches. Up to 512 files and 8 MiB of contents can be compared for reuse. Above either limit, or with unreadable files or links, a fresh pass is recorded but cannot be reused.

## Block and specialist commands

| Command | Result |
|---|---|
| `skywrights blocks list` or `skywrights blocks get TYPE` | Discover block types or get one block's input schema, result schema and scaffold. |
| `skywrights blocks mode MODE` | Print the mode as a flow document. |
| `skywrights blocks validate FILE` or `skywrights blocks explain FILE` | Check a draft or inspect its dependency graph. |
| `skywrights blocks add-check FEATURE CHECK_ID --after tickets` | Preview a feature-wide check using an approved binding. Confirm the exact draft to commit it and continue the run. [Add a check during a run](block-flow.md#add-a-check-during-a-run). |
| `skywrights blocks profiles [FEATURE]` | List specialties by role, including a named plan’s custom profiles. |
| `skywrights blocks progress FEATURE` | Read active conductor work, specialist handoffs, verification attempts and the next action. |
| `skywrights blocks consultations FEATURE` | Read saved consultation questions, advice and human decisions. |
| `skywrights blocks replay FEATURE` | Read check attempts and accepted repairs in order. |
| `skywrights blocks propose FEATURE FILE`, `--approve DIGEST` or `--discard DIGEST` | Propose a [single step edit or full flow change](block-flow.md#change-a-running-flow), or answer a waiting proposal by its digest. Needs the `session` and `trust` keys of `SKYWRIGHTS_INTERNAL`. [Change a running flow](block-flow.md#change-a-running-flow). |
| `skywrights blocks diff FILE\|-` | Classify a flow against its mode's template: `none`, `stricter`, `scope`, `looser` or `forbidden`. |
| `skywrights blocks pending FEATURE` | List the decisions and the change waiting for an answer. |
| `skywrights blocks book [ID] [--markdown]` | Read the book of blocks: its chapters, one page, or all of it as the text of `guides/flow-book.md`. |

For a version 2 flow the conductor also takes two commands through the runner: `decide <step> prompt|<file> [lane]` prints a decision's prompt or records its pick (the reply's last line is `DECIDE: <option id> <reason>`), and `propose <file>|approval=<digest>|discard=<digest>` is what `blocks propose` runs. `next` prints `DECIDE <role> <ticket> <step>` when a fresh role must pick, and `ASK-HUMAN <ticket> <step>` when the user must. `FLOW_AUTO=1` on `start` marks the run unattended (as does `FLOW_DRIVER=agent`): an `ask_human` takes its default and a looser change is refused. [Route a run](block-flow.md#route-a-run)

`plan-steps [<brief>]` is a conductor command, run through the trusted runner: it prints the mode's pre-plan steps from its version 3 template, one `STEP <id> <type>` line each (the brainstorm, plan scouts, plan, plan review and approvals), for the mode in `SKYWRIGHTS_MODE`, the brief's `Mode:` line, the plan's `commands.md`, else `feature`. The skills follow those lines. `blocks list`, `blocks get` and `blocks mode` take `--version 1|2|3` (`blocks book` takes it too, and `--version 3` adds the program chapters). [Version 3](block-flow.md#version-3-the-flow-is-the-program)

The trusted conductor runs the approved build. The block CLI also inspects definitions and evidence. [Block CLI](block-flow.md) · [Consultations and replay](block-integrations.md)

## Commands

For [managed delivery](managed-delivery.md), use one input at a time. Review the [CI guide](ci.md) before approving or publishing.

```bash
skywrights run --ci --task "$TASK" --feature export --route auto --launcher claude
skywrights run --ci --ticket request.md --feature export --launcher codex
skywrights run --ci --plan plans/export --launcher claude --dry-run
skywrights run --ci --resume export --launcher claude
skywrights retro export --strict --format json
skywrights retro export --format markdown
skywrights publish --help
```

The first three commands show alternative starting points. Keep the same launcher and policy for subsequent attempts. `run --resume` continues an approved delivery. The standalone `resume` command below supports recovery after an upgrade or reset.

```bash
python3 scripts/flow.py <feature> start|reset [NN]          the conductor (the skill runs it; also plan-prompt, plan-review-prompt, plan-accept)
skywrights resume <feature> [NN] [--from <commit>] [--accept-code] [--dry-run]   carry on after an upgrade or a reset: keep where the ticket started; --accept-code accepts changed flow code, --dry-run only says what it would do (also flow.py <feature> resume)
SKYWRIGHTS_INTERNAL='{"trust":"<digest>","session":"<token>"}' skywrights drive <feature> [--launcher claude|codex|subagent] [--depth "<story> <action> ... <reason>"]... [--exit-codes] [--start | --from-state] [--print-timeout]   run the routine build loop by itself (`--depth` makes a `depth` call first, `--print-timeout` prints `CALL-TIMEOUT <seconds>` and exits), and print one `WAKE <reason>: <what to do>` line when the run needs the orchestrator ([the drive script](how-it-works.md#the-drive-script)). Every WAKE also writes `.skywrights/state/result-<feature>.json` (reason, text, tickets with their status, `eval`, `limit_reset`; no token or digest). `--exit-codes` gives each reason its own exit code: 0 `done`, 10 `ask-user`, 11 `replan`, 12 `stop`, 13 `limit`, 14 `time`, 15 `handoff`, 16 `launcher`, 17 any other. `--start` runs `start` itself (`"trust":"new"` in `SKYWRIGHTS_INTERNAL`, `FLOW_DRIVER=agent`) and `--from-state` reads the digest and token from `.skywrights/state/session-<feature>` (mode 0600), which drive keeps current with either flag or `SKYWRIGHTS_UNATTENDED=1`, so a script can run drive with no session around it
python3 scripts/flow.py <feature> depth <story> lighten <reason...> | add|remove second-reviewer|reviewer-commands <reason...>   change a story's review depth inside the safety floor, with a reason; prints `DEPTH <story> <from>-><to> <reason>` (the skill runs it through flow-trust.py; [orchestrator depth](speed.md#orchestrator-depth))
skywrights doctor <feature> [--trust <digest>]          where a run stands and the safe next command, read-only (also flow-status.py <feature> --doctor, the repo's own copy)
skywrights doctor <feature> --portable                  can this machine carry on the run (a fresh CI runner with .skywrights/state/ restored): state files, full history, the run's commits, no cut-off step, the session file, the digest; read-only, exits 1 when a row says FIX
skywrights config [<feature>] [--all]                   the mode and every setting a run will use, its value and where it came from, read-only (docs/modes.md)
python3 scripts/flow-status.py <feature> --lint --baseline <commit>   a plan repair against the plan at <commit>: inherited problems (shown, not blocking), new ones (exit 1), footprint moves
SKYWRIGHTS_INTERNAL='{"trust":"<digest>"}' python3 -I scripts/flow-trust.py <feature> --diagnose   why a digest does not match: ok, stale, changed or unknown; runs nothing
SKYWRIGHTS_INTERNAL='{"trust":"<digest|new>","session":"<token>"}' python3 -I scripts/flow-trust.py <feature> next|prompt|verdict <file>|fast on|off|mode <mode>   loop commands by hand, through the runner: prints TRUST <digest> first (no hash check, see below)
SKYWRIGHTS_INTERNAL='{"trust":"<digest>","session":"<token>"}' python3 -I scripts/flow-trust.py <feature> replan-prompt repair [answers]|repair-check   a plan repair through the runner: the planner's prompt (with the consultants' answers), then the inherited and new problems against the repair's baseline
python3 scripts/flow-status.py <feature>                  table of tickets and which are READY
python3 scripts/flow-status.py <feature> --next           path of the next ready ticket (exit 10 = done, 11 = stuck)
python3 scripts/flow-status.py <feature> --ready          every ready ticket, one per line (the same exit codes)
python3 scripts/flow-status.py <feature> --counts         one line of counts
python3 scripts/flow-status.py <feature> --check          cycles, missing blockers, missing Done when, unordered mentions
python3 scripts/flow-status.py <feature> --lint           --check plus: a check block (or `Check: none <why>`) on every ticket, a Test command
skywrights retro <feature> --report                     what a run did, from its log: builds, reviews, failed checks, stops, then plan vs reality per ticket
python3 scripts/flow-status.py <feature> --fix <diagnosis.md>   start plans/<feature>/ as one Type: fix ticket from the session's diagnosis (docs/fix.md)
skywrights retro <feature> --eval [--later]             record the run in plans/<feature>/eval.json, with your verdict (also: flow-status.py <feature> --eval)
skywrights retro [feature] --models [--launcher claude|codex|subagent] [--role ROLE]   preview assignments
skywrights retro <feature> --usage <role> <tokens> [<model>]   record the tokens one subagent used, for eval where no Claude Code transcript can be read (drive records its own agents)
skywrights retro <feature> --usage                      what the run recorded: tokens by role, model and ticket
skywrights mode-fit <feature> [set <mode>]              the drafted plan's MODE-FIT line; set rewrites its Mode: line
python3 scripts/flow-status.py <feature> --width          how many tickets can build at once, and why each waiting ticket waits
python3 scripts/flow-status.py <feature> --clean [--yes]  list (or delete) the brainstorm's spent files once the plan is accepted
python3 scripts/flow-status.py <feature> --mermaid        the ticket graph, coloured by status (add "plain" for none)
python3 scripts/flow-status.py <feature> --json           every ticket with status, blockers and readiness
python3 scripts/gate.py <feature>                         run Build, Test and Lint from commands.md
python3 scripts/floor-guard.py <feature> <NN> [base] [plan]   check a ticket's diff, run from the repo root (plan: the commit the plan is read at, after a repair)
```

`next`, `prompt` and `verdict` run directly stop with `STOP run the conductor through scripts/flow-trust.py, as the skill says`. Pass `"trust":"new"` in `SKYWRIGHTS_INTERNAL` on a first call, then the digest from the last `TRUST` line. Run by hand like this, nothing checks `flow-trust.py` itself, so it is for trying things out, not a protected run. The skills never run it this way: they start it through a loader line that first checks the file against the sha256 the skill pins, and stops with `flow-trust.py does not match this skill` if it differs (see `## Calling the conductor` in the skill). For a `--user` install the scripts are in `~/.skywrights/scripts/` (or `$SKYWRIGHTS_HOME/scripts/`).

The gate runs commands through `bash -o pipefail -c` on Linux and macOS. Any failing stage of a pipeline fails the pipeline. On Windows the gate uses `cmd.exe`. Choose a command that returns a nonzero exit code when any required check fails.

`flow-status.py` also understands the statuses `done`, `ready-for-agent`, `ready-for-human` and `closed`.

## Settings

Skywrights reads eight environment variables. Everything else is a plan line in `commands.md`, a [mode](modes.md) default or a flag of the command that needs it.

| Variable | Default | Meaning |
|---|---|---|
| `SKYWRIGHTS_HOME` | `~/.skywrights` | The personal install folder (`install --user`). |
| `SKYWRIGHTS_MODE` | unset | `fix`, `small`, `feature`, `careful` or `explore` ([modes](modes.md)): the run's mode, over the plan's `Mode:` line. |
| `SKYWRIGHTS_LAUNCHER` | `claude` | How the driver starts each agent: `claude` (headless Claude Code), `codex` (`codex exec`) or `subagent` (it starts nothing and wakes the orchestrator with `WAKE spawn`). `--launcher NAME` on the command line wins. |
| `SKYWRIGHTS_UNATTENDED` | off | `1` for a run nobody watches ([CI](ci.md)); `run --ci` sets it. Exit codes name the reason, and a `done` run is evaluated so `result-<feature>.json` names its `eval.json`. |
| `SKYWRIGHTS_DRIVE_MINUTES` | no limit | After this many minutes the driver hands back with `WAKE time` between steps, stopping an agent still running (its step is repeated). Set it below a CI job's time limit, leaving room for one gate run, so the job never cuts a conductor call in half. |
| `SKYWRIGHTS_ON_ASK_USER` | `stop` | With `SKYWRIGHTS_UNATTENDED=1`: `po` lets the product owner give the final answer when a ticket asks you. It is written under `## Consulted (user)` marked as an assumption, committed, logged `ASSUMPTION <ticket> <answer>`, and the run carries on; a PO that still says USER stops it. |
| `SKYWRIGHTS_ON_REPAIR` | `stop` | With `SKYWRIGHTS_UNATTENDED=1`: `allow` repairs the plan with no person when a ticket stops on a plan gap. The feature-planner repairs, `repair-check` must say OK, and a repair that relaxes a check is refused and undone. At most three repairs a run, one per ticket. |
| `SKYWRIGHTS_MODELS` | role policy | Override an individual role, for example `builder=sonnet,reviewer=sonnet`. |

Any `FLOW_*` variable stops every command with exit 2. It names the variables it found and points to [From 0.75 settings](#from-075-settings).

### Flags of `run` for a CI driver

A driver such as AI Teammate sets these with flags, not environment variables.

| Flag | Meaning |
|---|---|
| `--private-diagnostics DIR` | Write unredacted diagnostics for the operator to `DIR`, outside the repository. Agents and gate commands never see it. |
| `--tickets-per-session N` | Hand off after `N` tickets in one session. An agent driver otherwise never hands off. |
| `--plan-revisions` | Allow the planner's bounded revisions ([planning contract](planning-contract.md)). |
| `--plan-checklist` | Require the numbered plan review checklist. |
| `--plan-docs-fix` | With `--plan-checklist`, allow one read-only citation proposal when only check 10 fails. |
| `--claude-structured` | Ask Claude for structured replies. |

`run` always builds with one lane (`Lanes:` is ignored), and an unattended run always stops on a re-plan, because a re-plan needs a person. Neither has a setting.

### Plan lines that tune a run

| Line | Meaning |
|---|---|
| `Lanes:` | `auto` or `1` to `4`: tickets with disjoint `Touches:` build side by side in worktrees (not with relay). |
| `Gate:` | `each`, `batch N`, `end` or `off unsafe`: when the full gate and the review run. The mode picks without it. |
| `Gate timeout:` | Minutes each gate command and the smoke test may run (default `30`, `0` for no limit). The driver derives its per-call timeout from it: (3 x minutes + 5) x 60 seconds, 5700 by default, with 30 used when it is `0`. |
| `Agent timeout:` | Minutes one agent call may run, above `0`. The call's process group is killed and the run ends with `WAKE time` (exit 14); drive repeats the step on the next run. Without the line the [mode](modes.md#agent-time-limit) sets it: 60 for `careful`, 45 for `feature` and `explore`, 30 for `small` and `fix`. |
| `Smoke:` | Command run before every ticket; the run stops if it fails. |
| `Health:` | `off` skips the [code health](#code-health) report. |
| `Model policy:` | `economy`, `balanced` or `quality` ([model routing](model-routing.md)). |

### Settings a mode sets

A [mode](modes.md) fills these; there is no variable for them. `skywrights config <feature> --all` shows the value of each and where it came from.

| Setting | Meaning | Careful | Feature, explore | Small | Fix |
|---|---|---|---|---|---|
| `review` | when reviewers run: `ticket` (on every ticket), `story` (one per story, then one of the whole delivery) or `end` (one of the whole delivery, after the last ticket) | ticket | story | end | end |
| `reviewers` | `2` runs a quality and a ticket reviewer side by side on a ticket's review (not in lanes); only `ticket` reviews are per ticket | 2 | 1 | 1 | 1 |
| `base_gate` | `on` runs the whole gate once at the base, before the first ticket, and stops if it is red | on | on | off | off |
| `gate_full` | `1` runs the full Build, Test and Lint after every ticket, even with a `Quick:` line | 1 | unset | unset | unset |
| `fast` | `1` defers the reviews of tickets below level 3 to one feature review at the end | 0 | unset | 1 | unset |
| `small_lines` | most changed lines for the single review; `0` turns the single review off (built-in `60`) | 0 | 60 | 60 | 60 |
| `tickets_per_session` | tickets per session before `HANDOFF`; `0` never hands off (built-in `4`) | 3 | 4 | 6 | 4 |
| `scouts` | `off` lists no scouts before any phase | on | on | off | on |

The built-in values that no mode changes are two builds or reviews per step, three send-backs per ticket (a level 1 ticket: once), a single review for at most three files, and batches of five small tickets in `small`.

### The private channel

`SKYWRIGHTS_INTERNAL` is one environment variable holding a JSON object of text values. The engine fills it for its own child processes: the trusted runner, the conductor and the driver. It carries the session token and the trust digest because a child cannot be handed Python arguments and the token must not appear in a command line. The tests set it to steer one run (`lanes`, `dir`, `relay` and the other tuning keys). It is not a user setting: nothing in it is documented as one, and a key that is not read is ignored.

Keys the engine and its runner pass: `trust`, `session`, `takeover`, `trust_accept`, `invoke`, `auto`, `driver`, `trusted`, `trust_step`, `trust_step_state`, `role_dispatch`, `check_base`, `private_diagnostics`.

## From 0.75 settings

Every `FLOW_*` name of 0.75 and what replaced it. None is read: setting one stops the command with exit 2. "Removed" means it is no longer a user setting; the engine may still keep the value as a key of the private channel, which the tests use to steer one run.

| 0.75 | Now |
|---|---|
| `FLOW_MODE` | `SKYWRIGHTS_MODE` |
| `FLOW_PROFILE` | removed: `SKYWRIGHTS_MODE`, or `Mode:` in `commands.md` |
| `FLOW_LAUNCHER` | `SKYWRIGHTS_LAUNCHER` |
| `FLOW_UNATTENDED` | `SKYWRIGHTS_UNATTENDED` (`run --ci` sets it) |
| `FLOW_DRIVE_MINUTES` | `SKYWRIGHTS_DRIVE_MINUTES` |
| `FLOW_ON_ASK_USER` | `SKYWRIGHTS_ON_ASK_USER` |
| `FLOW_ON_REPAIR` | `SKYWRIGHTS_ON_REPAIR` |
| `FLOW_MODELS` | `SKYWRIGHTS_MODELS` |
| `FLOW_HOME`, `FEATURE_FLOW_HOME` | `SKYWRIGHTS_HOME` |
| `FLOW_ON_REPLAN` | removed: an unattended run always stops on a re-plan |
| `FLOW_REPAIR_MAX` | removed: three repairs a run |
| `FLOW_LANES` | `Lanes:` in `commands.md`; `run` always uses one lane |
| `FLOW_TICKETS_PER_SESSION` | the mode's default; `run --tickets-per-session N` |
| `FLOW_PRIVATE_DIAGNOSTICS` | `run --private-diagnostics DIR` |
| `FLOW_PLAN_REVISIONS` | `run --plan-revisions` |
| `FLOW_PLAN_CHECKLIST` | `run --plan-checklist` |
| `FLOW_PLAN_DOCS_FIX` | `run --plan-docs-fix` |
| `FLOW_CLAUDE_STRUCTURED` | `run --claude-structured` |
| `FLOW_GATE_TIMEOUT` | `Gate timeout:` in `commands.md` |
| `FLOW_GATE` | removed: only `Gate: off unsafe` in the approved `commands.md` turns the gate off |
| `FLOW_GATE_FULL`, `FLOW_REVIEWERS`, `FLOW_BASE_GATE`, `FLOW_FAST`, `FLOW_SCOUTS`, `FLOW_SMALL_LINES` | the mode sets them ([settings a mode sets](#settings-a-mode-sets)) |
| `FLOW_ROUND_REVIEW` | removed: the mode's `review` setting decides when reviewers run, and a `feature` run ends with one review of the whole delivery |
| `FLOW_BATCH`, `FLOW_MAX_RETRIES`, `FLOW_MAX_REVIEW_ROUNDS`, `FLOW_SMALL_FILES` | removed: the built-in values |
| `FLOW_RELAY`, `FLOW_DEPTH_LOCK` | removed |
| `FLOW_BUDGET` | removed: the conductor's `budget <minutes>` command |
| `FLOW_SMOKE` | `Smoke:` in `commands.md` |
| `FLOW_HEALTH` | `Health: off` in `commands.md` |
| `FLOW_PROGRESS` | removed: a progress line every 180 seconds |
| `FLOW_AGENT_TIMEOUT` | removed: 900 seconds |
| `FLOW_GATE_INPUTS` | removed |
| `FLOW_MODEL_POLICY` | `Model policy:` in `commands.md` |
| `FLOW_MODEL_PROVIDER`, `FLOW_MODEL_TIERS`, `FLOW_AVAILABLE_MODELS`, `FLOW_MODEL_ESCALATION` | the keys `model_provider`, `model_tiers`, `available_models`, `model_escalation` of the [private channel](#the-private-channel), for a host that is not Claude Code or Codex ([model routing](model-routing.md)) |
| `FLOW_DIR`, `FLOW_TICKETS` | removed: `plans/` and `tasks/` |
| `FLOW_ROUTE` | `run --route` |
| `FLOW_AUTO`, `FLOW_DRIVER`, `FLOW_TAKEOVER`, `FLOW_INVOKE`, `FLOW_TRUST`, `FLOW_SESSION`, `FLOW_TRUST_ACCEPT` | the [private channel](#the-private-channel) keys `auto`, `driver`, `takeover`, `invoke`, `trust`, `session`, `trust_accept` |
| `FLOW_TRUSTED`, `FLOW_TRUST_STEP`, `FLOW_TRUST_STEP_STATE`, `FLOW_ROLE_DISPATCH`, `FLOW_CHECK_BASE`, `FLOW_INTERNAL` | engine plumbing in the private channel (`FLOW_INTERNAL` is gone) |

## Project lines in commands.md

To share checks, commit `.skywrights/commands.md` at the repository root. Include a real `Test:` command. Older local installs may ignore this folder, in which case stage just this file with `git add -f .skywrights/commands.md`. Keep `.skywrights/state/` private.

With that file in place, omit `commands.md` from new plans and put each feature’s `Mode:` in its `spec.md`. If both omit the mode, a shared plan defaults to `feature`. An existing plan with its own `commands.md` continues to use that file alone. The engine never combines the two files.

A shared `Story <name>:` line sets the review depth only for plans containing that story. Every story used by a plan still needs a depth. Use distinct story names when two plans need different depths.

Migrate between runs. Compare the old plans’ commands and sensitive paths, resolve conflicting definitions and review the shared file. Keep any plan that requires different bindings on its existing configuration. To migrate a compatible plan, move its mode to `spec.md`, remove its local commands file, lint the plan and commit the reviewed change. Changing the shared file or the declared mode during a shared run stops it until the approved settings are restored.

Use one line each for `Build`, `Test`, `Lint`, `Typecheck`, `Security`, `Quick`, `Smoke`, `Setup`, `Run` and `Acceptance` when needed. Lint and the gate reject duplicate commands. To run multiple test suites, use a project command that checks all their exit codes. The parser removes the outer Markdown backticks and keeps backticks inside commands.

You can repeat `Check` for different commands, including several for the same path. In `Rules`, `Sensitive`, `Shared` and ticket `Touches` lists, commas and spaces separate entries. Quote paths containing either character.

```text
Rules: "docs/engineering standards.md", CONTRIBUTING.md
Sensitive: "shared components/", accounts/
Check shared components/: ./scripts/check-components
```

| Line | Example | Meaning |
|---|---|---|
| `Rules:` | `Rules: docs/standards.md, docs/architecture.md` | Repo files, comma separated, that hold the project's standards and architecture rules. The builder reads and follows them. Every reviewer reads them and ends each finding with the rule behind it, `(rule: <file>: <the rule>)`, or `(no rule)` for a general correctness issue; a real finding is never dropped for lack of a rule. `--lint` warns about a listed file that does not exist. |
| `Floorguard:` | `Floorguard: .skywrights/floorguard.json` | A JSON file, from the repo root, of the project's own [floor guard](plans-and-tickets.md) patterns. Each key, `SKIP`, `SUPPRESS`, `THRESHOLD` (searched in added lines), `DELETED_TEST` or `CONFIG` (searched in changed paths), holds a list of regular expressions that is added to the built-in patterns of that name; the built-in ones stay. The guard reads the file at the plan commit, and a change to it is a `config` finding. A missing or malformed file fails `--lint` and the guard with a message that says what is wrong. Example below. |
| `Python:` | `Python: python` | The interpreter in the prompts' script commands: the conductor writes `python3 scripts/flow-status.py ...` in a builder's, reviewer's, tester's or consultant's prompt as `python scripts/flow-status.py ...`, in the main folder and in lanes alike. Use it on a Windows host without a working `python3`. Without the line it stays `python3`. The planner's prompts come before `commands.md` exists, so they keep `python3`. |
| `Health:` | `Health: off` | Code health ([below](#code-health)). Without the line it is on whenever `pyrepnix` is on PATH. `off` skips it; any value but `on` or `off` fails `--lint`. |

A `Floorguard:` file for a C# / .NET project:

```json
{
  "SKIP": ["\\[(Ignore|Explicit)\\b", "\\bSkip\\s*=\\s*\"", "\\bAssert\\.(Ignore|Inconclusive)\\("],
  "SUPPRESS": ["#pragma\\s+warning\\s+disable", "\\bSuppressMessage\\b", "<NoWarn>"],
  "THRESHOLD": ["<Threshold>", "/p:Threshold="],
  "DELETED_TEST": ["[^/]Tests\\.cs$", "(^|/)[^/]*\\.Tests/"],
  "CONFIG": ["(^|/)Directory\\.Build\\.(props|targets)$", "(^|/)\\.editorconfig$", "(^|/)\\.globalconfig$",
             "\\.ruleset$", "\\.runsettings$", "(^|/)stylecop\\.json$"]
}
```

The run also stops on its own after a number of phases (`BUILD` and `REVIEW` hand-outs, the spec review and the quality review each counting as one, a single review counting as one) that grows with the ticket count, recomputed at every pick, so a loop of failures cannot go on forever.

## Code health

When [pyrepnix](https://github.com/hamilton-sky/pyrepnix) is on PATH (`pip install 'skywrights[health]'`, Python 3.10 or newer), a run reports whether it left the repository with fewer checks or new findings. skywrights never imports or installs it, and never runs `pyrepnix setup` or `fix`.

1. At a run's first `start`, `pyrepnix audit` records which checks the repo has (tests, lint, types, coverage, dependency audit and so on) in `.skywrights/state/flow-<feature>.health-start`, about a fifth of a second. A resume keeps the first one. The log says `HEALTH-START`.
2. At the end, before `DONE`, a second audit is compared with the first, and `pyrepnix check <category> --changed <start>` runs each check the repo has on the files the run changed, five minutes in all. Tests and coverage are left out: the gate already ran the suite. Findings in the changed files count as the run's; findings elsewhere (a whole-program tool such as mypy reports every file) are counted apart. The report goes to `flow-<feature>.health`, and the log says `HEALTH-END 6 -> 7 covered (+lint); 2 new finding(s) in changed files (lint 2)`.
3. A check the repo had at the start and lost by the end, such as a removed lint step or coverage threshold, **stops a `careful` run** before `DONE`. Put the check back, or allow it with `Floor: allow config, reason: <why>` in `commands.md`, then run `next` again. Other modes log `HEALTH-LOST` and go on.

`skywrights retro <feature> --eval` shows the report as a `code health:` line and a `health` block in `eval.json`, and an unattended run's `result-<feature>.json` has it as `health`, for the draft PR. A missing tool, an error or a timeout never stops a run; the report says what was not checked. `Health: off` in `commands.md` turns it off, and `skywrights config` shows whether it is on.

