# Dynamic flow — Spec

## Problem

The user asked whether a Block Flow step can route the run, or change the next steps, from what the user answers or from what an agent thinks is best. Today it cannot. The block language describes routes (`when`, `ask_human`, `review.on_fail`) and the `explore` template routes Go/No-go, but the conductor runs only the mode's built-in template plus appended `run_check` steps: `block_admission._extra` refuses anything else with `unsupported Block Flow step`. The nine MCP tools only read, and the only change a run can make to itself is `blocks add-check`. Each repo and each ticket needs its own path: a ticket that touches sign-in code should get a security review even at level 2, and a ticket that failed twice should have a fresh architect choose what happens next.

The design was chosen in a brainstorm (`brainstorm.md`, option A, "hooks first") from the sketch `docs/research/dynamic-block-flows.md` (commit caec831), which the user read. This spec copies what builders need from both, so no builder has to open them.

## Goal and the bar

An approved Block Flow routes the run at five conductor boundaries (before build, after build, after review, on fail, after tickets): by facts the script measures (`when`), by a fresh read-only role's pick (the new `decide` block) or by the user's (`ask_human`, with a default for unattended runs). An agent can propose a change to the running flow (`blocks propose`, CLI and MCP), which the script adopts, asks the user about, or refuses under a ratchet: stricter, scope, looser, forbidden. The book of blocks is written once and served both as `guides/flow-book.md` and, read-only, over the MCP as chapters and pages. A plan without `flow.json` runs exactly as 0.49.0.

**The bar.** All of these hold:

1. The feature's acceptance tests pass (`python3 -m unittest discover -s plans/dynamic-flow/acceptance -v` ends with `OK`), driven by a scripted driver with no model:
   1. a plan without `flow.json` runs exactly as 0.49.0 (the golden runs, `tests/py/golden/`, unchanged since 814d790);
   2. a ticket whose diff touches a path named by a `when` `touches` gets the extra security review, and one that does not, does not;
   3. a twice-failed ticket reaches a `decide`, the named role's pick is followed, and a pick outside the options stops the run;
   4. under auto, `ask_human` takes its default;
   5. a stricter proposal is adopted with `adopt: stricter`, a scope proposal that adds a ticket waits for the user's yes, a looser one is refused under auto, and a forbidden one is always refused;
   6. a flow whose path to done skips the floor fails validation;
   7. the MCP lists the book's chapters, and a block's page gives its parameters, an example that passes `blocks validate`, and its ratchet class.
2. `bash tests/run.sh` stays green (it ends with `N passed, 0 failed` and exits 0).

## Stories

### Story 1: A plan without a flow runs as before

**As** a user with an existing plan, **I want** nothing to change when my plan has no `flow.json` (or a version 1 one), **so that** upgrading is safe mid-project.

- [ ] Every golden run in `tests/py/golden/` replays byte for byte (`python3 -m unittest discover -s tests/py -p "test_golden.py"` prints `OK`, and `git diff --exit-code 814d790 -- tests/py/golden` prints nothing).
- [ ] A plan with a version 1 `flow.json` that appends a `run_check` behaves as in 0.49.0: the same lines, the same version 1 `block_run` evidence, the same `blocks progress` JSON (no `routes`, `changes` or `pending` keys).
- [ ] `feature-flow blocks validate` of a version 1 flow prints the same JSON as 0.49.0 (its `checks` stay `["schema", "local_graph"]`).
- [ ] A version 1 flow that appends a `command` step still stops `start` with `unsupported Block Flow step`.

### Story 2: Facts send a ticket to an extra review

**As** a user whose repo has sensitive paths, **I want** a `when` that matches a ticket's diff to send that ticket to an extra review with a specialty, **so that** sign-in code gets a security review even at level 2.

- [ ] With the example flow of § Interfaces (a `when` `touches: "src/auth/"` at `after_review` routing to a `review` with `specialty: "security"`), a ticket whose build changes a file under `src/auth/` gets one more `REVIEW <ticket> <NN> <sha>` line after its normal reviews pass, and `prompt` for that review names the security specialty's focus topics.
- [ ] A ticket whose diff does not touch `src/auth/` passes after its normal reviews, with no extra `REVIEW` line.
- [ ] Both outcomes are recorded as routes: the run's log (`.feature-flow/state/flow-<feature>.log`) has the event `BLOCK-ROUTE auth-touch then script` on the first ticket's line and `BLOCK-ROUTE auth-touch none script` on the second's (`none` because the step has no `otherwise`).
- [ ] A FAIL verdict from the extra review sends the ticket back to build (its `on_fail` is `build`), counted as a rework round.

### Story 3: A fresh role decides after two failures

**As** a user, **I want** a ticket that failed twice to be handed to a fresh read-only role that picks the next move from a fixed menu, **so that** the run does not grind on a ticket whose plan is wrong.

- [ ] With the example flow (a `when` `failures: {"at_least": 2}` at `on_fail` routing to the `decide` step `next-move`, `by: "flow-architect"`), the second time a ticket is sent back `next` prints `DECIDE flow-architect <ticket> next-move` (with the lane word as on `BUILD` lines when lanes run), not `BUILD`.
- [ ] `decide next-move prompt` prints the question, each option's id and label, the default and the measured facts, and asks for a reply ending with one line `DECIDE: <option id> <reason>`.
- [ ] `decide next-move <file>` with a reply ending `DECIDE: rebuild Build again with the findings` prints `OK next-move rebuild` and exits 0, and the next `next` prints `BUILD <ticket> ...`; the log has `BLOCK-ROUTE next-move rebuild flow-architect`.
- [ ] A reply whose pick is not an option id (`DECIDE: teleport ...`) makes `decide` print a line starting `STOP` that names the options and exit 1; every later `next` exits 1 with a `STOP` naming the step, until a valid pick is given with `decide`.
- [ ] Once the step has asked `max` times for a ticket, it takes its `default` without asking, logged as `BLOCK-ROUTE next-move halt limit`.

### Story 4: An unattended run takes the default

