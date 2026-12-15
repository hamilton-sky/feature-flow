# Feature Flow

**Plan a feature as small tickets, then let fresh agents build and check each one, while a script, not the agent, decides when it is done.** Works with Claude Code and Codex.

[![tests](https://github.com/hamilton-sky/feature-flow/actions/workflows/tests.yml/badge.svg)](https://github.com/hamilton-sky/feature-flow/actions/workflows/tests.yml)

[Quick start](#quick-start) · [How it works](https://github.com/hamilton-sky/feature-flow/blob/main/docs/how-it-works.md) · [Commands](#commands) · [Docs](https://github.com/hamilton-sky/feature-flow/blob/main/docs/README.md) · [Limits](#limits-and-status) · [What's new](https://github.com/hamilton-sky/feature-flow/blob/main/docs/releases.md)

You describe a feature in the chat. feature-flow turns it into a plan of small **tickets** (one reviewable change each, with its own "Done when" checks), and you approve the plan. In the same session, the conductor hands ready tickets to fresh builders. Independent review can happen on a ticket, at a checkpoint, or on the completed feature, depending on mode and risk. A Python script runs your build and tests itself, refuses work that weakens the checks, and decides what happens next. One command, `/feature-flow`, does all of it.

The five modes can also be inspected as typed block templates. An approved plan can add named checks and select different specialties for its builder, reviewer, tester, architect, designer and product owner. During a run the Build tab shows which specialist received the work and what the conductor accepted. [Full flow diagram and example](https://github.com/hamilton-sky/feature-flow/blob/main/docs/block-flow-lifecycle.md)

A version 2 flow can also route a run at the conductor's boundaries by measured facts, a fresh role's pick or your answer, and a run can propose a change to its own flow that a ratchet adopts, holds for your yes or refuses. Read the [routing guide](https://github.com/hamilton-sky/feature-flow/blob/main/docs/block-flow.md#route-a-run) and the generated [book of blocks](https://github.com/hamilton-sky/feature-flow/blob/main/guides/flow-book.md); a plan without `flow.json` runs as before.

A version 3 flow goes further: every step of a run is a block, the five modes are full documents, and the conductor's interpreter runs the document, so a flow can place the tester after a ticket or add a consult before a review within the floor. See [the version 3 flow](https://github.com/hamilton-sky/feature-flow/blob/main/docs/block-flow.md#version-3-the-flow-is-the-program).

A step of a version 3 flow can also carry a short `context` note for its agent; it is shown before you approve and never widens the step. See [context for an agent step](https://github.com/hamilton-sky/feature-flow/blob/main/docs/block-flow.md#version-3-the-flow-is-the-program).

**Is it for me?** Use it for a feature that touches several files and that you would split into a few pull requests anyway. Skip it for a one-line fix.

## Why use it

- **A second pair of eyes that was not in the room.** A fresh reviewer checks the ticket or the changes grouped for review using the approved scope and the diff. In one field run on a separate application repo (two features), all 7 problems the reviews flagged were real.
- **Done means your tests pass when the script runs them,** not when the agent says so. The script reads the repo, runs your build, test and lint commands, and runs each ticket's own checks.
- **It catches shortcuts.** Skipped or deleted tests, silenced lint, lowered thresholds, assertions that cannot fail, and edits outside the files a ticket said it would change all send the ticket back.
- **Approve the direction, then let the work proceed.** Builders and reviewers can consult specialists mid-run. A decision that changes what you asked for comes back to you.
- **One word says what kind of work it is.** The mode, `fix`, `small`, `feature`, `careful` or `explore`, sets how much review each ticket gets, and the session guesses it from your words. Tickets that touch different files can build side by side.
- **Every run leaves a record** of what it cost and what each check caught, so a trial on your repo gives you numbers, not an impression.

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
feature-flow install --user          # once, for every repo (Claude Code; add --agent codex or --agent all)
```

`--user` writes nothing into your repo. Claude Code on the web (claude.ai/code) cannot see a user install, so there install into the repo instead: `feature-flow install /path/to/repo`, then commit what it wrote with `git add --pathspec-from-file=.feature-flow/installed.txt` (or add `--private` to keep it out of git). `feature-flow uninstall` removes the install and never touches your plans. The plugin, a clone and every option are in [docs/install.md](https://github.com/hamilton-sky/feature-flow/blob/main/docs/install.md).

**Your first feature.** In your repo, in the agent, pick a short name for the feature (it becomes the folder `plans/csv-export/`):

```
/feature-flow csv-export          # Codex: $feature-flow csv-export
```

1. The session writes a short **brief** from your conversation (what, why, scope, how it will be checked). It includes the suggested mode and a one-line reason. Approve the brief or change the mode in the same reply.
2. A fresh planner drafts the tickets and a fresh plan reviewer checks them. You see the ticket order, checks and review result in chat. Your second yes commits the plan and starts the build.
3. The build runs ticket by ticket: build, checks, review, one commit per ticket. A ticket that fails goes back to its builder with the findings.
4. When every ticket passes, the run is done and you are asked a few questions for its record.

**What it costs.** Agent dispatches depend on the mode, review cadence and consultations. The two-ticket demo used about 23k output tokens and 2M cached input tokens on Sonnet. For a first try, pick a feature of 2 or 3 tickets.

**Where next:** [what a run looks like](#what-a-run-looks-like) · [choosing a mode](#modes) · [trying it on your own repo](https://github.com/hamilton-sky/feature-flow/blob/main/docs/field-run.md) · [all commands and settings](https://github.com/hamilton-sky/feature-flow/blob/main/docs/commands-and-settings.md)

## Commands

| | Claude Code | Codex |
|---|---|---|
| Plan a feature (no plan yet) | `/feature-flow csv-export` | `$feature-flow csv-export` |
| Plan and build what you just talked through | `/feature-flow` | `$feature-flow` |
| Build its tickets (a plan exists) | `/feature-flow csv-export` | `$feature-flow csv-export` |
| The same, asking nothing | `/feature-flow csv-export auto` | `$feature-flow csv-export auto` |
| Watch the graph, animated | `/feature-flow csv-export show` | `$feature-flow csv-export show` |
| Fix a bug: find the cause, then one checked ticket ([how](https://github.com/hamilton-sky/feature-flow/blob/main/docs/fix.md)) | `/feature-flow empty-export fix` | `$feature-flow empty-export fix` |
| Weigh ways to build it first | `/feature-flow csv-export brainstorm` | `$feature-flow csv-export brainstorm` |
| Small, clear change: one review at the end | `/feature-flow csv-export small` | `$feature-flow csv-export small` |
| Costly to get wrong: full checks and review per ticket | `/feature-flow csv-export careful` | `$feature-flow csv-export careful` |
| Not sure what to build yet | `/feature-flow csv-export explore` | `$feature-flow csv-export explore` |
| Another agent drives the session | `/feature-flow csv-export agent` | `$feature-flow csv-export agent` |

The same command plans when `plans/csv-export/` does not exist yet and builds when it does. After your second yes it commits the plan and goes straight on to building it; say so if you want it to stop after planning. The `feature-flow` command on your PATH also has `status`, `view`, `report`, `eval`, `doctor`, `resume`, `reset`, `import` and `uninstall` ([all of them](https://github.com/hamilton-sky/feature-flow/blob/main/docs/commands-and-settings.md)).

**When a run stops.** `feature-flow doctor csv-export` says where the run stands and the safe next command, and changes nothing. After an upgrade in the middle of a ticket, `feature-flow resume csv-export --dry-run` shows what carrying on would do; [docs/speed.md](https://github.com/hamilton-sky/feature-flow/blob/main/docs/speed.md#when-a-run-stops) has every case.

## What a run looks like

For a clear feature, both planning decisions fit in chat. For example, if you ask to add a CSV export to an existing report, the session might say “I suggest `feature` because the export needs a download action and a CSV formatter.” You can approve the brief in that reply. When the plan is ready, you see what will run and what counts as done before you approve the build.

If you want to compare designs, ask for a brainstorm. Its guided flow adds setup and an options pick before plan approval. You can also ask for the plan as a Forkboard page.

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

## Modes

| Mode | Use it for |
|---|---|
| `fix` | one bug with one cause: a failing test first, then the fix, one reviewer |
| `small` | a clear change: tickets in batches, one review of the whole feature at the end |
| `feature` | most work, and the default: the quick checks after every ticket, the full tests and one review every 3 tickets, two reviewers side by side |
| `careful` | code where a wrong "done" is expensive: the full test suite and two reviewers for every ticket |
| `explore` | an idea you are not sure of yet: a brainstorm first, then built as `feature` |

Name one in the command (`/feature-flow csv-export careful`), or let the session suggest one with the brief. You can change it on the plan's yes. A level 3 ticket keeps its own review in every mode. [docs/modes.md](https://github.com/hamilton-sky/feature-flow/blob/main/docs/modes.md) has what each mode sets. When the full checks run can also be set on its own, every ticket or every few tickets, and tickets that touch different files can build side by side. [docs/speed.md](https://github.com/hamilton-sky/feature-flow/blob/main/docs/speed.md) covers all of it. `feature-flow config <feature>` shows the mode and every setting a run will use, and where each came from.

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

## Limits and status

- **Tripwires, not a security boundary.** The checks catch accidents and lazy shortcuts by an agent. A determined agent that controls the session could still get around them.
- **The review verdict is relayed by the session.** The script reads `REVIEW: PASS` or `FAIL` from the reply it is handed and cannot prove it was passed on unedited.
- **The floor guard is pattern matching.** It can miss a test made trivially true by other means, and it can raise false alarms.
- **A plan can be wrong and still pass.** The second yes is yours.
- The offline suite runs on Linux, macOS and Windows. Field evidence includes Claude Code runs on the author's repositories, a two-ticket Codex run on a separate application, and a macOS installation of the published Claude plugin. A full Windows run with a real agent and independent operator feedback remain open. [Field trials](https://github.com/hamilton-sky/feature-flow/blob/main/docs/field-run.md)

[docs/limits.md](https://github.com/hamilton-sky/feature-flow/blob/main/docs/limits.md) says what is protected during a run and what is not. [docs/contributing.md](https://github.com/hamilton-sky/feature-flow/blob/main/docs/contributing.md) has what is tested in detail.

## Documentation

| Page | Read it when |
|---|---|
| [Install](https://github.com/hamilton-sky/feature-flow/blob/main/docs/install.md) | you want the plugin, a clone, a private install, or to upgrade |
| [A guided run](https://github.com/hamilton-sky/feature-flow/blob/main/docs/guided-flow.md) · [Brainstorm](https://github.com/hamilton-sky/feature-flow/blob/main/docs/brainstorm.md) | you want to see each stop and the review page |
| [How it works](https://github.com/hamilton-sky/feature-flow/blob/main/docs/how-it-works.md) · [Plans and tickets](https://github.com/hamilton-sky/feature-flow/blob/main/docs/plans-and-tickets.md) | you want the checks, the roles and the files in detail |
| [Speed and long runs](https://github.com/hamilton-sky/feature-flow/blob/main/docs/speed.md) · [Scouts and helper agents](https://github.com/hamilton-sky/feature-flow/blob/main/docs/helpers.md) | you want to tune a run |
| [Commands and settings](https://github.com/hamilton-sky/feature-flow/blob/main/docs/commands-and-settings.md) | you need a script command or a `FLOW_` setting |
| [Trying it on your repo](https://github.com/hamilton-sky/feature-flow/blob/main/docs/field-run.md) · [Releases](https://github.com/hamilton-sky/feature-flow/blob/main/docs/releases.md) | you are running a trial, or want to know what changed |

The full list is in [docs/README.md](https://github.com/hamilton-sky/feature-flow/blob/main/docs/README.md).

## Contributing and license

The tests are offline and call no model: `bash tests/run.sh` and `python3 -m unittest discover -s tests/py`. [docs/contributing.md](https://github.com/hamilton-sky/feature-flow/blob/main/docs/contributing.md) has the rest, and how a release reaches PyPI. MIT licensed, see `LICENSE`.
