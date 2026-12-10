# Flow interpreter — Spec

## Problem

Since 0.50.0 the five modes (fix, small, feature, careful, explore) exist as Block Flow documents, but only on paper. `feature_flow/plan/block_modes.py` writes them, and the conductor ignores them: its path is Python (`feature_flow/conductor/phases/`, `schedulers/`, `buildchecks.py`, `guards.py`, `scouts.py`, `planning.py`). `block_admission.admit` even demands that a feature's `flow.json` keep the template byte for byte, and `block_routes.py` walks only the steps an approved version 2 flow hangs at five ticket boundaries. The tester, the end-of-run acceptance run and its fix tickets, the feature review's fix tickets, scouts, consults (ASK), plan repair, the session handoff and the brainstorm are not blocks at all; they appear only as prose in a step's `reason`.

The user wants the flow document to be the program: every step of a run a block from the catalog, filled in when the flow is authored (the planner writes `flow.json`; a running agent proposes changes through `blocks propose` and the ratchet), and the conductor the orchestrator that executes the document. The conductor still writes every agent's prompt from the guides; the main agent never writes a step's prompt at run time.

## Goal and the bar

The conductor runs a Block Flow document step by step: an interpreter walks the steps (`needs`, `for_each_ticket`, the boundaries) and hands each block type to a handler. All five built-in modes are full documents (a new version 3), and a plan without `flow.json` runs the interpreter over its mode's template. The floor stays non-negotiable.

The bar, both parts:

1. `bash tests/run.sh` prints `0 failed`, with every recording in `tests/py/golden/` unchanged: the same conductor lines for each mode, for a plan without `flow.json`, and for a plan whose `flow.json` is each mode's template.
2. An acceptance test runs a `flow.json` that moves and adds steps that are hard-wired today (the tester after ticket 1, a consult before review, the acceptance run as an explicit block) and the run follows that order: the document, not the Python path, drives it.

Ships as 0.51.0.

## Stories

### Story 1: Existing plans and the five templates run as before

**As a** user with a plan that has no `flow.json`, or one with a version 1 or 2 flow, **I want** my run to behave exactly as in 0.50.0, **so that** the interpreter costs me nothing.

- [ ] For a plan without `flow.json`, each golden scenario in `tests/py/golden/` still compares equal (`python3 tests/py/test_golden.py`).
- [ ] For a plan whose `flow.json` is `mode_flow_v3(<mode>)` unchanged, a scripted session prints the same `next` lines, in the same order, as the same session without `flow.json`, for each of the five modes.
- [ ] A version 1 flow and a version 2 flow are admitted and run under their old rules, including the `must keep the built-in <mode> template intact` stop for a changed template.

### Story 2: A flow moves the tester

**As a** planner, **I want** to place the tester where the work needs it, **so that** acceptance tests can be written after ticket 1 has settled the shape of the code.

- [ ] A version 3 `flow.json` whose `tester` step has `after_ticket: "01"` hands out no `TEST` line before ticket 01 is resolved, and hands it out after it, before ticket 02's `BUILD`.
- [ ] Without `after_ticket` the `TEST` line comes before the first ticket, as today.
- [ ] The log shows `BLOCK-STEP tester` where the tester was handed out, and no `BLOCK-STEP tester` line in a run whose document has no `tester` step.

### Story 3: A flow adds a consult before review

**As a** planner, **I want** an architect, designer or product owner consulted before a ticket's review, **so that** the review sees their answer.

- [ ] A version 3 `flow.json` with a `consult` step before `ticket-review` in the ticket's steps makes `next` print an `ASK` line for the named role after the ticket's checks pass and before its `REVIEW` line; recording the answer continues to the review.
- [ ] A document without that step prints no `ASK` line there (the agent-raised ask of today still works).

### Story 4: The acceptance run is a block

**As a** planner, **I want** the end-of-run acceptance run to be a step I can see, place or require, **so that** the document says when the feature is proved.

- [ ] The template's `acceptance-run` step runs the plan's Acceptance command once every ticket is resolved, logs `ACCEPT-PASS` or `ACCEPT-FAIL` as today, and on failure the `acceptance-fixes` step (a `fix_tickets` block) writes the fix ticket `NN-acceptance-fixes-R.md` as today.
- [ ] A flow that moves the `acceptance-run` step to before the feature review (or after a consult) runs it there; the log shows `BLOCK-STEP acceptance-run` at that point.
- [ ] A plan with no Acceptance command skips the block and prints no `BLOCK-STEP` line for it.

