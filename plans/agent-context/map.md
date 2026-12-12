# Map: agent-context

## Destination

A version 3 Block Flow step that dispatches an agent (the builder, the ticket and feature reviews, a consult, a scout, the tester) can carry an optional `context`: a plain text note of at most 2000 characters. The conductor adds it to that agent's prompt under `## Context from the flow for this step`, after the guide, saying it is the flow author's note and the guide's rules win. A step without context gets exactly today's prompt. `blocks validate` refuses a bad context; any change of a context through `blocks propose` is class looser and needs the user's yes; the plan reviewer and approval 2 show each one; the catalog, book, MCP tools and docs describe it. Ships as 0.52.0, after 0.51.0.

**The bar.** `python3 -m unittest discover -s plans/agent-context/acceptance -v` ends with `OK` (a version 3 flow whose build step carries a context is approved and the BUILD prompt holds it under the heading, while a step without one is byte-identical to the same session without `flow.json`; validate refuses a context over the limit; propose of a context on a template step is looser), and `bash tests/run.sh` prints `0 failed` with every recording in `tests/py/golden/` unchanged. The last ticket runs both.

## How to work this

- See what is ready: `python3 scripts/flow-status.py agent-context`. Take the lowest numbered READY ticket.
- Claim: set `Status: claimed` in the ticket and save before starting.
- Resolve: write the result under `## Answer`, set `Status: resolved`, then add one line to
  Decisions so far below.
- See the graph: `python3 scripts/flow-status.py agent-context --mermaid` (coloured by status, drawn on demand).
- Commands live in `commands.md` (frozen). Lessons live in `learnings.md` (append only).
- Status lives only in the ticket files. This map never repeats it.
- Never change `tests/py/golden/`, `tests/py/test_golden.py` or `scripts/flow-trust.py`.
- Read `plans/flow-interpreter/learnings.md` first: it holds the traps of this code (v3 floor, `Session.text()` log format, the 7 minute `tests/run.sh`; run it in the background).
- Conductor modules stay under 400 lines and the facade under 300 (`tests/py/test_conductor_package.py`); other modules under 700 (`tests/py/test_layout.py`). New code goes into new modules.
- Tickets that edit feature-flow's own files carry `Floor: allow flow-edit`: the run is driven by the home install, so never run `install.py .` into this repo during the build.
- Eight tickets in one round. 01 and 03 are independent; 02 follows 01; 04 and 05 follow both 01 and 03; 06 follows 02; 07 documents; 08 proves the bar.

## Decisions so far

- (plan) No `flow.json` in this plan: the feature adds an input, not a step (spec.md, Design).
- (plan) Schemas by overlay (`block_context.with_context`), not copies of the v1/v2 schema files (spec.md, Decisions).
- (plan) Limit 2000 characters; the brief's Unsure line kept.
- (plan) Heading after the guide and before the builder notes and task; the brief's Unsure line kept, with the exact place chosen (spec.md, Decisions).
- (plan) Pinning by the approved `flow.json` digest, as for every input; the brief's Unsure line kept (`interpreter.program_for` already checks the digest).
- (plan) Scout context is read from the scout steps of the phase asked; refused on a `plan` phase scout, since no approved flow exists then.
- (plan) No outside research: every name is defined by this repository. The scouts found nothing external and web search was not used.
- (plan) No brainstorm, as the brief says.
- 01 — `block_context.with_context` overlays a `context` string (max 2000) on five v3 schemas; `block_rules_v3.check` refuses it on non-builder agents and plan scouts; a context on a template step still trips the floor until ticket 02; `guides/flow-book.md` regenerated.
- 02 — `block_ratchet` drops `context` from template-step comparison and classes every added/changed/removed context of a v3 flow as `looser` (one `context` change per step id); propose of a v3 flow works since the run state stores version 2.
- 03 — `step_context` (`section`, `lookup`, `of`) builds the heading section from a compiled program; `prompts.build/feature_review/tester` and `scouts.prompt` take `context=""` and add it after the guide (scout: before the task); nothing calls it yet.
- 04 — build, ticket review, extra review and feature review prompts carry the step's context (`ticket_prompt` and the batch/final call sites); a keyed `step_context.of` falls back to route-nested steps
- 05 — ASK (key `ask_step` or `ticket-ask`), TEST and scout prompts carry their step's context; `step_context.scout_phase` maps the pending phase; `ask_step` is cleared when an ask escalates to the user.

## Open questions

- None blocking.
06 — explain, `--lint` warnings and plan-accept show each step's context; the three guides ask for it
- 07 - context page in the v3 book (block null), docs, 0.52.0; test_blocks_v3_surface pins program-steps page list.
07 round 2 — v3 `agent` and `review` book pages so the book lists `context`; docs reworded.
08 — acceptance `Ran 52 tests ... FAILED (failures=3)` (story 4 appended step with a context: `added` entry classed stricter, owner ticket 02); `bash tests/run.sh` `467 passed, 0 failed`; `tests/py/golden` diff against 428941c^ prints nothing.
09 — an appended v3 step that would be stricter and carries a context is reported only as its looser context change
