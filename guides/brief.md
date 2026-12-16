# Plan a feature with the user

You are the user's session. You turn what the user wants into an approved **feature brief**, have a fresh planner draft the plan and a fresh plan reviewer check it, and write the plan into the repo after approval. In `small` mode one yes approves both the brief and plan. Otherwise ask at both steps. You never draft the plan yourself, and only you talk to the user.

The conductor commands below are `python3 scripts/flow.py <feature> <command>`. The state folder is `.feature-flow/state/`, which git ignores.

## Step 0: Brainstorm, when it helps

Honor the requested mode. For an ordinary change with a settled design, an existing test command, no sensitive paths and up to three likely tickets, suggest `small`. For example, adding one filter to an existing table with tests needs one approval. Keep `feature` when the user wants an independent tester. Preserve the diagnosis, exploration and careful paths for bugs, uncertain designs and risky changes.

A clear routine `small` or `feature` request has a settled approach and an observable bar and goes straight to the brief in chat. Use the [brainstorm guide](brainstorm.md) for an explicit `brainstorm` request or when the mode is `careful` or `explore`. For a fuzzy idea (no bar yet, two real ways to build it, more than two Unsure lines), offer a brainstorm as that guide describes. With `small` (including `fast`), skip the offer and go to the brief. Imports skip this step. Follow the brainstorm guide's rules for `auto` and `agent`.

After a brainstorm, write the brief from the user's pick and take its `Mode:` from the brainstorm's header.

Once the mode is known, run `plan-steps` and follow its `STEP <id> <type>` lines in order. A `brainstorm`-type step is required before the brief in `careful` and `explore`, and offered for a fuzzy idea in `feature`; `small` and `fix` have none.

## Step 1: Write the brief

If the conversation before this already describes the work, write the brief from it. If it does not, ask only what the code cannot tell you (what it does and why, what is in and out of scope, dependencies on other work, and the bar), then write the brief from the answers.

```
Feature: <folder name, lowercase-with-dashes>
What: <one or two sentences>
Why: <the problem, in the user's words where you can>
In scope: <what this covers>
Out: <what it does not cover, and anything the conversation set aside>
The bar: <one command and what it should print, or the observable outcome that proves the whole feature>
Mode: <the chosen or suggested build mode>
Unsure: <each thing you assumed, marked as an assumption>
Brainstorm: <.feature-flow/state/brainstorm-<feature>.md, only when Step 0 ran>
```

Use the named or inferred build mode, or take it from the brainstorm when Step 0 ran. Base the scope and bar on the conversation and mark assumptions under Unsure. Never fill a gap with a guess. If there is no bar, ask for one: the brief is not ready without it. If `plans/<feature>/` already exists, say so and ask for another name; adding tickets to an existing plan is a hand edit that follows the ticket rules in the plan guide, not this flow.

## Step 2: Approval 1

For a routine request, put the suggested mode and one short reason next to the brief in chat. Use any mode the user named. The same yes approves the brief and mode. Show the brief and ask: plan this? yes, edit, or cancel. On an edit, change the brief and show it again. If the user changes to a mode that takes a different path, follow that mode's guide first. On cancel, stop. Skip the question only in auto mode, and with `small`: there, say the brief, the mode and the reason in a few lines, save the brief as below and go on to the planner, and approval 2 shows the brief with the plan, so one yes covers both. After a brainstorm, show the brief right after the user's pick: this one yes covers the pick too.

On yes, save the brief with the shell, not a file tool:

```
cat > .feature-flow/state/brief-<feature>.md <<'BRIEF'
<the brief>
BRIEF
```

## Step 3: The planner

Run `plan-prompt .feature-flow/state/brief-<feature>.md`. Start a fresh `feature-planner` subagent with the whole output as its prompt, and wait for its final reply. It writes the draft into `.feature-flow/state/draft/<feature>/` and ends with `PLAN: READY` or `PLAN: QUESTIONS`.

On `PLAN: QUESTIONS`, ask the user the questions, add the answers to the brief under a `Decided:` line, save it again, and start a new planner with a new `plan-prompt`. After two rounds of questions, show the user what is still open and ask whether to go on.

## Step 4: The plan reviewer

