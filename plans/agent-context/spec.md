# agent-context — Spec

## Problem

A version 3 Block Flow step that dispatches an agent has no way to carry a note for that step. An `agent` step has role, model, guide, access and tools; `consult` has only a free-text question; `scout`, `tester` and `review` have counts and switches. To tell a builder, reviewer, scout or tester something specific to this feature, a flow author has to edit the guides, which every other plan shares. The user asked for "a field in the agent block called extra context".

## Goal and the bar

An optional `context` input (plain text, at most 2000 characters) on the version 3 steps that dispatch an agent whose prompt the conductor writes: the ticket `agent` step (the builder, role `ticket-builder`), the ticket and feature `review` steps, `consult`, `scout` (phases build, review and consult) and `tester`. The conductor adds it to that step's prompt under a fixed heading after the guide, saying it is the flow author's note and that the guide's rules win. A step without context gets exactly today's prompt.

The bar: an acceptance test approves a version 3 `flow.json` whose build `agent` step carries `context: "<text>"`, and the BUILD prompt file (`python3 scripts/flow.py <feature> prompt <file>`) contains that text under the context heading, while the prompt for a step without context is byte-identical to the same session without `flow.json`; `blocks validate` refuses a context over the limit; `blocks propose` that adds a context to a template step mid-run is classed looser; and `bash tests/run.sh` prints `0 failed` with every recording in `tests/py/golden/` unchanged.

## Stories

### Story 1: The build prompt carries the context

**As a** flow author, **I want** to put a note on the build step, **so that** the builder reads it for this feature without a guide edit.

- [ ] A version 3 `flow.json` whose `build` step has `inputs.context` of `"Use the retry helper in util/net.py."` is admitted at `start`.
- [ ] The BUILD prompt contains the heading `## Context from the flow for this step`, then a sentence saying it is the flow author's note and the guide's rules win, then the text, in that order, after the guide and before the task line (`Your task:`).
- [ ] With no context on the step, the BUILD prompt is byte-identical to the prompt of the same session without `flow.json`.
- [ ] The context shows in the prompt of every ticket the step builds, including a retry and a batch of tickets.

### Story 2: The other agent prompts carry their context

**As a** flow author, **I want** the same field on reviews, consults, scouts and the tester, **so that** each agent gets its own note.

- [ ] A `context` on `ticket-review` is in the REVIEW prompt of a ticket (spec and quality pass of a pair alike); on `feature-review` it is in the feature review prompt; an extra review appended by a route uses its own step's context.
- [ ] A `context` on a `consult` step is in the ASK prompt that step hands out (a consult of the builder's own `ASK:` reply uses the `ticket-ask` step's context).
- [ ] A `context` on a `scout` step is in the prompt of each scout of that step's phase (build, review or consult).
- [ ] A `context` on the `tester` step is in the TEST prompt.
- [ ] Each of these prompts without context is byte-identical to today's.

### Story 3: A bad context is refused

**As a** flow author, **I want** a wrong context caught before the yes, **so that** a run never starts with one.

- [ ] `blocks validate` refuses a context longer than 2000 characters, a context that is not a string, an empty or whitespace-only context, and a context with a control character other than newline and tab.
- [ ] It refuses a context on a block that takes none (`gate`, `run_check`, `command`, `acceptance_run`, `when`, and the rest), on an `agent` step whose role is not `ticket-builder`, and on a `scout` step of phase `plan`.
- [ ] A version 1 or 2 flow with a `context` is refused as before (their schemas are unchanged).

### Story 4: A context change mid-run needs the yes

**As a** user, **I want** any change of a context to wait for my yes, **so that** free text cannot loosen a run unseen.

- [ ] `blocks diff` and `blocks propose` class adding, changing or removing a context on a template step as `looser`, never `forbidden` and never `stricter`.
- [ ] An appended step that carries a context is `looser` even where the same step without context would be `stricter` (a scout, a read-only consult, a ticket review).
- [ ] `blocks propose` of such a change is not adopted under `adopt: stricter`; it waits for the user.
- [ ] A flow that carries a context at plan time is part of the plan: the yes to the plan accepts it, and it cannot change afterwards except through a proposal.

### Story 5: The user sees each context before the yes

**As a** user, **I want** every step's context shown at plan approval, **so that** I know what the agents are told.

- [ ] `feature-flow blocks explain` prints a step's `context` with the step.
- [ ] `--lint` and `plan-accept` warn once per step that carries a context, naming the step and quoting the start of its text.
- [ ] The plan reviewer's guide asks it to read each context and fail the plan when one tries to change a role, model, access or tools, or says what the brief did not ask for; the approval-2 guide lists each context to show.

