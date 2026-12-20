# Modes

[← README](../README.md) · [Docs index](README.md)

[Automatic routing](routing.md) can select one of these modes or handle a low-risk edit directly. `quick` is a direct route with project verification. It has no plan mode or block template.

The [managed CLI](managed-delivery.md) runs planned CI work in one lane, even when the skill supports parallel lanes. `--route auto` selects work based on the request. The skill’s `auto` argument controls who answers questions. Always inspect the effective policy before approval.

A mode says what kind of work a run is, and sets the reviews, the gate, the lanes and the scouts for you. There are five. `feature` is the default.

| Mode | Pick it when | Before the build | Reviews | Gate | Lanes | Scouts | Tickets per session |
|---|---|---|---|---|---|---|---|
| `fix` | one bug with one cause ([how](fix.md)) | reproduce, diagnose, your yes, a plan of one ticket | one reviewer | each ticket | 1 | on | 4 |
| `small` | a clear change, a few tickets, nothing risky | one plan approval, no brainstorm | one review of the whole feature at the end; level 3 keeps its own | at the end | batches of up to 5 | off | 6 |
| `feature` | most work | one plan approval, optional brainstorm for an unclear idea | two reviewers side by side, and one review of the round | every 3 tickets | auto, up to 4 | on | 4 |
| `careful` | auth, tokens, money, data loss, shared core code | brief, a brainstorm offered, acceptance tests with an `Acceptance:` line | the full gate and two reviewers on every ticket | each ticket | auto, up to 2 | on | 3 |
| `explore` | you are not sure what to build yet | a brainstorm that ends in Go or No-go | then built as `feature`, or `careful` if you pick it | as `feature` | as `feature` | on | 4 |

