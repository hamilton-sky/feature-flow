# Brainstorm: dynamic-flow

Picked by: person
Style: blueprint
Mode: careful
Type: standard
Helpers: none

## Idea

The user asked whether a Block Flow step can route the run, or change the next steps, from what the user answers or from what an agent thinks is best. Today it cannot: the block language describes routes (`when`, `ask_human`, `review.on_fail`) and the `explore` template routes Go/No-go, but the conductor runs only the built-in mode template plus appended `run_check` steps, and the MCP tools only read. The full sketch is `docs/research/dynamic-block-flows.md` (commit caec831), which the user read before picking.

The user's answers: build the boundary hooks first ("hooks first"), and a ticket added mid-run goes "through the new blocks propose".

## What exists

Checked in the code at 814d790 (0.49.0):

- `feature_flow/plan/block_data/v1/`: 12 block schemas and `flow.schema.json`. `when` conditions: mode, level, touches, ticket_field/equals, decision/choice, review/verdict, all, any, not. `ask_human`: question, 2 to 12 options, card; no default.
- `feature_flow/plan/block_catalog.py`: schema validation, references, decision references, cycles. No floor layer.
- `feature_flow/plan/block_modes.py`: the five modes as v1 flows.
- `feature_flow/conductor/block_admission.py`: `_base_steps` requires the mode template unchanged; `_extra` admits only a `run_check` with a reason, scope `feature` (needs `tickets`) or `ticket` (needs `build`). Anything else: `Stop("unsupported Block Flow step ...")`.
- `feature_flow/conductor/block_runtime.py`: runs admitted checks at the ticket and feature boundaries, records evidence, handles repair of `flow.json`.
- `feature_flow/conductor/block_add_check.py`: the mid-run change today: preview diff, approval digest, commit, discard, recovery.
- `feature_flow/commands/block_mcp.py`, `block_api.py`, `blocks.py`: nine read-only MCP tools and the `blocks` CLI.
- Golden runs: `tests/py/test_golden.py`, used by `tests/py/test_block_modes.py`.

## Options

### A. Hooks at the conductor's boundaries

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

- Pros: grows the `run_check` admission that already works; the conductor keeps its phases and the golden runs stay green; ships in small tickets.
- Cons: routes can only go to a fixed set of targets; some flows the full runner could express will not fit.
- Size: about 13 tickets.
- Risky areas: the conductor's own code (admission, runtime, facade), the ratchet classifier, approval digests, MCP write tools and the session token.

### B. The conductor runs the whole flow graph

```mermaid
flowchart LR
  F[(flow.json)] --> I[Graph interpreter]
  I --> H[Block handlers: the phases, rewritten]
  I --> S[for_each_ticket strategies: the schedulers, rewritten]
  classDef blue fill:#e0eafb,stroke:#2f6fdb
  classDef green fill:#e1f1e3,stroke:#2f8a3e
  class I,H,S blue
  class F green
```

- Pros: any route a flow can describe runs; one model for everything.
- Cons: rewrites the conductor's core in one go; every mode's behaviour must be re-proven at once.
- Size: L, 20 tickets or more.
- Risky areas: everything the conductor does.

## Chosen

A. The user: "hooks first". The full graph runner stays for later, only if hooks prove too narrow.

## Rejected

- B: rewrites the conductor's core in one go; kept for later only if hooks prove too narrow.

## Consulted

none

## Risks for the planner

The conductor's code (`feature_flow/conductor/`), the ratchet classifier, approval digests, the MCP write tools and the session token check, and the floor validator are level 3. A route or an adopted change must never make a path to done that skips the floor guard, the footprint check, test-first, a review of every ticket, the gate at least at the end, or the acceptance run.

## Open

- Does a fresh read-only role, not the session, answer `decide`? (Assumed yes.)
- Is `adopt: stricter` allowed in any mode when the approved flow says so? (Assumed yes.)
