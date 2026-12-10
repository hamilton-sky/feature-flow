# Map: dynamic-flow

## Destination

An approved Block Flow routes a run at the conductor's five boundaries (before build, after build, after review, on fail, after tickets): by facts the script measures (`when`), by a fresh read-only role's pick (the new `decide` block) or by the user's (`ask_human`, which takes its default when the run is unattended). An agent can propose a change to the running flow, or a new ticket, with `blocks propose` (CLI and MCP), and a pure ratchet sorts it: stricter changes are adopted when the flow says `adopt: stricter`, scope and looser ones wait for the user's yes (looser ones are refused under auto), forbidden ones are always refused. The validator refuses any version 2 flow on which a path to done skips the floor. The book of blocks is written once and served as `guides/flow-book.md`, by `feature-flow blocks book` and, read-only, over the MCP as chapters and pages. Routes and changes show in `blocks progress`, `blocks replay`, `feature-flow report`, `eval` and the Flow tab. A plan without `flow.json` runs exactly as 0.49.0. Released as 0.50.0.

**The bar.** `python3 -m unittest discover -s plans/dynamic-flow/acceptance -v` ends with `OK`: the acceptance tests drive the seven cases of spec.md § Goal and the bar (golden runs unchanged; the extra security review on a `touches` match and none without; a twice-failed ticket reaches `decide`, the role's pick is followed and a pick outside the options stops the run; under auto `ask_human` takes its default; stricter adopted, scope waits for the yes, looser refused under auto, forbidden always refused; a flow that skips the floor fails validation; the MCP lists the book's chapters and a block's page gives its parameters, a valid example and its ratchet class) with a scripted driver and no model. And `bash tests/run.sh` prints `0 failed` and exits 0. The last ticket runs both.

## How to work this

- See what is ready: `python3 scripts/flow-status.py dynamic-flow`. Take the lowest numbered READY ticket.
- Claim: set `Status: claimed` in the ticket and save before starting.
- Resolve: write the result under `## Answer`, set `Status: resolved`, then add one line to
  Decisions so far below.
- See the graph: `python3 scripts/flow-status.py dynamic-flow --mermaid` (coloured by status, drawn on demand).
- Commands live in `commands.md` (frozen). Lessons live in `learnings.md` (append only).
- Status lives only in the ticket files. This map never repeats it.
- Never change `tests/py/golden/` or `scripts/flow-trust.py`: the golden runs are the proof of story 1, and the skills pin the runner's hash.
- Every ticket that edits feature-flow's own files carries `Floor: allow flow-edit` (the brief's assumption, as in the conductor-rebuild plan): the run is driven by the home install, so never run `install.py .` into this repo during the build.
- Conductor modules stay under 400 lines and the facade under 300 (`tests/py/test_conductor_package.py`); other modules under 700 (`tests/py/test_layout.py`). New code goes into new modules (spec.md § Decisions, Making room in the conductor).
- Fifteen tickets in one round, above the guide's twelve: they share one design, one acceptance suite and one release, and a second round would split stories 2 to 5 from the ratchet and the views they need. Tickets 10 to 14 are the views, tools, guides and docs, so the conductor work finishes first.

## Decisions so far

- (plan) Hooks at the conductor's boundaries, not the full graph runner (brief, Decided).
- (plan) A ticket added mid-run goes through `blocks propose`, as a scope change that needs the user's yes (brief, Decided).
- (plan) The book is served read-only over the MCP as chapters and pages, from the same source as `guides/flow-book.md` (brief, Decided, and Unsure kept).
- (plan) A fresh read-only role answers `decide`; `adopt: stricter` works in any mode when the approved flow says so; plan repair stays for a stopped ticket's gaps and `blocks propose` is for changes the run wants (brief, Unsure, kept).
- (plan) No outside research: every name in the brief is defined by this repository (`mcp` and `jsonschema` are already optional extras in `pyproject.toml`, and `types.ToolAnnotations` is already used in `feature_flow/commands/block_mcp.py`).
- 01 — version 2 schemas live in `block_data/v2/`; `validate_flow` dispatches on `version`; route words skipped only in then/otherwise/option lists; appended = not a template id.
- 02 — `block_ratchet.classify` is pure; template steps changed/removed/added are forbidden, appended steps sort per the table, and `base_steps` copies admission's link-stripping rule.

## Open questions

- None blocking. (Decided from the brief's Unsure line: `blocks_diff` and `blocks_pending` are behind `--write`; the user can relax it later.) If the user wants to approve proposals with a button on the live page, that is a later feature: the page server cannot commit today, so the Flow tab shows the digest and the commands instead.
- 03 — `block_floor.check` takes a must-set per branch (a `stop` route is exempt, template `build-approved` without `otherwise` counts as not built) and `validate_flow` adds `"floor"` after the local graph for version 2.
- 04 — `admit` takes version 2 (unsafe, template, boundary and route rules; `Admission.boundaries/routed`), evidence v2 with `auto/routes/changes/pending`, plan repair moved to `block_repair.py`.
- 05 — `when` steps run at the five boundaries (block_routes/block_facts/block_conditions); routes are recorded, routed checks get their own `routed` rows, `build`/`stop` end the boundary, review/consult/decide targets stop as unsupported
- 06 — review (after_review only) and consult (after_build/after_review) targets via Review/Ask hand-outs; route rest parked in state and resumed by block_routes.resume; outcomes kept in state `block_done`, not in routes
- 06 (round 3) — a consult that escalates to the user clears its parked route (`block_targets.abandon`); extra-review FAIL checks lane findings
- 07 — `decide`/`ask_human` pause the ticket (pending in the evidence, rest of the route parked); `next` prints DECIDE/ASK-HUMAN through `Handout` and `block_decide.wait`; `decide <step> prompt|<file> [lane]` records the pick, defaults under auto or at `max`
- 08 — `propose` shares add-check's repair bookkeeping via `block_commit`; adopt/approve record the revision at once (`settle`), refusals exit 1 through `Refused`; tickets in a proposal still stop (09)
- 09 — a proposal with `tickets` is class `scope` (waits in every mode); new files ride beside flow.json in `block_commit.write_commit(extra=)`, listed in `c.all["repair_tickets"]`; the new ticket must pass `plan_problems(strict)` on a copy
09 — a root run_check with only check_id runs for each ticket at its boundary and once at after_tickets; a proposed ticket needs no Level line or check block (plan check non-strict)
11 — the book: one source `book.json` + schemas + classifier, served by `blocks book [ID] [--markdown]` and `blocks_book`/`blocks_page`, rendered to `guides/flow-book.md` (drift test)
12 — `--lint` and `plan-accept` read the plan's `flow.json` with the strict loader and `validate_flow` (one `flow.json:` error line, or a warning without jsonschema); the plan and plan-review guides teach the planner to propose one.
13 — progress/replay/report/eval/Flow section show version 2 routes, changes and pending ({decisions, change}) and current_step; version 1 output unchanged; eval summary in eval_blocks.py
10 — `blocks diff`/`pending` (CLI and MCP) and `mcp --write`: five tools, three that change a run through the trusted runner with the run's session and trust; none approves.
14 — docs, USAGE and 0.50.0: routing, propose, `--write`, `FLOW_AUTO` documented; version in `__init__`, plugin.json and the `tests/run.sh` pin.
15 — acceptance run: tests/run.sh 467 passed 0 failed, golden OK and unchanged; acceptance 76 tests, stories 1-10 all pass, 4 edge/interface failures recorded in the Answer
16 — acceptance round 1: chapters() is a list (wrapped in block_api), diff checks no_template first, propose validates before admit, a route to stop is sticky via block_stop
