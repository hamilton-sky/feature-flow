# Research: dynamic block flows

[← README](../../README.md) · [Docs index](../README.md) · [The first proposal](block-flows.md)

Written 2026-12-09 against feature-flow 0.49.0 (814d790). This is a sketch for a feature that is not built yet. The brief at the end is ready for `/feature-flow dynamic-flow careful`.

The question: can a run change its own flow while it runs? Can a step route the work, or change the next steps, because of what the user answers or what an agent thinks is best?

## Where Block Flow stands today

The [first proposal](block-flows.md) had five phases. Phase 1 (describe) shipped in 0.47. Phase 2 (run) and most of phase 3 (the agent builds the flow) did not.

| Piece | Today | Where |
|---|---|---|
| Block types | 12 schemas: `agent`, `command`, `run_check`, `gate`, `for_each_ticket`, `parallel`, `review`, `ask_human`, `when`, `use_flow`, `page`, `tool` | `feature_flow/plan/block_data/v1/blocks/` |
| Routing words | `when` picks a branch from evidence: mode, level, `touches`, a ticket field, a decision's choice, a review verdict, with `all`, `any`, `not`. `ask_human` asks the user to pick one of 2 to 12 options. `review.on_fail` names where a FAIL goes. | `when.schema.json`, `ask_human.schema.json`, `review.schema.json` |
| The five modes as flows | Yes. `explore` already routes: `ask_human` Go/No-go, then `when` picks feature or careful planning. | `feature_flow/plan/block_modes.py` |
| Validator | The schema, step references, decision references and cycles | `feature_flow/plan/block_catalog.py` |
| What actually runs | Only the built-in mode template, unchanged, plus appended `run_check` steps after a ticket's build or after all tickets. Any other step stops with `unsupported Block Flow step`. The conductor runs its own phases, not the flow graph. | `feature_flow/conductor/block_admission.py` (`_extra`), `block_runtime.py` |
| Change mid-run | `blocks add-check`, for a check command already approved in `commands.md`, with an approval digest. Plan repair, for a ticket-level check. | `feature_flow/conductor/block_add_check.py` |
| API and MCP | Nine tools, all read only: `profiles`, `list`, `get`, `mode`, `validate`, `explain`, `progress`, `replay`, `consultations`. No `save_flow` and no `diff_flow` (both were proposed). | `feature_flow/commands/block_mcp.py` |
| An agent picks a route | No such block. `when` reads evidence and `ask_human` asks the user; nothing lets a role choose. | |
| The book | Not written. No guide teaches how to compose blocks. | |

So an agent can already **describe** a routed flow through the API and validate it, but the conductor does not **follow** the routes, and no step can change the next steps while the run goes.

## What "dynamic" means here

Three kinds of change, from safest to riskiest. Each one builds on the one before.

1. **A branch picked by facts.** The approved flow holds both branches. The script picks one from evidence it measured itself, such as "this ticket's diff touches `src/auth/`" or "this ticket failed review twice". No agent decides anything.
2. **A branch picked by someone.** The approved flow holds the options. At run time the user (`ask_human`) or a named role (the new `decide` block) picks one and says why. The script checks that the pick is one of the options and records it.
3. **A change to the flow itself.** An agent proposes a patch to the running flow: add a step, add a check, add a review, add a ticket, change what comes next. The script sorts the patch with the ratchet below, and adopts it, asks the user, or refuses it.

Kinds 1 and 2 are a fixed menu, approved with the plan. Kind 3 is the truly dynamic part, so it is the one the ratchet guards.

## The rule: a ratchet

A run may get stricter by itself. It gets looser only with your yes. Some things no run may change.

| A change that... | Class | Who can adopt it mid-run |
|---|---|---|
| adds a check, a review, a consult or a lens; raises a level; runs the gate earlier (`end` to `batch` to `each`); uses fewer lanes | **stricter** | the script adopts it when the approved flow says `adopt: stricter`; otherwise your yes |
| picks one of a `decide` or `ask_human` step's own options | **in plan** | the named role or you; recorded |
| adds a ticket, a prerequisite or a new path to `Touches:` (more work, more scope) | **scope** | your yes |
| skips or removes a review or a check, lowers a level, runs the gate later, uses more lanes, drops a ticket | **looser** | your yes only; refused with `auto` and `agent` |
| touches the floor guard, the footprint check, read-only roles, test-first, the final acceptance run, a command not approved in `commands.md`, a resolved ticket, or turns the gate off | **forbidden** | nobody; only a new plan |