Each mode is a full version 3 document (`feature-flow blocks mode <mode> --version 3`), from the pre-plan steps to the handoff. The brainstorm is a step of that document: `careful` has it, `explore` is a brainstorm that ends in Go or No-go, `feature` has it with `offer: true` (offered when the idea is fuzzy), and `small` and `fix` have none. [The version 3 flow](block-flow.md#version-3-the-flow-is-the-program)

Three rules hold in every mode:

- Ticket levels and `Sensitive:` paths still raise a ticket's review. `small` never skips a level 3 ticket's own review.
- The session suggests a heavier mode when the work outgrows its own: a `fix` with two causes offers `feature`, as it always did.
- Mid-run, `mode small` makes the run faster (it is `fast on`), and `mode <the plan's own mode>` goes back. A heavier mode changes the plan's reviews, so it needs a re-plan, which needs your yes.

## Picking one


You can name a mode in the command, for example `/feature-flow csv-export small`. Otherwise the agent suggests one with the plan. For a clear, low-risk change with an existing test command and up to three likely tickets, it suggests `small` and explains why. A request for independent acceptance tests keeps the fuller workflow. You can change the mode before approving the plan.

The mode is written into the plan's `commands.md` as a `Mode:` line, approved and frozen with the plan. `FLOW_MODE=<mode>` on `start` overrides the line for one run.

## Checking the mode against the plan

The mode is first a guess from your words. Once the planner has drafted the plan, `mode-fit` checks the guess against the plan's own facts: how many tickets, which are level 3 (`Level: 3`, `Review: full`, `Type: convert`) and which reach a path on the `Sensitive:` line.

| It prints | When | What the session does |
|---|---|---|
| `MODE-FIT ok <mode>` | the mode fits | nothing |
| `MODE-FIT raise feature` | a `small` or `fix` plan has a level 3 ticket, `small` has more than 5 tickets, or `fix` more than one | switches the draft to `feature` by itself (a stricter mode needs no yes), runs the plan reviewer if it was skipped, and tells you why |
| `MODE-FIT lighter small` | a `feature` or `explore` plan has 3 tickets or fewer, none level 3, each with a `Touches:` line | offers `small` with the plan; only your yes takes it |

`careful` is never suggested or lightened: it stays your word for risky work, and a plan's level 3 tickets keep their own reviews in every mode. `mode-fit set <mode>` writes the draft's `Mode:` line; it never changes an accepted plan. `plan-accept` logs the result as `MODE-FIT <verdict> <mode>`.

## How `small` saves time

Both `small` and `feature` combine the brief and plan into one approval for a clear request. With `small`, the planner skips the separate plan review. One reviewer checks the completed feature, and sensitive tickets keep their own reviews.

A `small` plan has no tester and no acceptance ticket: the planner leaves out the `Acceptance:` line, so no tests are written before the build, and the last ticket's check block runs the bar. If a small plan still has an `Acceptance:` line, `mode-fit` says so. `feature-flow mode-fit <feature>` runs the check from the command line.

If the full suite fails twice in a `small` run, the run gets its per-ticket reviews back by itself: fast goes off, each ticket from then on gets its own review, and the log says `MODE-ESCALATE`. A new session's `start` keeps it off. Fast mode that a time budget switched on is left alone.

## On the guided page

For `feature`, `careful` and `explore`, a brainstorm's start card (the Style tab of the [guided page](guided-flow.md#stop-1-the-start-card)) has the mode as its first row: `feature` or `careful`, how the plan is built once the brainstorm ends. The session's guess is picked already, and `explore` shows as `feature`, since that is how it is built. The pick goes into the brainstorm's `Mode:` line, the brief takes it from there, and the plan's yes can still change it. A `careful` brainstorm may ask more helpers (the careful limits). Routine runs use chat. You can ask to see the plan on a page.

## Older names

Each mode stands on one of the old profiles, so a plan made before modes runs exactly as before:

| Old | Now |
|---|---|
| `fast`, `Profile: fast`, `FLOW_PROFILE=fast` | `small` |
| `standard` | `feature` (and `explore`, once built) |
| `careful` | `careful` |
| `normal` | `fix` (and a plan with no `Mode:` or `Profile:` line) |
| `FLOW_PROFILE` | `FLOW_MODE` |

## Settings the mode now sets alone

Since 0.44.0 only the mode sets these, and a run ignores them when they are set by hand (0.43.0 warned):

`FLOW_FAST`, `FLOW_REVIEWERS`, `FLOW_ROUND_REVIEW`, `FLOW_BASE_GATE`, `FLOW_GATE_FULL`, `FLOW_BATCH`, `FLOW_MAX_RETRIES`, `FLOW_MAX_REVIEW_ROUNDS`.

`FLOW_GATE=off` is ignored too: only `Gate: off unsafe` in the approved `commands.md` turns the gate off, so it always shows in the plan. `start` prints one line for each setting it ignored, and `feature-flow config` lists them on its `Ignored:` line.

The settings that stay yours to override: `FLOW_MODE`, `FLOW_LANES`, `FLOW_SCOUTS`, `FLOW_BUDGET`, `FLOW_CODEINTEL`, `FLOW_GATE_TIMEOUT`, `FLOW_TICKETS_PER_SESSION`, `FLOW_DIR` and `FLOW_TICKETS` ([all settings](commands-and-settings.md)).

## See what a run will use

`feature-flow config <feature>` prints the plan's mode and where it came from, then every setting the run will use, its value and where that came from: the mode, `commands.md`, your shell, or built in. Without a feature it shows what a new plan gets from the template. `--all` adds the settings the mode keeps to itself. It is read-only, and it reads the settings the way the conductor does, so the two cannot disagree.

```
$ feature-flow config checkout-retry
Feature: checkout-retry
Mode: small        commands.md (Mode: small)

setting               value                                       from
reviews per ticket    one review of the whole feature at the end  mode small
round review          off                                         mode small
full gate and review  at the end                                  mode small
gate at the base      off                                         mode small
lanes                 1                                           built-in
scouts                off                                         mode small
...
Plan lines: Build, Test, Lint, Smoke
```

