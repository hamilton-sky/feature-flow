# Files are the truth

[← README](../README.md) · [Docs index](README.md)

Skywrights keeps approved plan files in Git and observed execution evidence in the local run checkpoint. Reports and status commands only show those files. They are never a second place where the plan lives. This page sets out that contract. A change that breaks it is a bug.

## Where each thing lives

| What | The file that holds it |
|---|---|
| The brainstorm: its type, scouts and team, the options, the pick | `.skywrights/state/brainstorm-<feature>.md` (git ignored), copied into `plans/<feature>/brainstorm.md` when the plan is accepted |
| The plan: spec, tickets, levels, `Touches:`, Done when | `plans/<feature>/spec.md`, `plans/<feature>/tasks/*.md` |
| The build setup: commands, mode, lanes, gate, checks | `plans/<feature>/commands.md` |
| Optional executable template, dependencies and check placement | `plans/<feature>/flow.json` |
| Specialty defaults, ticket overrides and custom focus topics | `commands.md`, ticket headers and optional `specialties.json` in the approved plan |
| Dispatched specialties and judged outcomes, named-check attempts and repairs | `.skywrights/state/flow-<feature>.state`, checked against the trusted runner’s local manifest when read as evidence |
| What the roles decided during the run, and why | `plans/<feature>/decisions.md` |
| What the run left for later | `plans/<feature>/followups.md` |
| Traps the builders found | `plans/<feature>/learnings.md` |
| What the run did, step by step | `.skywrights/state/flow-<feature>.log`, read by `skywrights retro --report` and `--eval` |
| The run's record and your verdict | `plans/<feature>/eval.json`, `eval-verdict.md` |

## The rules

1. **Everything shown is made from the files.** `flow-status.py` and `skywrights retro` (with `--report`) read the files and the run's log each time. Throw the output away and nothing is lost.
2. **Only the session writes the files, through named commands.** Each says what it wrote.
3. **What is not written is not decided.** A pick you never approved and a question nobody answered are not in the files. The session works from the files.
4. **One yes freezes the plan.** After it, nothing can change the plan or the build setup. Only a re-plan, with your own yes, can.
5. **Reality is read, never written.** `skywrights retro --report` is made from the tickets and the run's log (`CHANGED`, `FOOTPRINT-*`, `LEVEL-*`, `DECISION`, `FOLLOWUPS`, `REPLAN`, `REPAIR`). It shows what happened and decides nothing.

## Plan vs reality

After each build, the footprint check logs the paths the build changed (`CHANGED [...]`). For each ticket, `skywrights retro <feature> --report` puts these side by side:

- **Planned:** the ticket's `Touches:` line and its level, as you approved them.
- **Changed:** what the ticket's last build changed (the plan folder left out).
- **Differences:** paths changed outside `Touches:`, planned paths left untouched, a build sent back for leaving `Touches:`, an extra file the builder named, a level raised during review, rebuilds, questions a role decided (in `decisions.md`), findings left for later (in `followups.md`).
- **The plan itself:** how many times it was re-planned or repaired during the run.

This shows paths and decisions, not intent. It cannot say whether a change inside `Touches:` did what the ticket meant. That is the reviewer's job, and the Done when checks'.