The classifier is one pure function over two flow documents (old, new), driven by a table, so it is easy to test and hard to argue with.

## Who may route

- **The script** evaluates `when`. Facts only.
- **A named role** answers a `decide` step: a fresh, read-only agent such as `flow-architect`, `flow-po` or `ticket-reviewer`, given the question, the options and the evidence. It ends `DECIDE: <option> <reason>`.
- **You** answer `ask_human`, in the chat or on the page.
- **Never the builder about its own ticket.** A builder that thinks the plan is wrong asks (`## Ask: <role>`) or stops for a repair, as today. The one who did the work does not choose how it is judged. That is the same idea as the fresh reviewer.
- **The session** may propose kind 3 changes and may answer a `decide` only for a stricter option.

With nobody to ask (`auto`, `agent`), an `ask_human` step takes its `default`, and every `decide` must have one. A looser change is refused and logged, and the run goes on with the flow it had.

## New and changed blocks

Each change is a new block or a new optional field, never code inside a string. Version 1 flows keep working.

| Block | Change |
|---|---|
| `decide` (new) | `by` (a role), `question`, `options` (each with `id`, `label` and `then`, the steps it leads to), `default`, `max` (how many times it may run) |
| `ask_human` | adds `default` (for unattended runs) and `then` per option, like `decide` |
| `when` | more facts: `failures` (review or check failures on this ticket), `attempt`, `check` with `result`, `diff_lines`, `budget_spent`, `consult` with `outcome` |
| `review` | adds `specialty` (uses the 0.47 profiles) |
| boundary steps | steps may hang at more points: `before build`, `after build` (today), `after review`, `on fail`, `after tickets` (today) |

An example: sign-in code gets a security review even at level 2, and a ticket that fails twice has an architect choose what happens next.

```json
{
  "flow": "feature-auth",
  "version": 2,
  "steps": [
    {
      "id": "auth-touch",
      "type": "when",
      "version": 2,
      "inputs": {"condition": {"touches": "src/auth/"}, "then": ["security-review"]},
      "needs": ["build"],
      "reason": "Sign-in code gets a security review even at level 2."
    },
    {
      "id": "security-review",
      "type": "review",
      "version": 2,
      "inputs": {"reviewers": 1, "rounds": 2, "on_fail": "build", "scope": "ticket", "specialty": "security"},
      "reason": "Probe the sign-in change as a hostile caller."
    },
    {
      "id": "twice-failed",
      "type": "when",
      "version": 2,
      "inputs": {"condition": {"failures": {"at_least": 2}}, "then": ["next-move"]},
      "needs": ["review"],
      "reason": "Two failed rounds usually mean the plan, not the code."
    },
    {
      "id": "next-move",
      "type": "decide",
      "version": 1,
      "inputs": {
        "by": "flow-architect",
        "question": "This ticket failed review twice. What next?",
        "options": [
          {"id": "rebuild", "label": "Build again with the findings", "then": ["build"]},
          {"id": "consult", "label": "Ask the product owner first", "then": ["ask-po", "build"]},
          {"id": "repair", "label": "The plan has a gap: repair it", "then": ["repair"]},
          {"id": "user", "label": "Ask the user", "then": ["ask-user"]}
        ],
        "default": "user",
        "max": 1
      },
      "reason": "A fresh architect reads the findings and picks the cheapest way on."
    }
  ]
}
```

## How a run uses it