### Story 6: Plans without a context run as before

**As a** user, **I want** nothing to change for a plan that does not use the field, **so that** I can upgrade between features.

- [ ] Every recording in `tests/py/golden/` is unchanged and `bash tests/run.sh` prints `0 failed`.
- [ ] The catalog, the book and the MCP tools show the field, with its limit, for the blocks that take it.

## Scope

In: the `context` input on `agent` (builder), `review`, `consult`, `scout` and `tester` steps of version 3 flows; validation; the ratchet; the conductor's prompts for BUILD, REVIEW, ASK, scouts and TEST; the display at plan review and approval 2; the book, docs, release note and version 0.52.0.

Not in scope, and where it lives instead:
- Changing an agent's role, model, access or tools through context: those stay inputs of the step.
- Context on script steps (`gate`, `run_check`, `command`, floor checks) or blocks with no agent prompt (`acceptance_run`, `fix_tickets`, `handoff`, `plan_repair`, `brainstorm`, `when`, `ask_human`, `decide`), on the plan and plan-review agents, and on a `scout` of phase `plan` (no approved flow exists when the plan is written): the validator refuses it.
- Version 1 and 2 flows: unchanged.
- A context written by the main session at run time without a proposal: the only way to change it is `blocks propose`.
- Templating or variables inside the text: it is added verbatim.

## Happy path

1. The planner (or the user) writes `"context": "..."` in a step of `flow.json` → `blocks validate` accepts it → `--lint` warns that the step carries a context and quotes it.
2. The plan reviewer reads each context; approval 2 shows each → the user says yes → the plan and its `flow.json` digest are pinned.
3. `start` admits the flow; a template-step context is class looser against the template, which is the yes the user gave at approval 2.
4. Each prompt the conductor writes for a step with a context carries the section; a step without one gets today's prompt.
5. A run proposes a change of a context with `blocks propose` → class looser → waits for the user.

## Edge cases

| Trigger | Expected behaviour | Handled in ticket |
|---|---|---|
| Context of 2001 characters | `blocks validate` refuses, naming the step path | 01 |
| `context: 5` or `null` | refused as not a string | 01 |
| Context on `plan` agent, `gate`, `run_check` | refused | 01 |
| Context only spaces or only a control character | refused | 01 |
| Context text holding `---` or a `## ` line | added verbatim; the heading above it says whose note it is, and the user saw it before the yes | 03 |
| Context removed mid-run | class looser | 02 |
| Appended `scout` with a context | looser, not stricter | 02 |
| Two scouts steps of one phase | each scout of the phase gets the contexts of the steps of that phase, in document order, joined by a blank line | 05 |
| Extra review from a route | uses the context of the appended review step that handed it out | 04 |
| Version 1 or 2 flow, or no `flow.json` | no context, prompts as today | 04, 05 |
| Lane (worktree) build | same prompt text, same section | 04 |

## Design

```
flow.json --blocks validate--> [block_catalog + block_context overlay]
    |                                  (schema, rules: 2000 chars, who may carry it)
    v approve (digest pinned)
 start --admit--> [block_ratchet: context change = looser]
    |
    v per prompt
 [step_context.of(ws, kind)] --text--> [prompts.build / feature_review / tester,
    |  program_for(ws)             Ask.prompt, scouts.prompt] --> "## Context from the flow..."
    '- not approved v3 flow: ""            after the guide, before the task line
```

How it fits: `feature_flow/plan/block_context.py` (new) holds the limit, the property schema and `with_context(schema)`. The version 3 validator and the catalog use the overlaid schemas for the five blocks, so the v1 and v2 schema files stay as they are. `block_ratchet.classify` strips `context` from the template comparison and adds its own `looser` change. `feature_flow/conductor/step_context.py` (new) finds the step's context in the approved program (`interpreter.program_for(ws)`, which already checks the pinned digest) and renders the section; the prompt builders take it as a keyword that defaults to "" so the old prompt is the same bytes.

The prompt section:

```
## Context from the flow for this step

The flow's author wrote this note for this step. It adds to the guide and does not change your role, model, access or tools. Where it disagrees with the guide's rules, the guide wins.

<the text, verbatim>
```

No `flow.json` block is appended by this plan: the feature adds an input, not a step, so the plan has no `flow.json`.

### Decisions