### Story 5: Version 1 and 2 flows keep their rules

**As a** user whose approved plan holds a version 1 or 2 flow, **I want** it admitted as before, **so that** nothing I approved changes meaning.

- [ ] A version 1 or 2 `flow.json` that keeps the old template is admitted and its appended steps run at their boundaries.
- [ ] A version 1 or 2 flow that reorders a template step is stopped with `Block Flow must keep the built-in <mode> template intact`.

### Story 6: The floor cannot be skipped

**As a** user, **I want** every version 3 flow to keep the floor guard, the footprint check and the test-first check on each path to done, **so that** reordering never weakens the bar.

- [ ] `feature-flow blocks validate` exits 1 for a version 3 flow that removes `floor-guard`, or moves it after `ticket-review`, or has a route that reaches done without it, naming the step.
- [ ] The ratchet sorts a version 3 change against the mode's template: moving a gate or check earlier, or appending a registered check, a read-only consult or a scout, is `stricter`; moving the tester is `scope`; moving a template agent step or a gate later is `looser`; removing or reordering a floor step, or adding an agent step that may write, is `forbidden`.
- [ ] A version 3 flow is admitted at `start` only when validation passes and its ratchet class against the mode template is not `forbidden`.

### Story 7: The brainstorm is a pre-plan block

**As a** user, **I want** the brainstorm to be a step of the mode's template that comes before the brief and the plan, **so that** the document says when it happens.

- [ ] `mode_flow_v3("careful")` and `mode_flow_v3("explore")` contain a `brainstorm` step before `plan`; `mode_flow_v3("feature")` contains it with `offer: true` (offered for a fuzzy idea); `small` and `fix` contain none.
- [ ] `python3 scripts/flow.py <feature> plan-steps` (through the trusted runner) prints the mode's pre-plan steps in order, one `STEP <id> <type>` line each, taken from the template.
- [ ] A feature's own `flow.json` never changes the pre-plan steps (it does not exist yet): `plan-steps` reads the mode's template.

### Story 8: The catalog and the book list the new blocks

**As a** planner or an MCP client, **I want** the new blocks in the catalog, the book and the MCP tools with fillable scaffolds, **so that** I can author a document that uses them.

- [ ] `feature-flow blocks list --version 3` names `brainstorm`, `tester`, `acceptance_run`, `fix_tickets`, `scout`, `consult`, `plan_repair` and `handoff`; `blocks get <name> --version 3` gives a scaffold that validates once placed in a flow.
- [ ] `blocks book` has a page for each of them, with its parameters, a valid example and its ratchet class; the MCP tools `blocks_list`, `blocks_get`, `blocks_book` and `blocks_page` serve the same.
- [ ] `guides/flow-book.md` matches the generated book (the existing drift test).

## Scope

In:

- A version 3 flow document and its schema, catalog entries and book pages for eight new blocks.
- `mode_flow_v3(mode)`: the five modes written out fully, pre-plan to handoff.
- An interpreter in the conductor (a pure program compiler in `feature_flow/plan/`, a runtime in `feature_flow/conductor/`) and handlers for every hard-wired step.
- The version 3 floor, ratchet and admission rules.
- `plan-steps` conductor command, docs, book, MCP, version 0.51.0.

Not in scope: `scripts/flow-trust.py` and its pinned hash (unchanged); UI work beyond what the views need (they already show routes and `BLOCK-` events); how lanes run in parallel (the lane scheduler calls the same handlers; its worktree logic is untouched); the main agent writing a step's prompt at run time (the conductor writes every prompt from `guides/`); changing `mode_flow` (the version 1 template stays frozen, so approved version 1 and 2 plans keep their meaning).

## Happy path