**As** a user who starts a run with `auto` (or another agent drives it), **I want** every `ask_human` step to take its default without stopping, **so that** an unattended run never waits for a person who is not there.

- [ ] With `FLOW_AUTO=1` on `start` (or `FLOW_DRIVER=agent`), a flow whose `ask_human` step hangs at `before_build` hands out `BUILD` directly; the log has `BLOCK-AUTO` once and `BLOCK-ROUTE <step> <default> default`.
- [ ] Without it, the same flow prints `ASK-HUMAN <ticket> <step>`, and `decide <step> <file>` with the user's pick prints `OK <step> <option>` and logs `BLOCK-ROUTE <step> <option> user`.
- [ ] Under auto, a `decide` step still asks its role (`DECIDE ...`): only `ask_human` takes its default unasked.

### Story 5: A run proposes a change to its own flow

**As** a user, **I want** an agent's mid-run change to the flow sorted by a ratchet, **so that** a run may get stricter by itself, gets more scope or looser only with my yes, and never crosses the floor.

- [ ] In a run whose approved flow says `"adopt": "stricter"`, a proposal that adds a `run_check` registered in `commands.md` (a `Block check <id>:` line) is adopted at once: `propose` prints `CHANGE stricter <digest>` then `ADOPTED stricter <digest>`, commits `flow.json`, and the next ticket runs the check.
- [ ] A proposal that adds a ticket prints `CHANGE scope <digest>` and `APPROVAL <digest>` and commits nothing; `next` exits 1 with a `STOP` saying a Block Flow change waits for the user's yes, even under auto; `feature-flow blocks propose <feature> --approve <digest>` commits the new ticket and `flow.json`, and the run builds the new ticket in its graph order; `--discard <digest>` restores the files.
- [ ] Under auto, a looser proposal (one that removes an appended step) prints `REFUSED looser <digest>: ...` and exits 1; the run goes on with the flow it had.
- [ ] A forbidden proposal (one that appends a `command` step, edits a template step, names an unregistered check, or adds a ticket with a `Floor:` line) prints `REFUSED forbidden <digest>: ...` and exits 1, in every mode, with or without auto.
- [ ] Every proposal, whatever its outcome, is recorded: the log has `BLOCK-CHANGE-<CLASS> <first 12 characters of the digest> <outcome>` (`adopted`, `pending`, `approved`, `refused` or `discarded`), the class in capitals.

### Story 6: A flow that skips the floor is refused

**As** a user, **I want** the validator to refuse a flow on which any path to done skips the floor, **so that** no route and no adopted change can bypass the floor guard, the footprint check, test-first, a review of every ticket, the gate or the acceptance checks.

- [ ] `feature-flow blocks validate` of a version 2 flow made from `blocks mode careful` with the `floor-guard` step removed (its id removed from `tickets.inputs.steps`, and `footprint` made to need `ticket-gate`) exits 1 and prints JSON with `"valid": false` and an issue whose message starts with `floor:` and names `floor-guard`.
- [ ] The same refusal for a `decide` without a `default`, a `decide` whose `by` is a role that may write (`ticket-builder`), an option that routes to `build` on a step without a bound, and a flow looser than its mode's template without an `unsafe` mark.
- [ ] The five built-in mode templates, written as version 2 flows, validate with no floor issue, and `checks` for a version 2 flow is `["schema", "local_graph", "floor"]`.

### Story 7: The book over MCP

**As** an agent composing a flow, **I want** the book of blocks served over the MCP in chapters and pages, **so that** I learn each block's parameters, a valid example and what adding it costs, from the same source as `guides/flow-book.md`.