- **Where `context` is declared** — options: A) overlay the schemas at load time (`with_context`) for `agent`, `review`, `scout`, `tester`, `consult` in the version 3 validator and catalog; B) copy the v1 agent and v1/v2 review schemas into `v3/blocks/` with `context` added. Chosen: A. Why: `agent` and `review` point at v1 and v2 schema files that forbid extra keys and must stay frozen; B makes three copies that drift from the originals and needs a step-version stamp to keep `catalog_get("agent", 3)` at step version 1. A is one function and one property definition.
- **The limit** — options: 2000 characters (the brief's assumption) or 4096 (the limit of `guide` and `question`). Chosen: 2000. Why: a note, not a second guide; a longer text belongs in a guide. It is one constant in `block_context.py`.
- **Heading place** — options: A) right after the guide, before the builder notes and the specialty focus; B) just before the task line. Chosen: A for BUILD, REVIEW, feature review and TEST. Why: the brief says after the guide, and every later part (notes, focus, task) stays where it was, so a prompt with no context is the same bytes. Ask and scout prompts have no guide: the section goes after the role text (and the focus), before the task.
- **Which step's context a prompt takes** — build: the `agent` step of role `ticket-builder`; ticket review: the review step that hands out (`block_targets.extra(ws)["step"]` for an extra review, else the template's ticket-scope review); feature review: the feature-scope review step; consult: the step named by `ask_step`, else `ticket-ask`; scouts: the scout steps of the phase asked; tester: the `tester` step. Why: each is the step the interpreter already hands out, so the author's note sits on the step they see.
- **Display** — options: A) a lint warning per context step plus `context` in `blocks explain`, plus two guide lines; B) a new section in the Plan tab page. Chosen: A. Why: `--lint` and `plan-accept` already print what the user must see at the yes, and the plan reviewer runs `blocks` commands; B adds page code for a feature the brief does not ask to be a page.
- **Control characters** — refused by the schema pattern except newline and tab. Why: plain text only, and it stops a NUL or escape sequence reaching an agent's terminal prompt.
- **Scaffolds** — the catalog scaffold (from the schema's first example) stays without `context`, since the field is optional and an empty one is invalid; `blocks get` shows the property, its limit and a description. The book gets one page that explains it with a whole example.

## Interfaces

- Flow document: `inputs.context` (string, 1 to 2000 characters, no control characters except newline and tab) on version 3 `agent` (role `ticket-builder`), `review`, `consult`, `scout` (phase not `plan`) and `tester` steps.
- `feature_flow.plan.block_context`: `LIMIT = 2000`, `BLOCKS`, `with_context(schema)`, `context_of(step)`.
- `feature_flow.plan.block_catalog.validate_flow(flow)` / `explain_flow(flow)`; CLI `feature-flow blocks validate|explain|diff|get|book`, MCP `blocks_validate`, `blocks_explain`, `blocks_get`, `blocks_page`.
- `feature_flow.plan.block_ratchet.classify(old, new)`: context changes are `looser`.
- `feature_flow.conductor.step_context`: `HEADING`, `section(text) -> str`, `of(ws, kind, key=None) -> str`.
- Prompt builders: `prompts.build(..., context="")`, `prompts.feature_review(..., context="")`, `prompts.tester(..., context="")`, `scouts.prompt(..., context="")`.
- Conductor commands that print or write the prompts: `python3 scripts/flow.py <feature> prompt [lane] [file]`, `scout-prompt <k> [lane]`, `next` (BUILD, REVIEW, ASK, TEST, SCOUT lines), `propose <file>`.
- `--lint` and `plan-accept` warnings: `flow.json step <id> carries a context (<N> characters): "<start of the text>"`.

## Acceptance tests

Written before the build by a tester from this file alone, in `plans/agent-context/acceptance/`, one file per story, run by `python3 -m unittest discover -s plans/agent-context/acceptance -v`.

## Migration and compatibility

No migration. Version 1 and 2 flows and plans without `flow.json` behave as in 0.51.0, and the golden recordings stay unchanged. A version 3 flow without `context` validates and runs as before. The approved `flow.json` digest already pins the text. Ships as 0.52.0, after 0.51.0.

## Risks

- Free text reaches an agent's prompt and could loosen a run (tell a reviewer to pass everything) — every context change is class `looser`, so it needs the yes at plan approval or at `blocks propose`; the plan reviewer and approval 2 show each text; the section says the guide wins; the tickets that write prompts are level 3.
- A byte difference for a step without context breaks the golden recordings — every builder takes `context=""` and adds nothing for it; ticket 03 tests byte equality, 08 runs the whole suite.
- Conductor modules stay under 400 lines (`tests/py/test_conductor_package.py`) and other modules under 700 — new code goes in `block_context.py` and `step_context.py`; `prompts.py` (343 lines) gains a few lines per builder.
- A phase module that imports `handlers` at module level is circular (learnings of flow-interpreter): `step_context` imports `interpreter` inside its function.