```mermaid
flowchart TD
    b["A boundary is reached<br/>after build, after review, on fail, after tickets"] --> w{"when: facts the script measured"}
    w -->|no match| next["The mode's next step"]
    w -->|match| route["The branch's steps"]
    route --> d{"decide or ask_human?"}
    d -->|decide| role["A fresh read-only role picks an option"]
    d -->|ask_human| user["You pick an option"]
    d -->|neither| run["Run the steps"]
    role --> check{"Is the pick one of the options?"}
    user --> check
    check -->|yes| run
    check -->|no| stop["Stop: an invalid route"]
    run --> next
    agent["An agent proposes a change<br/>blocks propose / MCP"] --> ratchet{"Ratchet"}
    ratchet -->|stricter, adopt allowed| adopt["Adopt, commit flow.json, record"]
    ratchet -->|stricter, scope or looser| yes{"Your yes"}
    ratchet -->|forbidden| refuse["Refuse and record"]
    yes -->|yes| adopt
    yes -->|no, auto or agent| refuse
    adopt --> next
```

Every route and every change goes into the evidence: `ROUTE <step> <option> by <who>: <reason>` and `CHANGE <class> <digest> by <who>`. `blocks progress`, `blocks replay`, `feature-flow eval` and the Build tab show them.

## The safety floor, checked before a flow runs

The validator gets one more layer. It reads the flow as a graph and fails it when:

