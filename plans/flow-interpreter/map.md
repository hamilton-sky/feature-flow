# Map: flow-interpreter

## Destination

The conductor executes a Block Flow document instead of a fixed Python path per mode. A new version 3 flow document holds every step of a run as a block: the agents (planner, plan reviewer, tester, builder, reviewers, scouts, consults) and the script checks (smoke, gate, floor guard, footprint, Done when, ticket acceptance, test-first, the end-of-run acceptance run and its fix tickets, plan repair, the handoff), plus the brainstorm as a pre-plan block. `mode_flow_v3(mode)` writes the five built-in modes out fully; a plan without `flow.json` runs the interpreter over its mode's template; version 1 and 2 flows run under their old rules. An approved version 3 flow may reorder and extend template steps within the ratchet, and the validator and the ratchet still refuse any flow that skips the floor. The catalog, the book and the MCP tools offer the new blocks with scaffolds. Ships as 0.51.0.

**The bar.** `bash tests/run.sh` prints `0 failed` with every recording in `tests/py/golden/` unchanged (same conductor lines for each mode, for a plan without `flow.json`, and for a plan whose `flow.json` is each mode's template); and `python3 -m unittest discover -s plans/flow-interpreter/acceptance -v` ends with `OK`: a `flow.json` that moves the tester after ticket 1, adds a consult before review and makes the acceptance run an explicit block runs in that order. The last ticket runs both.

## How to work this

- See what is ready: `python3 scripts/flow-status.py flow-interpreter`. Take the lowest numbered READY ticket.
- Claim: set `Status: claimed` in the ticket and save before starting.
- Resolve: write the result under `## Answer`, set `Status: resolved`, then add one line to
  Decisions so far below.
- See the graph: `python3 scripts/flow-status.py flow-interpreter --mermaid` (coloured by status, drawn on demand).
- Commands live in `commands.md` (frozen). Lessons live in `learnings.md` (append only).
- Status lives only in the ticket files. This map never repeats it.
- Never change `tests/py/golden/`, `tests/py/test_golden.py` or `scripts/flow-trust.py`: the recordings are the proof of Story 1 and the skills pin the runner's hash.
- Tickets that edit feature-flow's own files carry `Floor: allow flow-edit`: the run is driven by the home install, so never run `install.py .` into this repo during the build.
- Conductor modules stay under 400 lines and the facade under 300 (`tests/py/test_conductor_package.py`); other modules under 700 (`tests/py/test_layout.py`). New code goes into new modules (`feature_flow/conductor/handlers/`, `interpreter.py`).
- Thirteen tickets in one round, one above the guide's twelve: they share one document design, one acceptance suite and one release; a second round would split the interpreter from the handlers it needs. Tickets 01 to 03 are the document and its rules, 04 the core, 05 to 09 the handlers, 10 to 12 surfaces, proof and docs.
- Starts from the dynamic-flow state (0.50.0). If main has since moved, rebase first; nothing here depends on the two reverts in that history.

## Decisions so far

- (plan) A new version 3 document; versions 1 and 2 and `mode_flow` stay frozen (spec.md, Decisions).
- (plan) A pure compiler (`block_program.py`) plus one runtime (`interpreter.py`); handlers wrap the existing phases, found by `(scope, type)`.
- (plan) The evidence stays version 2; `BLOCK-STEP <id>` is logged only under a version 3 flow, and the interpreter adds no state key, so the recordings carry nothing new.
- (plan) The tester's placement is an `after_ticket` input, not a split of `tickets` (lanes stay out of scope).
- (plan) The pre-plan blocks come from the mode's template through `plan-steps` (brief, Decided).
- (plan) Ratchet for reorder and extend: the brief's Unsure line kept (stricter adopted, looser needs the yes, forbidden refused); the class table is in ticket 03.
- (plan) No outside research: every name in the brief is defined by this repository (the scout found nothing external; web search was not used).
- 01 — version 3 catalog: schema + eight blocks in `block_data/v3/`, `block_rules_v3.check`, `_inspect` v3 branch (graph with no template ids, then rules; no floor yet).
- 02 — `mode_flow_v3` in `block_modes_v3.py`: `mode_flow` copy plus new steps; `feature-review.on_fail` is `build` (v3 has no template ids); `checkpoint` id kept for small.
- 03 — version 3 gets the floor (`validate_flow` adds `floor`), ratchet `classify` on `mode_flow_v3`, `_admit_v3` and lint class warnings; evidence version stays 2.
- 04 — `block_program.compile_program` (pre_plan/run_steps/ticket_steps/hooks), `interpreter.program_for`/`walk`, `handlers/` registry by `(scope, type)` with a no-op `_default`; no call site wired.
- 06 — ticket smoke/gate/checks run as ticket steps (`handlers/ticket_steps.py`, `buildchecks.walk`, `Smoke.run` walks with `stage: start`); floor belt in `walk`.
- 08 — handoff and plan repair as run steps (`handlers/session_steps.py`); numeric `after_tickets` is the limit unless FLOW_TICKETS_PER_SESSION is set by hand; no plan_repair step means `STOP Block Flow has no plan_repair step`.

## Open questions

- None blocking. If the user wants a version 3 flow with a `looser` class to need a separate yes at `start` (not only at plan approval, where `--lint` names it), that is a later change to ticket 03's admission rule.
09 — `plan-steps` prints `STEP <id> <type>` of the mode's template pre-plan (no offer suffix); the Story 7 explore subtest expects a `plan` id the template lacks and needs a tester fix
10 — `--version 3` on the blocks CLI/MCP, a v3 book (8 pages, 3 recipes), `blocks diff` uses the v3 template for a v3 flow; po ruled the story 8 scaffold `place()` test wrong (tester fixes it)
05 — run-level steps walk the program (tester, acceptance run, fix tickets, feature review, base gate, checkpoint) through handlers/run_steps.py; tester after_ticket handed out by the ticket loop; v3 flows no longer open as v2 walks
07 — ticket agents as steps (handlers/ticket_agents.py): build logs BLOCK-STEP, a consult step hands out ASK before the review (source review, answered then onward), scout steps gate the pulled scouts; all only under an approved flow (KEY in ws.all)
11 — tests/py/test_golden_flow.py plays five mode scenarios with and without flow.json (mode_flow_v3); calls and log minus BLOCK-STEP are equal
12 — docs for the version 3 flow, plan-steps and BLOCK-STEP; release 0.51.0 (version in three places)
13 — bar proved: run.sh 467 passed/0 failed, golden equal; acceptance 56 run, 12 fail (10 ruled-wrong tests, 2 real gaps: explore floor-guard step, acceptance-run step id in issue message)
14 — explore (no ticket loop) runs its built-in checks via buildchecks.pipeline; acceptance_run issue names the step id
