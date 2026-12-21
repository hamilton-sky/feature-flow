# Feature Flow

**Turn a feature request into small tickets with runnable checks.** Feature Flow coordinates builders and independent reviewers in Claude Code and Codex.

[![tests](https://github.com/hamilton-sky/feature-flow/actions/workflows/tests.yml/badge.svg)](https://github.com/hamilton-sky/feature-flow/actions/workflows/tests.yml)

[Quick start](#quick-start) · [Managed delivery](https://github.com/hamilton-sky/feature-flow/blob/main/docs/managed-delivery.md) · [How it works](https://github.com/hamilton-sky/feature-flow/blob/main/docs/how-it-works.md) · [Commands](#commands) · [Docs](https://github.com/hamilton-sky/feature-flow/blob/main/docs/README.md) · [Limits](#limits-and-status) · [What's new](https://github.com/hamilton-sky/feature-flow/blob/main/docs/releases.md)

Describe the change and approve the plan in chat. You can stay there for the whole run. Feature Flow runs your tests, sends failures back to the builder and pauses when it needs a decision.

For a first run, pick a change you can split into two or three tickets. A direct session is usually a better starting point for a one-line fix. [See the paired benchmark](https://github.com/hamilton-sky/feature-flow/blob/main/docs/paired-benchmark.md) for the time, tokens and completion rates we measured on two small tasks.

For an existing issue, run `feature-flow run --ticket request.md --launcher codex` from a clean, trusted checkout. Add `--ci` for unattended execution. A required decision returns exit code 10. See [routing and direct verification](https://github.com/hamilton-sky/feature-flow/blob/main/docs/routing.md) and [CI retrospectives](https://github.com/hamilton-sky/feature-flow/blob/main/docs/retro.md).

## Quick start

**See it first, in 30 seconds.** From a clone (needs `bash`), with no agent and no setup:

```bash
git clone https://github.com/hamilton-sky/feature-flow.git && cd feature-flow
bash examples/demo.sh --open        # the animated ticket graph of a made-up project
```

**Before your first run.** You need `git`, Python 3.9 or later, and Claude Code or Codex. In the repo you want to work on:

- Work on a branch you can throw away (`git switch -c try-feature-flow`): the builder edits files, runs shell commands and commits after each ticket.
- Start from a clean tree, with build output in `.gitignore`: the run stops if the tree is dirty after a ticket.
- Have a test command that exits non zero when a test fails. A suite that runs in about a minute is best.

**Install.** With [uv](https://docs.astral.sh/uv/) (or `pipx install feature-flow-cli`):

```bash
uv tool install feature-flow-cli
feature-flow install --user --agent all   # installs for both Claude Code and Codex
```

`--user` writes nothing into your repo. Claude Code on the web (claude.ai/code) cannot see a user install, so there install into the repo instead: `feature-flow install /path/to/repo`, then commit what it wrote with `git add --pathspec-from-file=.feature-flow/installed.txt` (or add `--private` to keep it out of git). `feature-flow uninstall` removes the install and never touches your plans. The plugin, a clone and every option are in [docs/install.md](https://github.com/hamilton-sky/feature-flow/blob/main/docs/install.md).

**Lean engine.** CI and controllers that only need the decide, dispatch, verify and record loop can build an engine-only wheel from a clone (`python tools/build_engine.py`). It has no installer, Forkboard, pages, importers or MCP host, and it lays out its own pinned runner on first use. It is an alternative to the full install, not a companion: see [Profiles](https://github.com/hamilton-sky/feature-flow/blob/main/docs/install.md#profiles) and the [integration contract](https://github.com/hamilton-sky/feature-flow/blob/main/docs/integration-contract.md).

**Your first feature**

1. **Describe the change** in Claude Code or Codex. For example, “Add a CSV download to the monthly report. Keep the current filters and column order.” Send `/feature-flow` in Claude Code or `$feature-flow` in Codex in the same chat. Feature Flow picks a short name, or you can give one like `csv-export`.
2. **Approve the plan** in chat. Check the scope, assumptions and how the result will be tested. Say yes to commit the plan and build, ask for changes or cancel. A later scope change or blocked engineering decision can require another review.
3. **Read the result** in chat. Feature Flow schedules the work, runs checks, handles reviews and reports what changed, what passed and anything left to resolve. It pauses for decisions that affect scope or risk.

You can do all three steps without opening Forkboard or the dashboard. Ask for a live view if you want one. Feedback is optional.

**What it costs.** Agent dispatches depend on the mode, review cadence and consultations. The two-ticket demo used about 23k output tokens and 2M cached input tokens on Sonnet. For a first try, pick a feature of 2 or 3 tickets.

**Where next:** [what a run looks like](#what-a-run-looks-like) · [choosing a mode](#modes) · [trying it on your own repo](https://github.com/hamilton-sky/feature-flow/blob/main/docs/field-run.md) · [all commands and settings](https://github.com/hamilton-sky/feature-flow/blob/main/docs/commands-and-settings.md)

## Managed delivery in CI

Use `feature-flow run --ci` to give a pipeline an explicit decision at each step. The [17-phase architecture](https://github.com/hamilton-sky/feature-flow/blob/main/docs/managed-delivery.md) follows a request through routing, approval, verification, recovery, reporting and optional draft publication.

| When | What to do |
| --- | --- |
| Start | From a clean branch run `feature-flow run --ci --ticket request.md --feature csv-export --launcher claude`. Save the JSON and process exit privately. |
| Approval needed | Review the proposed plan and effective checks. Repeat the same request with `--approve "$APPROVED_DIGEST"`. A clarification also returns 10, so inspect the status first. |
| Ticket or time handoff | Restore the same commit and private state. Run `feature-flow doctor csv-export --portable`, then `feature-flow run --ci --resume csv-export --launcher claude`. |
| Inspect an attempt | Use `feature-flow retro csv-export --strict --format json` or `--format markdown`. The report can describe a pause or failure. |
| Publish | Check the original result, exit, approved scope and exact revision with `feature-flow publish`. A trusted job can push the branch, check project CI and request a draft. |

The [CI guide](https://github.com/hamilton-sky/feature-flow/blob/main/docs/ci.md) includes approval and publication commands. The [ai-teammate controller](https://github.com/hamilton-sky/ai-teammate) provides a supervised Baatra example alongside its general Claude workflow. Keep checkpoints private. Independent project CI and human review remain essential.

## Modes

The CLI uses `--route auto` to select a path. `quick` handles a low-risk edit within a fixed file scope and returns verification for that scope. `explore` pauses for discovery before deciding how to implement the work. The skill also offers the following modes.

| Mode | Use it for |
|---|---|
| `fix` | one bug with one cause: a failing test first, then the fix, one reviewer |
| `small` | a clear change: tickets in batches, one review of the whole feature at the end |
| `feature` | most work, and the default: the quick checks after every ticket, the full tests and one review every 3 tickets, two reviewers side by side |
| `careful` | code where a wrong "done" is expensive: the full test suite and two reviewers for every ticket |
| `explore` | an idea you are not sure of yet: a brainstorm first, then built as `feature` |

Name one in the command (`/feature-flow csv-export careful`), or let Feature Flow choose one and explain why in the plan. You can change it before approving. A level 3 ticket keeps its own review in every mode. [docs/modes.md](https://github.com/hamilton-sky/feature-flow/blob/main/docs/modes.md) has what each mode sets. When the full checks run can also be set on its own, every ticket or every few tickets, and tickets that touch different files can build side by side. [docs/speed.md](https://github.com/hamilton-sky/feature-flow/blob/main/docs/speed.md) covers all of it. `feature-flow config <feature>` shows the mode and every setting a run will use, and where each came from.

## Commands

| | Claude Code | Codex |
|---|---|---|
| Plan a feature (no plan yet) | `/feature-flow csv-export` | `$feature-flow csv-export` |
| Plan and build what you just talked through | `/feature-flow` | `$feature-flow` |
| Build its tickets (a plan exists) | `/feature-flow csv-export` | `$feature-flow csv-export` |
| Use the skill’s automatic decision policy | `/feature-flow csv-export auto` | `$feature-flow csv-export auto` |
| Watch the graph, animated | `/feature-flow csv-export show` | `$feature-flow csv-export show` |
| Fix a bug: find the cause, then one checked ticket ([how](https://github.com/hamilton-sky/feature-flow/blob/main/docs/fix.md)) | `/feature-flow empty-export fix` | `$feature-flow empty-export fix` |
| Weigh ways to build it first | `/feature-flow csv-export brainstorm` | `$feature-flow csv-export brainstorm` |
| Small, clear change: one review at the end | `/feature-flow csv-export small` | `$feature-flow csv-export small` |
| Costly to get wrong: full checks and review per ticket | `/feature-flow csv-export careful` | `$feature-flow csv-export careful` |
| Not sure what to build yet | `/feature-flow csv-export explore` | `$feature-flow csv-export explore` |
| Another agent drives the session | `/feature-flow csv-export agent` | `$feature-flow csv-export agent` |

The same command plans when `plans/csv-export/` does not exist yet and builds when it does. Approval commits the plan and starts the build unless you ask to stop after planning. The `feature-flow` command on your PATH also has `status`, `view`, `report`, `eval`, `doctor`, `resume`, `reset`, `import` and `uninstall` ([all of them](https://github.com/hamilton-sky/feature-flow/blob/main/docs/commands-and-settings.md)).

**When a run stops.** `feature-flow doctor csv-export` says where the run stands and the safe next command, and changes nothing. After an upgrade in the middle of a ticket, `feature-flow resume csv-export --dry-run` shows what carrying on would do; [docs/speed.md](https://github.com/hamilton-sky/feature-flow/blob/main/docs/speed.md#when-a-run-stops) has every case.

For a managed CI checkpoint use `feature-flow run --ci --resume`. The standalone `feature-flow resume` command above is for recovery and upgrades.

## What a run looks like

For the CSV example, you might see this in chat.

> I’ll add a download button and export only the filtered rows in the current column order. I’ll use `small` because this change is local to the report and has existing tests. I’ll test the filters, column order and an empty report, then run the suite and a final review. May I commit the plan and start building?

**Forkboard and the dashboard are optional.** Ask “What’s running, and do you need anything from me?” in chat. For a quick update in another terminal, run `feature-flow status csv-export` from the repo.

- **Watch the tickets.** Run `feature-flow view csv-export --watch` for the live graph. Use **Now** after replay to return to the latest snapshot.
- **Review the plan or compare designs.** Ask the agent to open the live review page for `csv-export`. Forkboard powers this page and comes with Feature Flow. For design alternatives, ask for a brainstorm before planning.

The page’s **Build** tab and the graph show the last recorded action, why it matters and what comes next. A question or failed check takes priority over routine activity.

![The page at stop 3: the Plan step with the ticket graph, how many tickets can build at once and why 04 waits, and a table of each ticket's level, review and paths](https://raw.githubusercontent.com/hamilton-sky/feature-flow/main/docs/images/guided-plan.png)

[docs/guided-flow.md](https://github.com/hamilton-sky/feature-flow/blob/main/docs/guided-flow.md) walks through a run from your side of the chat, with a picture of each stop. [docs/brainstorm.md](https://github.com/hamilton-sky/feature-flow/blob/main/docs/brainstorm.md) covers the brainstorm and its review page.

## How each ticket is checked

```
builder subagent builds the ticket and commits
  → gate: your Build, Test and Lint commands, run by the script
  → floor guard: tests skipped or deleted? checks silenced? thresholds lowered?
  → footprint: only the files the ticket said it would change
  → Done when: the ticket's own check commands, run by the script
  → a fresh reviewer, who sees the ticket and the diff only
  → next ticket
any failure → back to the builder with the findings, a few rounds at most, then the run stops for you
```

Every check but the review is a script, not an agent, so a builder cannot talk its way past it. The **gate** is your own commands from the plan's `commands.md`. The **floor guard** reads the diff for work that weakens the checks. A ticket marked `Test first: yes` must also show a failing test commit before the code. With the `standard` and `fast` profiles, the full test suite and the review of level 1 and 2 tickets wait for a checkpoint every few tickets (or the end), and a failure there is traced back to the one ticket that caused it.

Each ticket has a **level**, set by the planner and approved by you with the plan. The script can raise it from what the diff touches, and nobody but you can lower it.

- **Level 1, light:** tests, docs, prompt text. One review, one rework round.
- **Level 2, standard:** ordinary feature code. One review, spec checklist first.
- **Level 3, boundary:** auth, money, data loss, anything a hostile caller can reach. The review also probes every input as an attacker would.

[docs/how-it-works.md](https://github.com/hamilton-sky/feature-flow/blob/main/docs/how-it-works.md) has the full flow, the agent roles and what the script checks and what it trusts. [docs/plans-and-tickets.md](https://github.com/hamilton-sky/feature-flow/blob/main/docs/plans-and-tickets.md) has the plan's files and the ticket format.

## Optional extras

| Extra | What it does |
|---|---|
| [Brainstorm](https://github.com/hamilton-sky/feature-flow/blob/main/docs/brainstorm.md) | weighs two or three ways to build it, on a review page with diagrams you can edit and share |
| [Local live page](https://github.com/hamilton-sky/feature-flow/blob/main/docs/brainstorm.md#local-live-page-with-codex) | the same live page without Claude artifacts: `feature-flow brainstorm-page csv-export --serve <dir> --port 0` serves it on your machine, for Codex or any agent |
| [Acceptance tests](https://github.com/hamilton-sky/feature-flow/blob/main/docs/helpers.md#acceptance-tests-the-tester) | a tester writes tests from the spec before any code; builders cannot change them |
| [Ask the architect, designer or PO](https://github.com/hamilton-sky/feature-flow/blob/main/docs/helpers.md#questions-for-the-architect-designer-or-product-owner) | agents answer design and product questions before they reach you |
| [Read-ahead helpers](https://github.com/hamilton-sky/feature-flow/blob/main/docs/helpers.md#scouts) | cheap agents read the code and the web ahead of each step; codeintel can join them |
| [Side by side](https://github.com/hamilton-sky/feature-flow/blob/main/docs/speed.md#tickets-side-by-side-lanes) | tickets that touch different files build at the same time, in their own worktrees |
| [Time budget](https://github.com/hamilton-sky/feature-flow/blob/main/docs/speed.md#a-time-budget) | switches to fast mode by itself when the run takes too long |
| [Import a plan](https://github.com/hamilton-sky/feature-flow/blob/main/docs/plans-and-tickets.md#starting-from-spec-kit-or-openspec) | builds what Spec Kit or OpenSpec planned |
| [Graph view](https://github.com/hamilton-sky/feature-flow/blob/main/docs/how-it-works.md#see-the-graph) | an animated page of the tickets, with a replay of the run |
| [Run record](https://github.com/hamilton-sky/feature-flow/blob/main/docs/field-run.md#recording-a-run-eval) | `eval.json`: cost, time, and what each check caught |
| [Long features](https://github.com/hamilton-sky/feature-flow/blob/main/docs/speed.md#long-features-and-handoff) | moves to a fresh session every few tickets and picks up where it stopped |
| [Recovering a stopped run](https://github.com/hamilton-sky/feature-flow/blob/main/docs/speed.md#when-a-run-stops) | `doctor` names the safe next step; `resume` carries on after an upgrade or a reset; a plan repair is checked against the plan it started from |

## Advanced Block Flow

The five modes work without a `flow.json` file. To customize a plan, start with the [flow diagram and example](https://github.com/hamilton-sky/feature-flow/blob/main/docs/block-flow-lifecycle.md). The [book of blocks](https://github.com/hamilton-sky/feature-flow/blob/main/guides/flow-book.md) lists the templates, named checks and agent specialties.

- **Version 2** adds [routing](https://github.com/hamilton-sky/feature-flow/blob/main/docs/block-flow.md#route-a-run). Measured results, a fresh reviewer or your answer can determine the next step. A proposed change can require your approval.
- **Version 3** lets you [arrange the steps](https://github.com/hamilton-sky/feature-flow/blob/main/docs/block-flow.md#version-3-the-flow-is-the-program) within the required checks. For example, place a consultation before review or a tester after a ticket. You can attach a short `context` note to an agent step or ask the orchestrator to [change one step during a run](https://github.com/hamilton-sky/feature-flow/blob/main/docs/block-flow.md#change-a-running-flow). You see the note before approval and it grants no additional permissions.

## Limits and status

- **Tripwires, not a security boundary.** The checks catch accidents and lazy shortcuts by an agent. A determined agent that controls the session could still get around them.
- **The review verdict is relayed by the session.** The script reads `REVIEW: PASS` or `FAIL` from the reply it is handed and cannot prove it was passed on unedited.
- **The floor guard is pattern matching.** It can miss a test made trivially true by other means, and it can raise false alarms.
- **A plan can be wrong and still pass.** Check that the plan tests the outcome you care about before you approve it.
- The offline suite runs on Linux, macOS and Windows. Field evidence includes Claude Code runs on the author's repositories, a two-ticket Codex run on a separate application, and a macOS installation of the published Claude plugin. A full Windows run with a real agent and independent operator feedback remain open. [Field trials](https://github.com/hamilton-sky/feature-flow/blob/main/docs/field-run.md)

[docs/limits.md](https://github.com/hamilton-sky/feature-flow/blob/main/docs/limits.md) says what is protected during a run and what is not. [docs/contributing.md](https://github.com/hamilton-sky/feature-flow/blob/main/docs/contributing.md) has what is tested in detail.

## Documentation

| Page | Read it when |
|---|---|
| [Managed delivery](https://github.com/hamilton-sky/feature-flow/blob/main/docs/managed-delivery.md) · [CI](https://github.com/hamilton-sky/feature-flow/blob/main/docs/ci.md) · [Retro](https://github.com/hamilton-sky/feature-flow/blob/main/docs/retro.md) | you need the decision flow, checkpoints, JSON evidence or a verified draft |
| [Install](https://github.com/hamilton-sky/feature-flow/blob/main/docs/install.md) | you want the plugin, a clone, a private install, or to upgrade |
| [A guided run](https://github.com/hamilton-sky/feature-flow/blob/main/docs/guided-flow.md) · [Brainstorm](https://github.com/hamilton-sky/feature-flow/blob/main/docs/brainstorm.md) | you want to see each stop and the review page |
| [How it works](https://github.com/hamilton-sky/feature-flow/blob/main/docs/how-it-works.md) · [Plans and tickets](https://github.com/hamilton-sky/feature-flow/blob/main/docs/plans-and-tickets.md) | you want the checks, the roles and the files in detail |
| [Speed and long runs](https://github.com/hamilton-sky/feature-flow/blob/main/docs/speed.md) · [Scouts and helper agents](https://github.com/hamilton-sky/feature-flow/blob/main/docs/helpers.md) | you want to tune a run |
| [Commands and settings](https://github.com/hamilton-sky/feature-flow/blob/main/docs/commands-and-settings.md) | you need a script command or a `FLOW_` setting |
| [Trying it on your repo](https://github.com/hamilton-sky/feature-flow/blob/main/docs/field-run.md) · [Releases](https://github.com/hamilton-sky/feature-flow/blob/main/docs/releases.md) | you are running a trial, or want to know what changed |

The full list is in [docs/README.md](https://github.com/hamilton-sky/feature-flow/blob/main/docs/README.md).

## Contributing and license

The tests are offline and call no model: `bash tests/run.sh` and `python3 -m unittest discover -s tests/py`. [docs/contributing.md](https://github.com/hamilton-sky/feature-flow/blob/main/docs/contributing.md) has the rest, and how a release reaches PyPI. MIT licensed, see `LICENSE`.
