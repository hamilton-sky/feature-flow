# Brainstorming a feature

This page walks through a brainstorm from your side of the chat. The brainstorm is the first two of the guided flow's three stops; [guided-flow.md](guided-flow.md) walks through the whole run, up to the plan's yes and the build. The rules the session follows are in [guides/brainstorm.md](../guides/brainstorm.md); [Brainstorm before planning](#brainstorm-before-planning) below has every detail.

## When to brainstorm

Brainstorm when you know what you want but not how to build it: there are two real ways to do it, or you can't yet say what "done" looks like. Skip it for a small, clear change. The session also offers it on its own when an idea looks fuzzy, and it always brainstorms in `careful`.

## A brainstorm, step by step

In a Claude Code session in your repo (Codex: `$skywrights` instead of `/skywrights`):

```
/skywrights rate-limits brainstorm
```

1. **The start card.** When you name no type, the session asks whether you know the domain, the codebase, both, or are just exploring, and shows the setup it picked (the type, the scout levels and the helpers) in one line. "ok" takes it. Name a type yourself (`brainstorm learn`, `map`, `quick`, `explore`) to skip the card.
2. **Questions.** The session asks up to three, one at a time, and only what the code can't tell it: who it is for, what success looks like, what is off limits.
3. **A look around.** A scout reads how your code does the nearest thing today and which files would change. A web scout looks up prior art when the idea leans on an outside library or a known hard problem.
4. **Options.** Two or three ways to build it that really differ. Each one has a mermaid diagram, two or three pros and cons, a rough size and its risky areas. Helpers can weigh in: the architect, designer or product owner, a skeptic who attacks each option, and lenses (`positive`, `researcher`, `open-minded`, `artistic`, `ux`, `security`), limited to the ones the setup picked. Each idea a helper gave ends with its name in brackets (`[skeptic]`).
5. **The recommendation.** The session shows options in chat and recommends one.
6. **Your pick.** Pick one, mix two, change one or drop the brainstorm. The planner uses your choice to draft a plan for approval.

The brainstorm is saved as `.skywrights/state/brainstorm-<feature>.md` and committed with the plan as `plans/<feature>/brainstorm.md`. The planner builds the option you chose, and the plan reviewer fails a plan that builds a rejected one.

## Brainstorm before planning

When an idea is still fuzzy, the session can brainstorm it with you before it writes the brief: `/skywrights <feature> brainstorm`, always in `careful`, and offered on its own when there is no bar yet or there are two real ways to build it. It asks you up to three questions, one at a time, sends a scout to see how the code does the nearest thing today, then lays out two or three options, each with a mermaid diagram, its pros and cons, its size and its risky areas, and recommends one. Your pick and the brief share one yes.

**Brainstorm types.** A word after `brainstorm` says who the brainstorm is for, and the session suggests one when you name none (one question; "ok" takes its pick, and `auto` or `agent` take it without asking):

| Type | For when you | Code scouts | Web scouts | What changes |
|---|---|---|---|---|
| `standard` | know the domain and the codebase | normal | normal | nothing |
| `learn` | are new to the domain | light | deep | each idea is explained as it comes, and the brainstorm keeps a Glossary with a source for every term |
| `map` | know the domain, not this code | deep | light | up to three scouts map the repository first, each asking something different, into a Repo map |
| `quick` | know both and want it short | light | light | one or two options, one consultant, no skeptic and no lens |
| `explore` | are not sure it is worth building | light | normal | it ends in a Go or No-go Verdict; only a Go goes on to the brief |

`code=<level>` and `web=<level>` after the type set the scouts yourself: `off`, `light` (one scout, no codeintel), `normal`, or `deep` (as many as `careful` allows; before a build, the scouts ask as for a ticket one level higher). The type and the levels are header lines of the brainstorm (`Type: map`, `Scouts: web=off`), so the plan's and the build's scouts follow them after the plan is accepted. `Scouts: off` in `commands.md` still turns every scout off.

Read only helpers work for the session during a brainstorm: a code scout, a web scout, the architect, designer and product owner, `flow-skeptic`, who attacks each finished option so the session that wrote the options is not the one that judges them, and `flow-lens`, who looks at the options through one lens the session picks for the idea: `positive`, `researcher`, `open-minded`, `artistic`, `ux` or `security` ([guides/lenses/](../guides/lenses/)). Each gets its prompt from `brainstorm-prompt <helper> <question file>`, which counts them: `normal` allows 2 scouts, 1 web, 2 consultants, 1 skeptic and 2 lenses per brainstorm, `careful` 3, 2, 3, 1 and 3; the type and the scout levels change these as the table says. A `Helpers:` line in the brainstorm (`Helpers: po skeptic lens=ux`, or `none`) limits the helpers to the ones it names; a helper it leaves out is refused, and so is a line that picks more than the limits allow. Helpers never write the brainstorm and never ask you anything; the session does both. Where each pick fits in the run is in [The guided flow](guided-flow.md).

The result is `brainstorm.md` ([template](../guides/templates/brainstorm.md)), committed with the plan. The planner follows its chosen option and copies its diagram into `spec.md`, the plan reviewer fails a plan that builds a rejected option or leaves a risky area below level 3, and a re-plan keeps the choice. It is skipped in `fast`, for an import, and with `auto`; with `agent`, the driving agent picks, the file says `Picked by: agent`, and the eval records it.

## What has not been tried yet

The guided flow's stops and the Setup and Plan steps' choices have not had a field run yet. If you try it, [docs/field-run.md](field-run.md) says what to send back.