1. The planner writes `flow.json` at version 3, starting from `mode_flow_v3(<mode>)` and filling scaffolds from `blocks get`, and registers any extra `run_check` in `commands.md`.
2. `plan-accept` validates it (schema, graph, floor); the user approves the plan.
3. `start` admits the flow: validated, floor kept, and its class against the mode template is not `forbidden` (looser is the user's yes at plan approval; `--lint` named it).
4. `next` walks the program: run-level steps in `needs` order, the ticket steps for each ticket in document order; each step reached is handed to its handler; a step that gives the session work prints the usual line (`TEST`, `BUILD`, `ASK`, `REVIEW`) and the log shows `BLOCK-STEP <id>`.
5. The run ends at the document's end: acceptance run, feature review, handoff, `DONE`.

## Edge cases

| Trigger | Expected behaviour | Handled in ticket |
|---|---|---|
| A step type no handler is registered for | `STOP Block Flow step <id> has no handler for type <type>` before any work is dispatched, at `start` | 04 |
| `tester` with `after_ticket` naming an unknown ticket | admission stops: `Block Flow step <id> names unknown ticket <NN>` | 03 |
| Tester after ticket 1 and the acceptance tests already pass | still reworked: "each test must fail now" holds while an open ticket remains; it is waived when the tester runs after the last ticket | 05 |
| Plan has no Acceptance command | `tester`, `acceptance_run` and their fix tickets are skipped, nothing logged, as today | 05 |
| `acceptance-run` placed before a ticket loop that still has open tickets | validation refuses: it needs `tickets` | 01 |
| Two `tester` steps, or a `tickets` step missing | validation refuses with the step's path | 01 |
| A version 3 flow whose `flow` mode differs from commands.md's | same stop as today (`must match the approved mode`) | 03 |
| A flow moves `floor-guard` after `ticket-review` or drops it | validation `floor` issue; admission stops | 03 |
| A version 3 `flow.json` with a template agent step reordered | the class against the template is `looser`: `--lint` and `plan-accept` print it as a warning so the user sees it when approving the plan (that approval is the yes); `start` admits it; `forbidden` is refused | 03 |
| Lanes: a lane ticket reaches a `consult` or `scout` step | handled by the lane's own workspace exactly as the lane's ASK is today | 07 |
| `FLOW_RELAY=1` or a handoff mid-run, then `next` again | each handler decides from the state the existing code already keeps (git, tickets, `accept_sha`, the phase) whether its step is done; the interpreter adds no state key, so no step runs twice | 05 |
| Resume or reset mid-run | position is recomputed the same way; nothing new to forget | 05 |
| Plan repair mid-ticket | the `plan_repair` block's handler runs the existing repair; the ticket is built again from the repaired plan | 08 |
| A `scout` step in `small` mode (scouts off by default) | the step is in the document but its `enabled` input is `"by-mode"`, resolved by the mode's settings as today | 07 |
| Golden recordings | not rewritten by any ticket; only `bash tests/run.sh` and `python3 tests/py/test_golden.py` judge them | 05-09, 11 |

## Design

How it fits today's system:

```
                       pre-plan (stateless, session-driven)
 mode template v3 ──► plan-steps ──► STEP brainstorm / plan-scouts / plan / plan-review / plan-approval

 flow.json (v3) ─┐                       ┌── run-level handlers ── tester, acceptance_run,
 or the mode's   ├─► block_program ─►    │      fix_tickets, review(feature), plan_repair, handoff
 template v3     ┘   (pure compile)  Interpreter (conductor) ─► handler(step) ─► the existing phase
 v1/v2 flow ──► mode template v3 as the program + block_routes at the five boundaries as today
                                       └── ticket handlers ── scout, build, command, gate,
                                              run_check, consult, review (ticket)
 next ◄── line (TEST | BUILD | ASK | REVIEW | HANDOFF | DONE) + log BLOCK-STEP <id>
```

- **One document, one program.** `feature_flow/plan/block_program.py` (new, pure) turns a validated flow into a `Program`: the run-level steps in the topological order of `needs` (ties by document position), the ticket steps in document order from `tickets.inputs.steps`, hooks (a `tester` with `after_ticket`, a step with `at`), and the pre-plan steps. `feature_flow/conductor/interpreter.py` (new) holds the runtime: `program_for(c)` returns the program of the approved version 3 flow, or of `mode_flow_v3(mode)` when the plan has no flow or a version 1 or 2 one; `walk` finds the next step not yet done and calls `HANDLERS[type]`.
- **Handlers wrap the code that exists.** A handler moves a hard-coded call site behind a block type, it does not rewrite the logic: the tester is `phases/test.py`, the acceptance run is `EndOfRun.check_acceptance`, fix tickets are `EndOfRun.acceptance_ticket` and `Final.fix_ticket`, scouts are `scouts.py`, consult is `phases/ask.py`, plan repair is `repair.py`, handoff is `guards.handoff`. New handler modules sit in `feature_flow/conductor/handlers/` (new package) and are found by name, so a ticket adds a module and edits no registry.
- **Version 3 is a new document version.** `block_modes.mode_flow` (version 1) is frozen: approved version 1 and 2 plans compare against it. `block_modes_v3.mode_flow_v3` writes the full documents. A version 3 flow may reorder and extend template steps within the ratchet; versions 1 and 2 keep the byte-for-byte rule.
- **Evidence stays version 2.** A version 3 flow writes the version 2 progress evidence (routes, changes, pending, auto), so `blocks progress`, replay, report and the Flow view work unchanged. `BLOCK-STEP <id>` is a log event written only when a version 3 flow is approved for the run, so recordings of runs without `flow.json` carry no new event.
- **Pre-plan from the template.** The brainstorm, plan scouts, plan, plan review and approvals run before a feature's `flow.json` exists, so they are read from `mode_flow_v3(mode)`. `plan-steps` prints them; the skills follow its lines instead of fixed prose. The feature's flow governs from the build approval onward.
- **Floor.** `block_floor.check` is generalised to version 3: each of `floor-guard`, `footprint` and `test-first` must precede the ticket's review and the end of the ticket on every path; the base gate precedes the first build; a `stop` route is exempt as today.

Version 3 step ids (stable; tests and the planner refer to them). Build modes, run level: `base-gate` (careful, feature), `tester`, `tickets`, `checkpoint` and `remainder-checkpoint` (feature), `end-checkpoint` (small), `acceptance-run`, `acceptance-fixes`, `feature-review`, `feature-review-fixes`, `plan-repair`, `handoff`. Pre-plan: `brainstorm` (careful, explore, feature with `offer: true`), `plan-scouts`, `plan`, `plan-review`, `plan-approval`, `build-approved`. Ticket steps (inside `tickets.inputs.steps`): `smoke`, `build-scouts`, `build`, the gate step (`quick-gate` or `ticket-gate`), `floor-guard`, `footprint`, `done-when`, `ticket-acceptance`, `test-first`, `ticket-ask`, `review-scouts`, then the review steps as in `mode_flow` (`ticket-review`, or `boundary`, `boundary-gate`, `review-style`...). Where a step already exists in `mode_flow` it keeps its id and inputs.

### Decisions

- **New version 3, or relax version 2** — options: A, a new version 3 with its own catalog; B, let version 2 flows reorder template steps. Chosen: A. Why: B would change what an already approved version 2 plan means (today it stops on any template change); A leaves versions 1 and 2 byte-for-byte as they were and gives the new blocks a clean schema.
- **Compile to a program, or walk the document ad hoc at each call site** — A, a pure compiler plus one runtime; B, each phase reads the flow where it needs it. Chosen: A. Why: the order must come from one place or the document stops being the program; a pure compiler is testable without a repo.
- **Rewrite the phases into handlers, or wrap them** — A, rewrite; B, wrap. Chosen: B. Why: the recordings in `tests/py/golden/` are the proof the behaviour holds; moving call sites is the smallest change that keeps them.
- **Evidence version for a version 3 flow** — A, a new evidence version 3; B, keep version 2. Chosen: B. Why: every view and `block_propose` read it; the flow version and the evidence version are different things.
- **Template-versus-flow authority at the pre-plan boundary** — the user decided (brief, Decided): the pre-plan blocks come from the template; a feature's flow governs from the build.
- **Where the order of tester placement lives** — A, a `after_ticket` input on `tester`; B, split `tickets` into two loops. Chosen: A. Why: `for_each_ticket` is one scheduler (lanes, batches); splitting it would change how lanes run, which is out of scope.
- **Ratchet for reorder and extend** (brief, Unsure, kept): stricter is adopted when allowed, looser needs the user's yes (the plan approval, with `--lint` naming it), forbidden is refused. Classes are listed in ticket 03 and Story 6.
- **`Floor: allow flow-edit` on tickets that edit feature-flow's own code** — the run is driven by the home install and the trusted runner refuses a code change without it. Not in the brief; said in the reply.
- **Not changing `tests/py/golden/`** — a ticket that needs a changed recording stops and goes back to the user.

## Interfaces

### The version 3 flow document

`{"flow": "<mode>", "version": 3, "steps": [...]}`, each step `{"id", "type", "version", "inputs", "reason", "needs"?, "at"?}` as in version 2. The version 3 catalog is the version 2 catalog plus:

| type | inputs (all in the block's schema, `blocks get <type> --version 3`) | handler wraps |
|---|---|---|
| `brainstorm` | `type` (learn, map, quick, explore, by-user), `offer` (bool), `helpers` (list) | `planning.py` brainstorm commands |
| `scout` | `phase` (plan, build, review, consult), `limit`, `enabled` (true, false, "by-mode") | `scouts.py` |
| `tester` | `after_ticket` (optional NN) | `phases/test.py` |
| `acceptance_run` | `on_fail` (id of a `fix_tickets` step) | `EndOfRun.check_acceptance` |
| `fix_tickets` | `source` (acceptance, feature-review), `max_rounds` | `EndOfRun.acceptance_ticket`, `Final.fix_ticket` |
| `consult` | `role` (architect, designer, po), `question` (text), `from` (step or "agent") | `phases/ask.py` |
| `plan_repair` | `on` (stuck, gap) | `repair.py` |
| `handoff` | `after_tickets` (N or "by-mode") | `guards.handoff` |

### Python

- `feature_flow.plan.block_modes_v3.mode_flow_v3(mode) -> dict` (new): the full version 3 document for one of the five modes; raises `ValueError` for another name, as `mode_flow` does.
- `feature_flow.plan.block_catalog.validate_flow(flow)`, `catalog_list(3)`, `catalog_get(name, 3)`: version 3.
- `feature_flow.plan.block_program.compile_program(flow) -> Program` (new, pure): `Program.pre_plan`, `Program.run_steps`, `Program.ticket_steps`, `Program.hooks`.
- `feature_flow.plan.block_ratchet.classify(old, new, ...)`: handles version 3 (same return shape).
- `feature_flow.conductor.interpreter.program_for(c)`, `walk(c, scope)` (new).

### Conductor commands (through `scripts/flow-trust.py`; tests may use `FLOW_TRUSTED=1` with `scripts/flow.py`)

- `plan-steps` (new): prints `STEP <id> <type>` per pre-plan step of the mode's v3 template, in order. Exit 0; with no known mode, exit 2 as a usage error.
- Every existing command prints what it printed.

### Log

- `BLOCK-STEP <id>` once per step a version 3 run reaches (per ticket for ticket steps, with the ticket number in the log's ticket column).

### CLI and MCP

- `feature-flow blocks list|get|validate|diff|book ... --version 3` and the MCP tools `blocks_list`, `blocks_get`, `blocks_validate`, `blocks_diff`, `blocks_book`, `blocks_page` accept and serve version 3.

## Acceptance tests

Written by a tester from this file before the build, in `plans/flow-interpreter/acceptance/`, one file per story (`test_story_<n>_<heading>.py`), run with `python3 -m unittest discover -s plans/flow-interpreter/acceptance -v`. They use only entry points named here: `mode_flow_v3`, the CLI, `scripts/flow.py` with `FLOW_TRUSTED=1` as `tests/py/test_golden.py` and `tests/py/helpers.py` do, a scripted session (commit a ticket's files, write the reviewer's reply), and the log. No model runs. They never touch `tests/py/golden/`.

## Migration and compatibility

A plan without `flow.json` and every version 1 and 2 flow run unchanged (golden recordings). `mode_flow` stays as it is. State written by 0.50.0 resumes under 0.51.0: the interpreter adds no state key, so a run started by 0.50.0 continues as it was. Evidence stays version 2.

## Risks

- The interpreter touches every conductor path (schedulers, phases, guards) — each ticket keeps the golden recordings and `bash tests/run.sh` green before it ends, and the handlers wrap existing code instead of rewriting it.
- A hand-written version 3 flow that reorders the build — the validator and the ratchet decide; a reorder of an agent step is `looser` and needs the user's yes.
- The flow's own code is edited while it drives the run — `Floor: allow flow-edit` on those tickets, level 3 reviews, and the home install keeps driving (never run `install.py .` into this repo during the build).
- `phases/build.py`, `guards.py` and the facade are near the size limits (400 lines per conductor module, 300 for the facade: `tests/py/test_conductor_package.py`) — new code goes in new modules.