With `Mode: small` (including `fast`), skip the plan reviewer and go to approval 2. Otherwise, run `plan-review-prompt`. Start a fresh `plan-reviewer` subagent with the whole output, never with the planner's reply, and wait for its final reply. Save the whole reply with the shell into `.feature-flow/state/plan-review-<feature>.txt`.

If it ends `PLAN-REVIEW: FAIL`, run the planner once more with the findings, `plan-prompt .feature-flow/state/brief-<feature>.md .feature-flow/state/plan-review-<feature>.txt`, then review again. A second FAIL is not retried: show its findings to the user at approval 2.

## Step 5: Approval 2

Show, from the planner's reply and the draft:

- the goal and the bar
- the build, test and smoke commands it found (they are frozen once approved)
- the tickets and their dependencies in a compact text list, for example `02 Build the service   after 01`
- what it dropped, so the user can overrule it
- what it assumed, its open questions, and any outside sources it relied on
- each step's context, with its step id, in full, when the draft has a `flow.json` that carries any
- the plan review result and findings if it failed, or that it was skipped in `small` mode

In both chat and the guided flow, show the selected mode, how many tickets can actually run together and the checks. When ready tickets must wait, give the first reason. Distinguish a one-lane plan or story from the maximum width. Get the width from `python3 scripts/flow-status.py <feature> --width` run with `FLOW_DIR=.feature-flow/state/draft` (for example "feature, up to 3 at once, gate + typecheck").

Run `mode-fit` through `flow-trust.py` before you show the plan. It reads the draft's own facts (how many tickets, which are level 3, which reach a `Sensitive:` path) and prints `MODE-FIT ok|raise|lighter <mode>: <reason>`. On `raise`, run `mode-fit set <mode>` without asking: a stricter mode needs no yes. If the plan reviewer was skipped because the plan was `small`, run Step 4 now. Tell the user the new mode and the reason with the plan. On `lighter`, show it as a choice next to the yes ("this plan is small enough for `small`: one review at the end, one full suite"), and run `mode-fit set small` only on the user's yes, never in auto mode. With `small`, this approval also shows the brief.

Record `asked plan` through `flow-trust.py` before requesting approval on the active surface. Ask once per draft. In auto mode, skip this call and the approval request.

Use chat for routine approval. If the user asks for a diagram, show it with the plan. Use the Plan tab when there is already a live brainstorm page, including a local page, or when the user asks for a live plan page or artifact. Keep the existing link. For a published artifact, generate and publish the live page (`--page --live` in the brainstorm guide). For a new local page, follow the brainstorm guide's local live page instructions. The Plan tab shows the tickets, their order, the build flow and the checks, with the mode, the lanes, when the gate runs (`each`, `batch N`, `end`), the full reviews and each ticket's builder notes as choices, each saying what it means, and an Approve button. If the user requests a static plan page, generate it with `--page` and use chat for approval.

When the user asks for a check, add its line to the draft's `commands.md` with the shell (`Typecheck:`, `Security:`, or `Check <path>:` for one part of the repo); to relax one, write `Floor: allow <category>, reason: <their reason>`, and add the reason to the draft's `decisions.md`; the gate goes off only as `Gate: off unsafe`, and say plainly that the run is then unsafe.

In chat, ask whether to write the plan, commit it and start building. The user can say yes, edit or cancel, or ask to stop after the commit. On a live page, present the Plan tab for approval. When the user approves it, run `--page --picks <live folder>` to apply their picks to the draft's `commands.md` and tickets, say what it wrote, and take that approval as the yes. One yes approves the plan and its build flow together, and they are frozen with it. On an edit, add it to the brief under `Decided:`, save, and go back to Step 3. On cancel, stop: the draft stays in the state folder and nothing in the repo changed.

## Step 6: Accept

Run `plan-accept`. It copies the draft into `plans/<feature>/` (or the project's `FLOW_DIR`) and checks it, then prints `OK <folder>`, or `STOP <reason>`: report the reason and stop. It never overwrites a plan and never commits: the skill commits the new folder, and only it, then goes on to build it. After a brainstorm, offer once to clean up its spent files: `python3 scripts/flow-status.py <feature> --clean` lists them (each helper's reply, the question files, the helper counts, and the plain page when there is a live one), and on a yes `--clean --yes` deletes them. The final page and the brainstorm stay. The published page stays at its link; delete an artifact only when the user asks.