- [ ] The MCP tool `blocks_book` lists the chapters in order: `reading-a-flow`, `doing-work`, `proving`, `scheduling`, `choosing-the-path`, `changing-a-running-flow`, `recipes`, each with its title and its pages' ids and titles.
- [ ] `blocks_page` with `{"page": "decide"}` returns the page: its purpose, its parameters (each with name, type, whether it is required, from the block's schema: `by`, `question`, `options`, `default`, `max`), an example flow, the ratchet class of adding it (`stricter`) and the evidence it leaves.
- [ ] Every block type has a page, and every page's example passes `blocks_validate` (and `feature-flow blocks validate`).
- [ ] `feature-flow blocks book` prints the same chapters as JSON, `feature-flow blocks book <page>` the same page, and `feature-flow blocks book --markdown` prints exactly the text of `guides/flow-book.md`.

### Story 8: Agents write through the MCP only with the run's token

**As** a user, **I want** the MCP write tools off unless I start the server with `--write`, and the run-changing ones to need the run's session token, **so that** an agent cannot change a run it does not own and never approves for me.

- [ ] `feature-flow blocks mcp` lists the read tools only: the nine of 0.49.0 plus `blocks_book` and `blocks_page`, all with `readOnlyHint` true; `blocks_diff` and `blocks_pending` are not listed and are `unknown_tool`.
- [ ] `feature-flow blocks mcp --write` adds `blocks_diff` and `blocks_pending` (`readOnlyHint` true) and `blocks_save_draft`, `blocks_propose` and `blocks_decide` (`readOnlyHint` false).
- [ ] `blocks_save_draft` writes `.feature-flow/state/draft/<feature>/flow.json` only when the draft folder exists and the flow validates (floor included); an invalid flow returns an error result with the issues and writes nothing; it never writes under `plans/`.
- [ ] `blocks_propose` and `blocks_decide` run the trusted runner with the `session` and `trust` they are given; a wrong session returns an error result with code `session_refused` and changes nothing. Each result carries the next `trust` token.
- [ ] `blocks_decide` refuses an `ask_human` step (code `user_decision`) and a `role` other than the step's `by` (code `wrong_role`). No tool takes an approval: `blocks_propose` returns the class, digest and outcome, and a scope or looser change stays pending until the user approves it in the terminal or the chat by its digest.
- [ ] With `--write`, `blocks_diff` with an inline flow returns its mode, its overall class and each change from the mode's template with its class; `blocks_pending` with a feature returns the decisions and the proposal waiting, each with who may answer it.

### Story 9: The user sees routes and changes

**As** a user, **I want** every route and change in the run's records and on the page, **so that** I can see what the flow decided and why.

- [ ] For a run with version 2 evidence, `feature-flow blocks progress <feature>` includes `routes`, `changes`, `pending` and `current_step`; `feature-flow blocks replay <feature>` lists route and change events in sequence order with the plan's other events.
- [ ] `feature-flow report <feature>` prints a `Block Flow` part with one line per route (step, selected, by, ticket) and one per change (class, digest prefix, outcome).
- [ ] `flow-status.py <feature> --eval` writes a `block_flow` object into `eval.json` with route counts by who decided and change counts by outcome.
- [ ] `feature_flow.pages.flow_plan.flow_markdown(...)` (the text of the Build step's Flow section; `build_section` marks the step current) prints labelled literal blocks. For a run with version 2 evidence: `Current step` (the waiting decision's or change's step, else the latest route's, else none); per pending decision `Decision` (the step id), `Ticket`, `Answered by` (a role slug or `user`), `Options` (the option ids) and `Default`; per change `Change` (the digest prefix), `Class` (`stricter`, `scope`, `looser` or `forbidden`), `Outcome`, `Digest` (the full digest) and, for a waiting one, the two commands that approve or discard it (`feature-flow blocks propose <feature> --approve <digest>` and `--discard <digest>`); per route `Route` (the step id), `Selected`, `By` and `Reason`. With version 1 evidence the section is the 0.49.0 text.
- [ ] A run with version 1 evidence shows exactly what 0.49.0 showed.

### Story 10: The planner proposes a tailored flow

**As** a user, **I want** the planner to write a `flow.json` when my brief asks for routes, and the plan reviewer and the plan check to hold it to the floor, **so that** a tailored flow is approved with the plan.

- [ ] `guides/plan.md` tells the planner when and how to write `flow.json` in the draft (from `blocks mode <mode>`, the book, `blocks validate` and `blocks diff`); `guides/plan-review.md` tells the plan reviewer to check it.
- [ ] `flow-status.py <feature> --lint` on a plan whose `flow.json` fails validation exits 1 with an error line naming `flow.json` and the first issue; a valid one passes; a plan without `flow.json` gets no new line.
- [ ] `plan-accept` refuses a draft whose `flow.json` fails validation (it runs the same lint).

## Scope

In: version 2 block schemas (`decide`, `ask_human` default, per-option `then` and `max`, more `when` facts, `review.specialty`, the `at` boundary field, the flow's `adopt` and `unsafe` marks), with version 1 flows unchanged; a floor layer in the validator; admission of appended `when`, `decide`, `ask_human`, `review`, `run_check` and read-only `agent` steps at the boundaries; the conductor measuring facts, evaluating `when` and recording routes; `DECIDE` and `ASK-HUMAN` handling through a new `decide` command, with defaults under auto and agent; a pure ratchet classifier; `blocks propose` (conductor command `propose`, CLI wrapper) for flow changes and new tickets; `blocks diff` and `blocks pending`; MCP read tools (`blocks_book`, `blocks_page`) and tools behind `--write` (`blocks_diff`, `blocks_pending`, `blocks_save_draft`, `blocks_propose`, `blocks_decide`); the book (one source, rendered as `guides/flow-book.md` and served over the CLI and MCP); the planner and plan reviewer guides and the plan lint for `flow.json`; routes and changes in `blocks progress`, `blocks replay`, `feature-flow report`, `eval` and the Flow tab; the skill lines for the new conductor lines; docs and the 0.50.0 release.

Not in scope:

- The full graph runner (the conductor executing the whole flow graph; brainstorm option B): a later feature, only if hooks prove too narrow.
- A drag-and-drop editor, and an approve button on the page: the Flow tab shows the digest and the commands; the yes comes in the chat or the terminal, as for `blocks add-check`.
- GitHub Actions.
- Approving a scope or looser change through MCP: never; the user approves by digest in the chat or the terminal.
- Any change to the floor guard's rules, the footprint check, read-only roles or test-first: unchanged; the floor layer only checks that a flow keeps them.
- Any change to `scripts/flow-trust.py`, whose hash the skills pin.
- Editing existing tickets mid-run: plan repair, as today (`replan-prompt repair`).
- Changing the mode template's own steps (gate cadence, lanes, reviewers) mid-run: a forbidden change here; the mode and commands.md set them.

## Happy path

1. The user's brief asks for a security review on sign-in code. The planner writes `flow.json` in the draft (the careful template plus appended steps), checks it with `feature-flow blocks validate` and `blocks diff`, and the plan reviewer checks it → `flow-status.py --lint` passes → the user approves the plan.
2. `start` admits the version 2 flow → `next` prints `BUILD` for ticket 01 → the builder changes `src/auth/login.py` → its checks and reviews pass → at `after_review` the conductor measures the diff, `auth-touch` matches, the route is recorded → `next` prints one more `REVIEW` for the security review → it passes → the ticket is resolved.
3. Ticket 02 fails its review twice → at `on_fail` `twice-failed` matches → `next` prints `DECIDE flow-architect <ticket> next-move` → the session runs `decide next-move prompt`, spawns a fresh `flow-architect`, saves its reply and runs `decide next-move <file>` → `OK next-move consult` → `next` prints `ASK po <ticket> ...` → the answer is recorded → `next` prints `BUILD` again.
4. A reviewer suggests a migration check → the session proposes it: `feature-flow blocks propose <feature> <proposal file>` → `CHANGE stricter <digest>`, `ADOPTED stricter <digest>` because the flow says `adopt: stricter` → later tickets run the check.
5. The run needs one more ticket → `blocks propose` with a new ticket file → `CHANGE scope <digest>`, `APPROVAL <digest>` → the session shows the user the diff → on the user's yes, `blocks propose <feature> --approve <digest>` commits it → the run builds it.
6. `DONE` → `feature-flow report` and the Flow tab list every route and change.

## Edge cases

| Trigger | Expected behaviour | Handled in ticket |
|---|---|---|
| A version 1 `flow.json`, or none | Exactly as 0.49.0: same lines, evidence, JSON and golden runs | 01, 04, 13 |
| A version 2 flow that changes a template step | `start` stops with `Block Flow must keep the built-in <mode> template intact`, as today | 04 |
| A version 2 flow marked `unsafe` | It may validate, but `start` stops: `Block Flow marked unsafe cannot run` | 04 |
| An appended `command`, `tool`, `page`, `parallel`, `use_flow`, `gate` or `for_each_ticket` step, or an `agent` that may write | `start` stops with `unsupported Block Flow step <id>` | 04 |
| An `after_review` step in a `small` flow | `start` stops: small defers ticket reviews to the feature review, so the boundary is never reached | 04 |
| A `decide`, `ask_human` or `review` at `after_tickets` | Refused by admission: only `when` and `run_check` hang after tickets | 04 |
| A review `specialty` that is not registered (built-in or the plan's `specialties.json`) | `start` stops naming the specialty | 04 |
| `explore` flows | No `tickets` step, so no boundary steps; admission refuses them as today's appended steps are | 04 |
| A `when` fact the conductor cannot measure at that boundary (a ticket fact at `after_tickets`) | Refused by the validator: the condition names a fact the boundary does not have | 01, 05 |
| Two boundary steps at one boundary | They run in flow order; a route to `stop` or `build` ends the boundary | 05 |
| A route to `stop` | `STOP <ticket> stopped by Block Flow step <step>: <reason>`, exit 1, and every later `next` prints it until the user resets the ticket or re-plans | 05 |
| A run_check reached by a route fails | The ticket is sent back with the check's output, as an appended ticket check is today | 05 |
| An extra review FAILs | Sent back to build, a rework round; after its `rounds`, the run stops as at today's round cap | 06 |
| A consult's role answers `ANSWER: USER` | The question goes to the user as today's ASK to the user does | 06 |
| A pick outside a decision's options | `decide` exits 1 with `STOP`; `next` stops until a valid pick | 07 |
| `decide <step> ...` when no such decision is pending, or for a step of another ticket | `STOP no Block Flow decision <step> is pending`, exit 1, nothing recorded | 07 |
| A decision reached more than `max` times for one ticket | Takes its `default`, `by` `limit` | 07 |
| A decision pending in a lane | `DECIDE`/`ASK-HUMAN` carry the lane word; `decide` takes the lane as its last argument | 07 |
| A second proposal while one waits | `STOP a Block Flow change <digest12> is already waiting` | 08 |
| A proposal that fails validation (floor included) | `REFUSED forbidden <digest>: invalid Block Flow at <path>: <message>` | 08 |
| A stricter proposal without `adopt: stricter` | Waits for the user's yes; under auto or agent it is refused (nobody can say yes) | 08 |
| A proposal that adds `adopt: stricter` or removes an appended step | Looser: the user's yes, refused under auto or agent | 08 |
| An approval with a digest that does not match the waiting draft | `STOP`, nothing committed, the draft still waits | 08 |
| A proposed ticket whose number is taken, whose header has `Floor:`, or that edits an existing ticket | Forbidden: refused | 09 |
| A proposed ticket that breaks the plan check (a cycle, an unknown blocker) | Forbidden: refused with the plan check's first problem | 09 |
| `blocks_save_draft` for a feature with no draft folder, or a name that is not a plain folder name | Error result, nothing written | 10 |
| An MCP write tool called on a server started without `--write` | `unknown_tool`, as for any unlisted tool | 10 |
| A book page id that does not exist | Error code `unknown_page` (CLI exit 2, MCP error result) | 11 |
| `flow.json` in a draft when the `blocks` extra (jsonschema) is missing | `--lint` warns that it could not validate it | 12 |
| Version 2 evidence edited by hand (a route without its sequence, a change with a bad digest) | `blocks progress` reports the evidence as invalid, as for version 1 | 04, 13 |
| A run paused at a `HANDOFF` on 0.49.0 with a version 1 flow resumes on 0.50.0 | Goes on with version 1 evidence | 04 |

## Design

The conductor keeps its phases; the flow hangs extra steps at five boundaries, and their routes go to a fixed set of targets. Chosen in the brainstorm (option A):

```mermaid
flowchart LR
  Cond[Conductor phases, unchanged] --> B{Boundary: before build, after build, after review, on fail, after tickets}
  B --> W[when: facts the script measured]
  B --> D[decide / ask_human: a read-only role or the user picks]
  W --> T[Fixed route targets: build again, consult, extra review, check, ask user, stop]
  D --> T
  P[blocks propose: CLI and MCP] --> R{Ratchet: stricter, scope, looser, forbidden}
  R --> F[(flow.json, tickets)]
  classDef blue fill:#e0eafb,stroke:#2f6fdb
  classDef green fill:#e1f1e3,stroke:#2f8a3e
  classDef red fill:#fbe1e1,stroke:#c62828
  class Cond,W,D,T,P blue
  class F green
  class R red
```

**Where each boundary sits** (search hints, no line numbers):

| Boundary (`at`) | When it runs | Where in the code |
|---|---|---|
| `before_build` | before each `BUILD` of a ticket is handed out (every attempt) | `Build.hand_out` in `feature_flow/conductor/phases/build.py` |
| `after_build` | after the ticket's build checks pass, before its review | `Build.judge`, at the call to `block_runtime.ticket(ws)` |
| `after_review` | after the ticket's reviews pass, before it is resolved | `Review.judge`, before `ws.pass_ticket()` |
| `on_fail` | when the ticket is sent back by a failed check or a failed review | `Build.judge` and `Review.judge`, before each `ws.send_back(...)` |
| `after_tickets` | once every ticket is resolved, before the end of the run | `block_runtime.finish`, called from `feature_flow/conductor/schedulers/end.py` |

**Route targets.** A `when`'s `then` and `otherwise`, and each `decide` or `ask_human` option's `then`, list targets, run in order:

| Target | What happens |
|---|---|
| a `run_check` step | runs the named check from `commands.md` for this ticket; a failure sends the ticket back with its output |
| a `review` step (`scope: ticket`, optional `specialty`) | one more `REVIEW` of the ticket, with that reviewer specialty; FAIL routes to its `on_fail` |
| an `agent` step with `access: read` and a consult role | a consult: `ASK <role> <ticket> ...` (role `architect`, `designer` or `po`), the step's `reason` as the question; its answer goes to the next build as today's ASK answers do |
| a `when`, `decide` or `ask_human` step | evaluated or asked in turn |
| `build` (route word) | the ticket goes back to build with the step's reason, counted as a rework round (at `before_build` it means carry on) |
| `stop` (route word) | the run stops for the user with the step's reason |
| empty `then` (options only) | carry on with the mode's next step |

**Facts** (`when` conditions; `failures`, `attempt`, `check`, `diff_lines`, `budget_spent` and `consult` are new):

| Condition | True when | Boundaries |
|---|---|---|
| `mode`, `level`, `ticket_field`/`equals`, `decision`/`choice`, `review`/`verdict`, `all`, `any`, `not` | as version 1 describes them; `level` is the ticket's measured level | ticket boundaries (`mode` everywhere) |
| `touches` | a path the ticket changed since its base matches, with the `Sensitive:` matcher (a folder ends with `/`, a `*` glob crosses folders) | `after_build`, `after_review`, `on_fail` |
| `failures: {"at_least": N}` | the ticket has been sent back at least N times in this run, the current failure included | ticket boundaries |
| `attempt: {"at_least": N}` | the ticket's build attempt number is at least N | ticket boundaries |
| `check: <id>`, `result`: `passed` or `failed` | the last result of that check for this ticket (an appended `run_check` id, or `floor-guard`, `footprint`, `test-first`, `done-when`, `ticket-acceptance`) | `after_build`, `after_review`, `on_fail` |
| `diff_lines: {"at_least": N}` | lines added plus removed since the ticket's base (the feature's base at `after_tickets`) | all but `before_build` |
| `budget_spent: {"at_least_percent": N}` | at least N percent of the run's time budget is spent (false without a budget) | all |
| `consult: <step>`, `outcome`: `given` or `user` | that consult step's last answer for this ticket ended `ANSWER: GIVEN` or `ANSWER: USER` | ticket boundaries |

**The ratchet.** One pure function over two flow documents (and the new ticket files):

| A change that... | Class | Who adopts it |
|---|---|---|
| appends a registered `run_check`, a `review`, a consult `agent`, a `when`, a `decide` or an `ask_human` (each valid for its boundary); removes `adopt` or `unsafe` | **stricter** | the script, when the approved flow says `"adopt": "stricter"` (any mode); otherwise the user's yes; refused under auto or agent without `adopt` |
| adds a ticket | **scope** | the user's yes, in every mode (as a re-plan) |
| removes or changes an appended step, adds `adopt`, or anything the table does not name | **looser** | the user's yes; refused under auto or agent |
| changes, removes or adds a template step; changes `flow` (the mode); adds `unsafe`; appends a step of another type or an `agent` that may write; names a check not registered in `commands.md`; a `decide` whose `by` may write; a new ticket with a `Floor:` line, a taken number or an edit to an existing ticket; a flow that fails validation | **forbidden** | nobody; refused and recorded |

The overall class is the most severe change's: forbidden, then looser, then scope, then stricter, then `none`.

**The floor layer** (version 2 flows that build, that is, have a `for_each_ticket`): every path to done keeps, per ticket, a workspace `agent` build followed by `floor-guard`, `footprint` and `test-first`; a review of every ticket (a ticket-scope `review` in the ticket's steps, or a feature-scope `review` after `tickets`); a gate that runs `Test` at least once (cadence `each`, `batch` or `end`); and `ticket-acceptance`, per ticket or in an end gate's `checks`. A path takes each `when` both ways and each option of each decision. Every cycle is bounded: an option that routes to `build` needs `max` on its step and a `default` that does not route to `build`; a `when` that routes to `build` is bounded by the level's rework rounds. Every `decide` and `ask_human` outside the template has a `default`; every `decide`'s `by` is a read-only role; a flow looser than its mode's template needs an `unsafe` mark, and even then may not drop a floor item.

**Evidence.** A run with a version 2 flow keeps version 2 `block_run` evidence in the state file: the version 1 fields plus `auto`, `routes`, `changes` and `pending`, sharing one sequence counter with revisions and check attempts. The log gets `BLOCK-AUTO`, `BLOCK-ROUTE <step> <selected> <by>`, `DECIDE`, `ASK-HUMAN` and `BLOCK-CHANGE-<CLASS> <digest12> <outcome>` events.

**The book.** One source: `feature_flow/plan/block_data/v2/book.json` holds the chapter list and, per page, its purpose, the evidence it leaves and its example's appended steps; the parameters come from the block schemas, the example is the mode template plus those steps, and the ratchet class is computed by the classifier. `feature_flow/plan/block_book.py` serves it to the CLI and the MCP and renders `guides/flow-book.md`; a test fails when the file and the render differ.

### Decisions

- **How routing runs** — options: hooks at the conductor's boundaries (A); the conductor runs the whole flow graph (B). Chosen: A. Why: the user's Decided line ("hooks first"); it grows the `run_check` admission that already works and keeps the golden runs green. B is out of scope.
- **Where version 2 lives** — options: a new `feature_flow/plan/block_data/v2/` with only the new and changed block schemas and a version 2 flow schema, version 1 files untouched; or the version 1 schemas edited in place. Chosen: the new folder. Why: version 1 outputs are pinned by tests and by 0.49.0 users, and `version: 1` must keep one meaning.
- **Step versions** — options: a step's `version` names the folder its block schema lives in (`when`, `ask_human`, `review` at 2 when they use new fields, everything else at 1, `decide` born at 2); or every step of a version 2 flow at version 2. Chosen: the first. Why: the template's steps stay byte for byte the same inside a version 2 flow, which admission requires; the sketch drew `decide` at version 1, but one rule ("the version names the folder") is easier to check.
- **How a step names its boundary** — options: an explicit `at` field on each appended root step; encoding the boundary in `needs`. Chosen: `at`. Why: `before_build` and `on_fail` have no step to need, and `needs` keeps one meaning (order). Root appended steps are still listed in the template's container (`tickets.inputs.steps` for ticket boundaries, `build-approved.inputs.then` for `after_tickets`), so the graph shows where they hang.
- **Route targets** — options: the route words `build` and `stop` plus step ids and an empty `then` for carry on; new `stop`/`rebuild` block types. Chosen: route words. Why: a fixed menu, as the brainstorm draws it, with no new blocks to run.
- **What hangs after tickets** — options: only `when` and `run_check`; every kind. Chosen: only those two. Why: decisions, reviews and consults act on a ticket, and after tickets there is none; the feature review already exists.
- **Who answers `decide`** — options: a fresh read-only role (`ticket-reviewer`, `flow-architect`, `flow-designer`, `flow-po`, `flow-skeptic`); the session. Chosen: a fresh role (brief, Unsure, kept). Why: the one who did the work does not choose how it is judged, as with the fresh reviewer.
- **How a pick is recorded** — options: a new conductor command `decide <step> prompt|<file> [lane]`; a `decide` phase in the phase registry, recorded through `verdict`. Chosen: the command. Why: it names the step, so a stale reply cannot answer a newer decision, the phase registry and its pinned transition table stay as they are, and the MCP's `blocks_decide` maps onto it one to one.
- **How the user's `ask_human` pick arrives** — options: the same `decide` command, the session writing the user's answer; a committed `## Consulted (user)` section as today's user questions. Chosen: `decide`. Why: no commit per answer, and the same check against the options; the evidence records `by: user`. The MCP never records a user's pick.
- **How the conductor knows the run is unattended** — options: `FLOW_AUTO=1` on `start` (and `FLOW_DRIVER=agent`), recorded with the flow; the skill answering defaults itself. Chosen: `FLOW_AUTO`. Why: the conductor can then prove the default was taken and refuse looser changes; it is recorded in the Block Flow evidence, which exists only with an active Block Flow, so the golden runs do not change.
- **The shape of a proposal** — options: a whole new flow document plus new ticket files; a JSON patch. Chosen: the whole document. Why: validation, admission and the classifier all work on two documents, as the brief says.
- **Which plan edits a proposal may make** — options: add tickets only, with edits staying with plan repair; edit open tickets too. Chosen: add only (brief, Unsure, kept). Why: plan repair already fixes a stopped ticket's gaps, with its own checks.
- **A stricter change without `adopt` under auto** — options: refuse and record; wait for a yes nobody can give. Chosen: refuse. Why: an unattended run should not stop for a change it can do without; the flow can say `adopt: stricter` to allow it. A scope change waits even under auto, as a re-plan does (the brief's bar).
- **Sharing the add-check machinery** — options: move the draft, commit, discard and recovery helpers out of `block_add_check.py` into a new `block_commit.py` that both use; copy them. Chosen: move. Why: one commit path; `blocks add-check` behaves as before.
- **MCP write gating** — options: `blocks_save_draft` needs only `--write` (it writes only the draft folder, and planning has no run session), while `blocks_propose` and `blocks_decide` need `--write` plus the run's session and trust token through the trusted runner; one rule for all three. Chosen: the first. Why: with one rule the planner could never save a draft.
- **Which of the brief's five MCP tools need `--write`** — options: only the three that write, with `blocks_diff` and `blocks_pending` listed always; all five behind `--write`. Chosen: all five, as the brief and the user's Unsure line say (the session kept the brief's wording while the user is away; the user can relax it later). Cost: an agent planning a flow without `--write` uses the CLI `blocks diff` instead of the MCP tool. Only `blocks_propose` and `blocks_decide` take the run's session and trust token; the two read tools need `--write` only.
- **The book's single source** — options: `book.json` plus the schemas, rendered into `guides/flow-book.md` with a drift test; a hand-written guide beside an MCP data file. Chosen: one source (brief, Unsure, kept). Why: the two cannot drift.
- **Where the rendered book sits** — options: `guides/flow-book.md`, the path the brief names, with `tests/py/test_trust_runner.py`'s shipped-guides test naming it as the one generated guide the trusted runner does not hash (its source under `feature_flow/` is hashed with the package); a `guides/book/` subfolder that test does not see. Chosen: `guides/flow-book.md`. Why: the brief names it, and `scripts/flow-trust.py` must not change.
- **The consult's question** — options: the step's `reason`; a new `question` input on `agent`. Chosen: `reason`. Why: no schema change, and every step already needs one.
- **Where views show version 2 data** — options: new keys only for version 2 evidence; always. Chosen: only for version 2. Why: version 1 output stays byte for byte as in 0.49.0.
- **Making room in the conductor** — options: new modules (`block_routes.py`, `block_facts.py`, `block_decide.py`, `block_propose.py`, `block_commit.py`, `block_repair.py`) with one-line calls from the phases; growing `block_runtime.py`. Chosen: new modules. Why: `block_runtime.py` is at 397 lines, `workspace.py` at 399, `guards.py` at 385 and `facade.py` at 299, and `tests/py/test_conductor_package.py` keeps conductor modules under 400 and the facade under 300.

## Interfaces

### The version 2 flow document

```json
{"flow": "careful", "version": 2, "adopt": "stricter", "steps": ["...the careful template's steps, unchanged...", "...appended steps..."]}
```

- `flow`: one of `fix`, `small`, `feature`, `careful`, `explore` (the template it extends; admission also requires it to match `commands.md`'s mode, as today).
- `version`: `2`. Optional `adopt`: `"stricter"`. Optional `unsafe`: a non-empty reason string.
- A step: `id`, `type` (the twelve of version 1 plus `decide`), `version` (`1` or `2`: the folder its block schema lives in), `inputs`, optional `needs`, `reason`, and, only on appended root steps, `at`: `before_build`, `after_build`, `after_review`, `on_fail` or `after_tickets`.
- Appended root steps are appended to `tickets.inputs.steps` (ticket boundaries) or `build-approved.inputs.then` (`after_tickets`) after the template's own list; steps reached only through a route are not listed there and have no `at`.
- In `then`, `otherwise` and option `then` lists, `build` and `stop` are route words, not step references; no step may have the id `stop`. One step may name the same target in several of its options. An appended `review`'s `on_fail` is a route word (`build` or `stop`). A `when`'s `decision` condition may name an `ask_human` or a `decide` step.

Block schemas in `feature_flow/plan/block_data/v2/blocks/` (version 2):

- `when`: version 1's conditions plus `{"failures": {"at_least": N}}`, `{"attempt": {"at_least": N}}`, `{"check": "<id>", "result": "passed"|"failed"}`, `{"diff_lines": {"at_least": N}}`, `{"budget_spent": {"at_least_percent": N}}`, `{"consult": "<step>", "outcome": "given"|"user"}`; `then` (1 to 128 targets), optional `otherwise`.
- `ask_human`: version 1's `question`, `options` (2 to 12, each `id`, `label` and optional `then`), `card`, plus required `default` (an option id) and optional `max` (1 to 5, default 1).
- `decide` (new): `by` (a role slug), `question`, `options` (2 to 12, each `id`, `label`, `then`: 0 to 128 targets), `default` (an option id), optional `max` (1 to 5, default 1). Result: `choice`, `by`, `reason`.
- `review`: version 1's fields plus optional `specialty` (a reviewer specialty slug).

The example used by the stories (appended to `blocks mode careful`, with `auth-touch` and `twice-failed` appended to `tickets.inputs.steps`):

```json
[
  {"id": "auth-touch", "type": "when", "version": 2, "at": "after_review",
   "inputs": {"condition": {"touches": "src/auth/"}, "then": ["security-review"]},
   "reason": "Sign-in code gets a security review even at level 2."},
  {"id": "security-review", "type": "review", "version": 2,
   "inputs": {"reviewers": 1, "rounds": 2, "on_fail": "build", "scope": "ticket", "specialty": "security"},
   "reason": "Probe the sign-in change as a hostile caller."},
  {"id": "twice-failed", "type": "when", "version": 2, "at": "on_fail",
   "inputs": {"condition": {"failures": {"at_least": 2}}, "then": ["next-move"]},
   "reason": "Two failed rounds usually mean the plan, not the code."},
  {"id": "next-move", "type": "decide", "version": 2,
   "inputs": {"by": "flow-architect", "question": "This ticket failed twice. What next?",
              "options": [{"id": "rebuild", "label": "Build again with the findings", "then": ["build"]},
                          {"id": "consult", "label": "Ask the product owner first", "then": ["ask-po", "build"]},
                          {"id": "halt", "label": "Stop for the user", "then": ["stop"]}],
              "default": "halt", "max": 1},
   "reason": "A fresh architect reads the findings and picks the cheapest way on."},
  {"id": "ask-po", "type": "agent", "version": 1, "inputs": {"role": "flow-po", "access": "read"},
   "reason": "Ask the product owner whether the ticket's behaviour is what the spec means."}
]
```

### Python

- `feature_flow.plan.block_catalog.validate_flow(flow)` → `{"valid": bool, "checks": [...], "issues": [{"path", "code", "message"}]}`; version 1 unchanged; version 2 adds `"floor"` to `checks`, and a floor issue has code `floor` and a message that starts with `floor: `. `catalog_list(version=1)` and `catalog_get(name, version=1)`: version 2 gives the version 2 set (the twelve blocks, at version 2 where a version 2 schema exists, plus `decide`); the CLI and MCP keep asking for version 1, so their output does not change.
- `feature_flow.plan.block_floor.check(flow)` (new) → a list of floor issues.
- `feature_flow.plan.block_ratchet.classify(old, new, *, checks=None, tickets=())` (new) → `{"class": "none"|"stricter"|"scope"|"looser"|"forbidden", "changes": [{"step": <id or null>, "change": "added"|"removed"|"changed"|"flow"|"ticket", "class": ..., "why": <text>}]}`. `checks` is the set of check ids registered in `commands.md` (`None` skips that test); `tickets` maps new ticket file names to their text. `READ_ONLY_ROLES` and `CONSULT_ROLES` are module constants.
- `feature_flow.plan.block_book.chapters()`, `page(page_id)`, `render_markdown()` (new).

### Conductor commands (through `scripts/flow-trust.py`, as the skill runs every conductor command; tests may use `FLOW_TRUSTED=1` with `scripts/flow.py`)

- `start` with `FLOW_AUTO=1` (or `FLOW_DRIVER=agent`) and an active version 2 flow: logs `BLOCK-AUTO` and records `auto: true`.
- `next` may print `DECIDE <role> <ticket> <step>[ <lane word>]` or `ASK-HUMAN <ticket> <step>[ <lane word>]` (exit 0); while a decision or a proposal waits, or after an invalid pick or a `stop` route, it exits 1 with a `STOP` line saying which.
- `decide <step> prompt [lane]`: prints the prompt (decide) or the question card (ask_human). `decide <step> <file> [lane]`: reads the reply's last `DECIDE: <option id> <reason>` line; prints `OK <step> <option>` (exit 0) or `STOP ...` (exit 1).
- `propose <file>`: a proposal file `{"reason": "<one line>", "flow": {<the whole new flow>}, "tickets": {"NN-slug.md": "<text>"}}` (tickets optional, at most 256 KiB). Prints the unified diff, then `CHANGE <class> <digest>`, then one of `ADOPTED <class> <digest>` (committed, exit 0), `APPROVAL <digest>` (waiting, exit 0) or `REFUSED <class> <digest>: <why>` (exit 1). `propose approval=<digest>` prints `COMMITTED Block Flow change <digest>` and commits as `plan(<feature>): adopt Block Flow change <digest12>`; `propose discard=<digest>` prints `DISCARDED Block Flow change <digest>`.

### `feature-flow blocks` CLI (JSON on stdout; exit 1 for an invalid flow, 2 with JSON on stderr for a command error)

- `blocks diff FILE|-` → `{"mode", "class", "changes"}`; a flow whose `flow` is not a mode → code `no_template`.
- `blocks pending FEATURE` → `{"decisions": [{"step", "ticket", "kind", "by", "options", "default", "asked"}], "change": null | {"digest", "class", "summary", "approve": <command>, "discard": <command>}}`.
- `blocks propose FEATURE FILE`, `--approve DIGEST`, `--discard DIGEST`: needs `FLOW_SESSION` and `FLOW_TRUST`, runs the trusted runner as `blocks add-check` does, prints its lines.
- `blocks book [ID] [--markdown]`: no ID → `{"chapters": [...]}`; a page id → the page; `--markdown` → the text of `guides/flow-book.md`. Unknown id → code `unknown_page`.
- `blocks mcp [--repo PATH] [--write]`.

### MCP tools

- Read (always): the nine of 0.49.0; `blocks_book {}` → `{"chapters": [{"id", "title", "pages": [{"id", "title"}]}]}`; `blocks_page {page}` → `{"id", "title", "chapter", "block", "version", "purpose", "parameters": [{"name", "type", "required", "description"}], "example": <flow>, "ratchet": <class>, "evidence": <text>}` (`block` and `ratchet` are null on pages that are not about one block).
- Only with `--write`: `blocks_diff {flow}` (read-only); `blocks_pending {feature}` (read-only); `blocks_save_draft {feature, flow}` → `{"saved": true, "path"}`; `blocks_propose {feature, proposal, session, trust}` → `{"class", "digest", "outcome": "adopted"|"pending"|"refused", "lines", "trust"}`; `blocks_decide {feature, step, role, pick, reason, session, trust, lane?}` → `{"step", "pick", "lines", "trust"}`. Error codes: `session_refused`, `user_decision`, `wrong_role`, `invalid_flow`, `no_draft`, `invalid_feature`.

### Evidence (`block_run`, version 2)

- `routes`: `[{"sequence", "step", "boundary", "ticket", "kind": "when"|"decide"|"ask_human", "selected": "then"|"otherwise"|"none"|<option id>, "by": "script"|<role>|"user"|"default"|"limit", "reason", "plan_revision"}]`.
- `changes`: `[{"sequence", "digest", "class", "outcome": "adopted"|"approved"|"pending"|"refused"|"discarded", "by": "script"|"user"|"auto", "summary", "old_revision", "new_revision"}]`.
- `pending`: the decisions and the change waiting, as `blocks pending` prints them. `auto`: a boolean.
- Replay (`blocks replay`): events sorted by `sequence`; a route is `{"kind": "route", "sequence", "step", "boundary", "ticket", "route_kind", "selected", "by", "reason"}` and a change is `{"kind": "change", "sequence", "digest", "class", "outcome", "by", "summary"}`.
- `blocks progress`: the 0.49.0 object plus `routes`, `changes`, `pending` (as above) and `current_step` (a step id or null), only for version 2 evidence.
- Report (`feature-flow report`): a `Block Flow` part after the existing ones, only for version 2 evidence, with a line `route <step> -> <selected> by <by> (ticket <NN>)` per route and `change <class> <digest12> <outcome>` per change.
- `eval.json`: a `block_flow` object only for version 2 evidence: `{"routes": {"total", "by": {<by>: n}}, "changes": {"total", "by_outcome": {<outcome>: n}, "by_class": {<class>: n}}}`.

## Acceptance tests

The tester writes these under `plans/dynamic-flow/acceptance/` (run by the `Acceptance:` command in `commands.md`), one file per story, named after its heading (`test_story_1_a_plan_without_a_flow_runs_as_before.py` and so on), from this spec alone, before the first ticket. They drive the CLI in throwaway git repos: `tests/py/helpers.py`'s `Repo` copies the current `feature_flow/` and `scripts/flow.py` into one, and `Repo.flow` runs a conductor command with `FLOW_TRUSTED=1`. The `blocks propose` CLI needs `scripts/flow-trust.py` copied into the repo and `FLOW_SESSION`/`FLOW_TRUST` from the latest `TRUST` line, as `tests/py/test_block_execution.py` does for `blocks add-check`. Copy `agents/` and `guides/` into each repo where a prompt is read. Builds and reviews are scripted: the driver commits a ticket's files and writes reviewer replies (`VERDICT: PASS` or `VERDICT: FAIL` with a finding) and role replies (`DECIDE: <option> <reason>`, `ANSWER: GIVEN`). Story 7 and story 8 use an MCP stdio client as `tests/py/test_blocks_mcp.py` does, and need the `mcp` and `blocks` extras (skip with a reason when they are missing). Until the feature is built they fail, by design.

## Migration and compatibility

No data migration. Version 1 flows, version 1 evidence and plans without `flow.json` behave as in 0.49.0; a run paused on 0.49.0 resumes with its version 1 evidence. A version 2 flow needs 0.50.0; 0.49.0 refuses it at `start` (its schema says `version` is 1). The trust digest of a run changes once, when the package files change, as for any upgrade. The MCP's read tools keep their names and shapes; new tools are added.

## Risks

- A route or an adopted change skips the floor — the floor layer runs on every version 2 flow, every proposal is validated before the classifier sees it, admission still requires the template intact, and every ticket touching the conductor, the classifier, approval digests, the MCP write tools or the floor validator is level 3.
- A run loops for ever — every cycle needs a bound (`max`, review `rounds`, the level's rework rounds); the default of a decision may not route back to build.
- The golden runs change — every new state key, log event and line appears only with a version 2 flow; the golden test runs after every ticket, and no ticket touches `tests/py/golden/`.
- The session relays a role's pick and the user's yes — the same trust limit as today's verdicts (`docs/limits.md`): tripwires, not a security boundary; every pick and change is in the evidence and the report, and the MCP never approves.
- The run that builds this feature uses the conductor it changes — the run is driven by the home install, which the edits do not touch; never run `install.py .` into this repo during the build.
- Conductor modules outgrow their limits — new code goes into new modules (§ Decisions, Making room in the conductor).