- a path to `done` misses the floor: the floor guard and the footprint check after every build, a review of every ticket (by itself or in a feature review), the full gate at least once at the end, and the acceptance run when the plan has one;
- a cycle has no bound (`max` on `decide`, `rounds` on `review`, the level's rework rounds on `on_fail`);
- a `decide` or `ask_human` has no `default`;
- a `decide` names a role that may write (`by` must be a read-only role);
- a step is looser than the mode's template without an `unsafe` mark (shown in red on the page and named on the first line of the report, as `Gate: off unsafe` is today).

A proposed change is validated the same way before the ratchet sees it. So no route, and no adopted change, can make a path to `done` that skips the floor.

## The API and MCP

The read tools stay as they are. Write tools come behind a flag (`feature-flow blocks mcp --write`) and need the run's `FLOW_SESSION` token, like every conductor command today.

| Tool | New? | What it does |
|---|---|---|
| `blocks_diff` | new | what a flow changes from its mode's template, each change with its ratchet class |
| `blocks_save_draft` | new, write | writes `flow.json` into the draft plan (`.feature-flow/state/draft/<feature>/`), only when it validates; never into `plans/` |
| `blocks_propose` | new, write | a mid-run change: the diff, its class and an approval digest (the same machinery as `blocks add-check`, made general) |
| `blocks_decide` | new, write | records a role's answer to a pending `decide`, only from the role it names |
| `blocks_pending` | new | the decisions and proposals waiting, and who may answer each |

Your yes never comes through MCP. A looser or scope change is approved in the chat, on the page or in the terminal, by its digest, as `add-check` works today.

## Build it in two steps, not one

The first proposal's phase 2 makes the conductor read the whole flow graph: phases become block handlers, schedulers become `for_each_ticket` strategies. That is the right end state, but it rewrites the core in one go.

The recommendation is to grow what `run_check` already proves first: **hooks at the conductor's boundaries**. The conductor keeps its phases. At each boundary it asks the flow what extra steps hang there, runs them, and follows their routes back into a fixed set of targets (`build` again, consult a role, an extra review, a check, ask the user, repair, re-plan, stop). This is a much smaller change, the golden runs stay green, and it covers the example above. The full graph runner stays for later, only if hooks turn out too narrow. Ticket 01 settles this choice with you.

## A draft ticket graph

The planner will write the real tickets. This draft shows the size and the order. Everything that touches the conductor is level 3, as the flow's own code always is.

| # | Ticket | Level | After |
|---|---|---|---|
| 01 | Settle: hooks at boundaries or the full graph runner; the route targets; the ratchet table | settle | |
| 02 | Block schemas v2: `decide`, `ask_human.default`, the new `when` facts, `review.specialty`, the new boundaries. Describe only; the five modes unchanged | 2 | 01 |
| 03 | Floor validator: paths to `done`, bounded cycles, defaults, read-only deciders, `unsafe` marks | 3 | 02 |
| 04 | Admission v2: accept appended `when`, `decide`, `ask_human`, `review` and read-only `agent` steps at the named boundaries (grows `block_admission._extra`) | 3 | 03 |
| 05 | Fact routes: the script evaluates `when` at each boundary and records `ROUTE` | 3 | 04 |
| 06 | Decisions: the conductor prints `DECIDE` and `ASK`, takes `flow.py decide <step> <option> <reason file>`, checks the option, applies defaults with `auto` and `agent` | 3 | 05 |
| 07 | The ratchet classifier, a pure function with a table of cases | 3 | 02 |
| 08 | `blocks propose`: generalise `add-check` to any change, with the classifier, the digest and `adopt: stricter` | 3 | 06, 07 |
| 09 | MCP write tools behind `--write` and the session token: `diff`, `save_draft`, `propose`, `decide`, `pending` | 3 | 08 |
| 10 | The book (`guides/flow-book.md`), and the planner proposing a tailored `flow.json` that the plan reviewer checks | 2 | 03 |
| 11 | The Flow tab: the current step, pending decisions, proposed changes coloured by class | 2 | 08 |
| 12 | Evidence: routes and changes in `progress`, `replay`, `report` and `eval` | 2 | 06, 08 |
| 13 | Docs and the release | 1 | 09, 10, 11, 12 |
| 14 | Acceptance | 1 | all |

The acceptance ticket proves, with a scripted driver and no model:

- a plan with no `flow.json` runs exactly as 0.49.0 (the golden runs);
- a ticket touching `src/auth/` gets the security review, and one that does not, does not;
- a twice-failed ticket reaches `decide`, the architect's pick is followed, and a pick outside the options stops the run;
- under `auto`, `ask_human` takes its default;
- a stricter proposal is adopted with `adopt: stricter`, a looser one is refused under `auto`, and a forbidden one is always refused;
- a flow whose path to `done` skips the floor fails validation.

## Risks

| Risk | What keeps it in check |
|---|---|
| A fourth way to configure, beside modes, settings and `commands.md` lines | Routes live only in `flow.json`; a plan without it runs as today. The mode stays the default flow. |
| An agent routes around the checks | The floor validator runs on every flow and every change; the ratchet refuses looser changes without you. |
| A run loops for ever | Every cycle needs a bound; `max` on `decide` and the review rounds already cap it. |
| The same trust limit as today | The session relays your yes and the role's pick, as it relays a review verdict now. These are tripwires, not a security boundary ([limits](../limits.md)); every looser change and every pick is in the evidence and the report. |
| Size | Hooks first. The full graph runner only if hooks prove too narrow. |

## Open questions

1. Hooks first, or the full graph runner? (Ticket 01.)
2. May `adopt: stricter` adopt a stricter change by itself in `feature` mode, or only in `careful`?
3. Should the session's own pick count as a `decide` role, or only fresh roles?
4. Does a scope change (a new ticket) mid-run go through plan repair, as today, or through `blocks propose`?

## The brief

```
Feature: dynamic-flow
What: Let an approved Block Flow route the run at the conductor's boundaries: by facts the script measures (when), by a read-only role's pick (decide) or the user's (ask_human), and let an agent propose a change to the running flow that the script adopts, asks the user about, or refuses under a stricter/looser/forbidden ratchet.
Why: Each repo and each ticket needs its own path. Today the flow is a fixed mode template plus extra checks; a run cannot change its next steps from what it learns, and an agent can describe routes through the API but the conductor ignores them.
In scope: decide block, ask_human defaults, more when facts, more boundaries; the floor validator; admission v2; fact routes; DECIDE/ASK handling; the ratchet classifier; blocks propose; MCP write tools behind a flag and the session token; the book and planner-proposed flows; the Flow tab; evidence in progress, replay, report and eval.
Out: the full graph runner (unless ticket 01 picks it); a drag-and-drop editor; GitHub Actions; MCP approval of looser changes; changing the floor guard, footprint, read-only roles or test-first.
The bar: `python3 -m unittest discover -s plans/dynamic-flow/acceptance` passes the six cases in docs/research/dynamic-block-flows.md, and `python3 -m unittest discover -s tests/py && bash tests/run.sh` stays green with the golden runs unchanged.
Mode: careful
Unsure: hooks at boundaries are enough (ticket 01 settles it); a fresh read-only role, not the session, answers decide; adopt: stricter is allowed only when the approved flow says so.
```
