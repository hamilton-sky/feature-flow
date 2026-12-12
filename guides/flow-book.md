# The book of blocks

<!-- Generated from feature_flow/plan/block_data/v2/book.json and v3/book.json by `feature-flow blocks book --markdown`. Do not edit. -->

How to compose a Block Flow, chapter by chapter. Each page gives a block's parameters,
a whole example flow that passes `feature-flow blocks validate`, the ratchet class of adding it
and the evidence it leaves. The same pages are served by `feature-flow blocks book [PAGE]`
and over the MCP as `blocks_book` and `blocks_page`.

## Reading a flow

What a flow document is, how steps order themselves with `needs`, and where `at` hangs a step on the conductor's five boundaries.

### The flow document

Page id: `flow-document`

A version 2 flow names the built-in mode it extends in `flow`, sets `version` to 2 and lists the mode's own steps unchanged, then any appended steps. Start from `feature-flow blocks mode <mode>`, change `version` to 2 and append. Optional marks are `adopt` and `unsafe`.

Evidence: The approved `flow.json` is kept with the run; `blocks progress` shows its mode and revision.

Example:

```json
{
  "flow": "careful",
  "version": 2,
  "steps": [
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings."
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-review"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "tickets"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "test-first"
      ]
    }
  ]
}
```

### needs: order between steps

Page id: `needs`

`needs` lists the step ids that must finish first. It keeps one meaning, order. A step reached only through a route has no `at` and runs when a route names it; `needs` orders the steps inside it.

Evidence: `blocks explain` previews each step's dependencies; `blocks progress` shows the order the conductor ran.

Example:

```json
{
  "flow": "careful",
  "version": 2,
  "steps": [
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings."
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-review",
          "auth-touch"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "tickets"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "auth-touch",
      "type": "when",
      "version": 2,
      "inputs": {
        "condition": {
          "touches": "src/auth/"
        },
        "then": [
          "architect-look",
          "security-review"
        ]
      },
      "reason": "Sign-in code gets a security review even at level 2.",
      "at": "after_review"
    },
    {
      "id": "architect-look",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "flow-architect",
        "access": "read"
      },
      "reason": "Ask the architect first."
    },
    {
      "id": "security-review",
      "type": "review",
      "version": 2,
      "inputs": {
        "reviewers": 1,
        "rounds": 2,
        "on_fail": "build",
        "scope": "ticket",
        "specialty": "security"
      },
      "reason": "Probe the sign-in change as a hostile caller.",
      "needs": [
        "architect-look"
      ]
    }
  ]
}
```

### at: the boundary a step hangs on

Page id: `at`

`at` names the boundary where an appended root step runs: `before_build`, `after_build`, `after_review`, `on_fail` or `after_tickets`. Only appended root steps take it. Steps reached through a route have none.

Evidence: Each route taken at a boundary is recorded as a `BLOCK-ROUTE` event and shows in `blocks progress`.

Example:

```json
{
  "flow": "careful",
  "version": 2,
  "steps": [
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings."
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-review",
          "big-change"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "tickets"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "big-change",
      "type": "when",
      "version": 2,
      "inputs": {
        "condition": {
          "diff_lines": {
            "at_least": 300
          }
        },
        "then": [
          "ask-architect"
        ]
      },
      "reason": "A large diff gets an architect's read before the next step.",
      "at": "after_build"
    },
    {
      "id": "ask-architect",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "flow-architect",
        "access": "read"
      },
      "reason": "Ask the architect whether the change fits the design before building."
    }
  ]
}
```

### The five boundaries

Page id: `boundaries`

The conductor stops at five places to look at the appended flow: before the build of a ticket, after the build, after the review, when a ticket fails, and after all tickets. Steps for the first four are listed in `tickets.inputs.steps`; steps for `after_tickets` are listed in `build-approved.inputs.then`. Only `when` and `run_check` hang after tickets.

Evidence: `blocks replay` lists the routes taken at each boundary.

Example:

```json
{
  "flow": "careful",
  "version": 2,
  "steps": [
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings."
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-review",
          "risky-ticket"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "tickets"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "risky-ticket",
      "type": "when",
      "version": 2,
      "inputs": {
        "condition": {
          "touches": "migrations/"
        },
        "then": [
          "ask-before-risky"
        ]
      },
      "reason": "A ticket that touches migrations asks the user first.",
      "at": "before_build"
    },
    {
      "id": "ask-before-risky",
      "type": "ask_human",
      "version": 2,
      "inputs": {
        "question": "This ticket changes migrations. Build it now?",
        "options": [
          {
            "id": "go",
            "label": "Build it"
          },
          {
            "id": "hold",
            "label": "Stop and wait",
            "then": [
              "stop"
            ]
          }
        ],
        "default": "go",
        "max": 1
      },
      "reason": "The user decides before a risky ticket is built."
    }
  ]
}
```

## Doing work

Blocks that run a role, a project command, an MCP tool or the live page.

### agent: a role does work

Page id: `agent`

Run a role as a fresh session. A consult is a read-only agent of `flow-architect`, `flow-designer` or `flow-po`; an agent with `access: workspace` may write and cannot be appended. A version 3 agent step may also carry a `context` note of at most 2000 characters, added to its prompt after the guide.

Block: `agent` (version 3). Ratchet class of adding it: `looser`.

Parameters:

- `role` (string, required)
- `model` (string, optional)
- `guide` (string, optional)
- `access` (one of read, workspace, required)
- `tools` (array of string, optional)
- `context` (string, optional): A plain text note from the flow author to the agent of this step, at most 2000 characters. The conductor adds it to the prompt after the guide; the guide's rules win.

Evidence: The role's hand-off and outcome appear in `blocks progress` and `blocks consultations`.

Example:

```json
{
  "flow": "careful",
  "version": 3,
  "steps": [
    {
      "id": "brainstorm",
      "type": "brainstorm",
      "version": 3,
      "inputs": {
        "type": "by-user",
        "offer": false
      },
      "reason": "Ask the brainstorm questions before the plan is written. Required in careful mode."
    },
    {
      "id": "plan-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "plan",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Cheap read-only helpers look at the code before the plan is written when the mode enables scouts.",
      "needs": [
        "brainstorm"
      ]
    },
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings.",
      "needs": [
        "plan-scouts"
      ]
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review",
          "tester",
          "acceptance-run",
          "acceptance-fixes",
          "feature-review-fixes",
          "plan-repair",
          "handoff"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tester",
      "type": "tester",
      "version": 3,
      "inputs": {},
      "reason": "Have the tester write the acceptance tests from the spec before the first ticket.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build-scouts",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-ask",
          "review-scouts",
          "ticket-review"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate",
        "tester"
      ]
    },
    {
      "id": "acceptance-run",
      "type": "acceptance_run",
      "version": 3,
      "inputs": {
        "on_fail": "acceptance-fixes"
      },
      "reason": "Run the approved acceptance command once every ticket is resolved.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "acceptance-fixes",
      "type": "fix_tickets",
      "version": 3,
      "inputs": {
        "source": "acceptance",
        "max_rounds": 2
      },
      "reason": "A failed acceptance run opens bounded fix tickets and builds them.",
      "needs": [
        "acceptance-run"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "build"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets",
        "acceptance-fixes"
      ]
    },
    {
      "id": "feature-review-fixes",
      "type": "fix_tickets",
      "version": 3,
      "inputs": {
        "source": "feature-review",
        "max_rounds": 2
      },
      "reason": "A failed feature review opens bounded fix tickets and builds them.",
      "needs": [
        "feature-review"
      ]
    },
    {
      "id": "plan-repair",
      "type": "plan_repair",
      "version": 3,
      "inputs": {
        "on": "stuck"
      },
      "reason": "A stuck ticket repairs the plan once, then is built again from the repaired plan."
    },
    {
      "id": "handoff",
      "type": "handoff",
      "version": 3,
      "inputs": {
        "after_tickets": "by-mode"
      },
      "reason": "Hand off after the mode's default number of tickets so a fresh session continues.",
      "needs": [
        "feature-review-fixes"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "build",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Code and web scouts help the first attempt of a ticket when the mode enables them. The mode's settings decide.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace",
        "context": "This repo targets Python 3.9: keep new code free of newer syntax."
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke",
        "build-scouts"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-ask",
      "type": "consult",
      "version": 3,
      "inputs": {
        "role": "architect",
        "from": "agent",
        "question": "Does the change hold a design choice the ticket does not settle?"
      },
      "reason": "When the builder raised a question, ask one read-only role and hand the answer to the review.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "review-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "review",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Cheap helpers read the change before the reviewer when the mode enables scouts.",
      "needs": [
        "ticket-ask"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "review-scouts"
      ]
    }
  ]
}
```

### command: run a named project command

Page id: `command`

Run one of the commands the plan's `commands.md` names (`Build`, `Test`, `Lint`, `Smoke`, `Quick`, `Acceptance`). The template already runs them; appending one is not allowed.

Block: `command` (version 1). Ratchet class of adding it: `forbidden`.

Parameters:

- `name` (one of Build, Test, Lint, Smoke, Quick, Acceptance, optional)
- `shell` (string, optional)
- `timeout_seconds` (integer, required)
- `network` (boolean, optional)

Evidence: The exit status and output are kept as the step's result.

Example:

```json
{
  "flow": "careful",
  "version": 2,
  "steps": [
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings."
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-review",
          "lint-again"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "tickets"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "lint-again",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Lint",
        "timeout_seconds": 600
      },
      "reason": "Run the lint command once more.",
      "at": "after_review"
    }
  ]
}
```

### tool: call an MCP tool

Page id: `tool`

Call one tool of a configured MCP server with fixed arguments. Appending one is not allowed.

Block: `tool` (version 1). Ratchet class of adding it: `forbidden`.

Parameters:

- `server` (string, required)
- `tool` (string, required)
- `arguments` (object, required)
- `timeout_seconds` (integer, required)

Evidence: The tool's reply is kept as the step's result.

Example:

```json
{
  "flow": "careful",
  "version": 2,
  "steps": [
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings."
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-review",
          "code-overview"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "tickets"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "code-overview",
      "type": "tool",
      "version": 1,
      "inputs": {
        "server": "codeintel",
        "tool": "code_query",
        "arguments": {
          "op": "overview"
        },
        "timeout_seconds": 30
      },
      "reason": "Read the code map before the build.",
      "at": "before_build"
    }
  ]
}
```

### page: show the live page

Page id: `page`

Open a tab of the live page for the person watching the run. Appending one is not allowed.

Block: `page` (version 1). Ratchet class of adding it: `forbidden`.

Parameters:

- `tab` (one of setup, options, plan, flow, progress, review, required)
- `provider` (one of local, claude, required)

Evidence: The page shows the tab; nothing else is recorded.

Example:

```json
{
  "flow": "careful",
  "version": 2,
  "steps": [
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings."
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review",
          "show-progress"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-review"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "tickets"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "show-progress",
      "type": "page",
      "version": 1,
      "inputs": {
        "tab": "progress",
        "provider": "local"
      },
      "reason": "Show the run's progress to the person watching.",
      "at": "after_tickets"
    }
  ]
}
```

## Proving the work

Blocks that measure instead of trust: registered checks, the plan's gates and independent reviews.

### run_check: run a registered check

Page id: `run_check`

Run a check registered in `commands.md` and read its exit status. Appended at a ticket boundary with only `check_id`, it runs for each ticket. A check that is not registered is forbidden.

Block: `run_check` (version 1). Ratchet class of adding it: `stricter`.

Parameters:

- `check_id` (string, required)
- `ticket` (string, optional)

Evidence: Each attempt is kept with its exit code, output digest and checkout; `blocks progress` lists them.

Example:

```json
{
  "flow": "careful",
  "version": 2,
  "steps": [
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings."
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-review",
          "compat-check"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "tickets"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "compat-check",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "compat"
      },
      "reason": "Run the project's compatibility check on every ticket.",
      "at": "after_review"
    }
  ]
}
```

### gate: run the plan's commands

Page id: `gate`

Run the plan's commands and checks at a cadence: `each`, `batch` or `end`. The template has the gates; appending one is not allowed.

Block: `gate` (version 1). Ratchet class of adding it: `forbidden`.

Parameters:

- `commands` (array of one of Build, Test, Lint, Smoke, Quick, Acceptance, optional)
- `checks` (array of string, optional)
- `cadence` (one of each, batch, end, required)
- `batch_size` (integer, optional)

Evidence: The gate's result and failing output are kept; a failure is sent back with the real output.

Example:

```json
{
  "flow": "careful",
  "version": 2,
  "steps": [
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings."
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review",
          "end-gate"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-review"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "tickets"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "end-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Test"
        ],
        "cadence": "end"
      },
      "reason": "Run the tests once more when all tickets are done.",
      "at": "after_tickets"
    }
  ]
}
```

### review: an independent read

Page id: `review`

Send a fresh reviewer, optionally a specialist (`specialty`), over a ticket or the feature. A ticket-scope review appended through a `when` makes the flow stricter. A version 3 review step may also carry a `context` note of at most 2000 characters, added to the reviewer's prompt after the guide.

Block: `review` (version 3). Ratchet class of adding it: `looser`.

Parameters:

- `reviewers` (integer, required)
- `rounds` (the value "by-level" or integer, required)
- `on_fail` (string, required)
- `scope` (one of ticket, feature, required)
- `specialty` (string, optional)
- `context` (string, optional): A plain text note from the flow author to the agent of this step, at most 2000 characters. The conductor adds it to the prompt after the guide; the guide's rules win.

Evidence: The verdict lands in `REVIEW.md` and the findings in the ticket; `blocks progress` shows the round.

Example:

```json
{
  "flow": "careful",
  "version": 3,
  "steps": [
    {
      "id": "brainstorm",
      "type": "brainstorm",
      "version": 3,
      "inputs": {
        "type": "by-user",
        "offer": false
      },
      "reason": "Ask the brainstorm questions before the plan is written. Required in careful mode."
    },
    {
      "id": "plan-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "plan",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Cheap read-only helpers look at the code before the plan is written when the mode enables scouts.",
      "needs": [
        "brainstorm"
      ]
    },
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings.",
      "needs": [
        "plan-scouts"
      ]
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review",
          "tester",
          "acceptance-run",
          "acceptance-fixes",
          "feature-review-fixes",
          "plan-repair",
          "handoff"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tester",
      "type": "tester",
      "version": 3,
      "inputs": {},
      "reason": "Have the tester write the acceptance tests from the spec before the first ticket.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build-scouts",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-ask",
          "review-scouts",
          "ticket-review"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate",
        "tester"
      ]
    },
    {
      "id": "acceptance-run",
      "type": "acceptance_run",
      "version": 3,
      "inputs": {
        "on_fail": "acceptance-fixes"
      },
      "reason": "Run the approved acceptance command once every ticket is resolved.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "acceptance-fixes",
      "type": "fix_tickets",
      "version": 3,
      "inputs": {
        "source": "acceptance",
        "max_rounds": 2
      },
      "reason": "A failed acceptance run opens bounded fix tickets and builds them.",
      "needs": [
        "acceptance-run"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "build"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets",
        "acceptance-fixes"
      ]
    },
    {
      "id": "feature-review-fixes",
      "type": "fix_tickets",
      "version": 3,
      "inputs": {
        "source": "feature-review",
        "max_rounds": 2
      },
      "reason": "A failed feature review opens bounded fix tickets and builds them.",
      "needs": [
        "feature-review"
      ]
    },
    {
      "id": "plan-repair",
      "type": "plan_repair",
      "version": 3,
      "inputs": {
        "on": "stuck"
      },
      "reason": "A stuck ticket repairs the plan once, then is built again from the repaired plan."
    },
    {
      "id": "handoff",
      "type": "handoff",
      "version": 3,
      "inputs": {
        "after_tickets": "by-mode"
      },
      "reason": "Hand off after the mode's default number of tickets so a fresh session continues.",
      "needs": [
        "feature-review-fixes"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "build",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Code and web scouts help the first attempt of a ticket when the mode enables them. The mode's settings decide.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke",
        "build-scouts"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-ask",
      "type": "consult",
      "version": 3,
      "inputs": {
        "role": "architect",
        "from": "agent",
        "question": "Does the change hold a design choice the ticket does not settle?"
      },
      "reason": "When the builder raised a question, ask one read-only role and hand the answer to the review.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "review-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "review",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Cheap helpers read the change before the reviewer when the mode enables scouts.",
      "needs": [
        "ticket-ask"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build",
        "context": "Check the new input handling against the spec's limits first."
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "review-scouts"
      ]
    }
  ]
}
```

## Scheduling

Blocks that decide how steps run: per ticket, side by side, or from a saved flow.

### for_each_ticket: build every ticket

Page id: `for_each_ticket`

Run its steps for each ready ticket, in lanes. The template has one; appending another is not allowed.

Block: `for_each_ticket` (version 1). Ratchet class of adding it: `forbidden`.

Parameters:

- `lanes` (the value "auto" or integer, required)
- `max_lanes` (integer, optional)
- `batch_size` (integer, optional)
- `steps` (array of string, required)

Evidence: Per-ticket results and lanes are kept in the run's state; `blocks progress` shows them.

Example:

```json
{
  "flow": "careful",
  "version": 2,
  "steps": [
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings."
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review",
          "second-pass"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-review"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "tickets"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "late-build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "access": "workspace"
      },
      "reason": "Build the ticket again."
    },
    {
      "id": "late-floor",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the plan.",
      "needs": [
        "late-build"
      ]
    },
    {
      "id": "late-footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the footprint.",
      "needs": [
        "late-floor"
      ]
    },
    {
      "id": "late-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run the acceptance tests.",
      "needs": [
        "late-footprint"
      ]
    },
    {
      "id": "late-test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "Prove the test failed first.",
      "needs": [
        "late-acceptance"
      ]
    },
    {
      "id": "late-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 2,
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the ticket.",
      "needs": [
        "late-test-first"
      ]
    },
    {
      "id": "second-pass",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "late-build",
          "late-floor",
          "late-footprint",
          "late-acceptance",
          "late-test-first",
          "late-review"
        ]
      },
      "reason": "A second round over the tickets.",
      "at": "after_tickets"
    }
  ]
}
```

### parallel: run steps side by side

Page id: `parallel`

Run listed steps side by side up to `limit`. Appending one is not allowed.

Block: `parallel` (version 1). Ratchet class of adding it: `forbidden`.

Parameters:

- `steps` (array of string, required)
- `limit` (integer, required)

Evidence: Each child step records its own result.

Example:

```json
{
  "flow": "careful",
  "version": 2,
  "steps": [
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings."
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-review",
          "both-looks"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "tickets"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "spec-look",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "flow-po",
        "access": "read"
      },
      "reason": "Ask the product owner whether the spec still holds."
    },
    {
      "id": "design-look",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "flow-designer",
        "access": "read"
      },
      "reason": "Ask the designer whether the change looks right."
    },
    {
      "id": "both-looks",
      "type": "parallel",
      "version": 1,
      "inputs": {
        "steps": [
          "spec-look",
          "design-look"
        ],
        "limit": 2
      },
      "reason": "Run both consults at once.",
      "at": "after_build"
    }
  ]
}
```

### use_flow: run a saved flow

Page id: `use_flow`

Run another saved flow at a fixed revision with bindings. Appending one is not allowed.

Block: `use_flow` (version 1). Ratchet class of adding it: `forbidden`.

Parameters:

- `flow_id` (string, required)
- `revision` (string, required)
- `bindings` (object, required)

Evidence: The used flow's id and revision are kept with the step.

Example:

```json
{
  "flow": "careful",
  "version": 2,
  "steps": [
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings."
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-review",
          "saved-plan"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "tickets"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "saved-plan",
      "type": "use_flow",
      "version": 1,
      "inputs": {
        "flow_id": "plan-with-brief",
        "revision": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        "bindings": {}
      },
      "reason": "Reuse the saved planning flow.",
      "at": "before_build"
    }
  ]
}
```

## Choosing the path

Blocks that route a run by measured facts, a fresh role's pick or the user's.

### when: route by what the script measures

Page id: `when`

Evaluate a condition on facts the script measures (`touches`, `failures`, `attempt`, `check`, `diff_lines`, `budget_spent`, `consult`) and route to `then`, or `otherwise`. Targets are step ids and the route words `build` and `stop`.

Block: `when` (version 2). Ratchet class of adding it: `stricter`.

Parameters:

- `condition` (any value, required)
- `then` (array of string, required)
- `otherwise` (array of string, optional)

Evidence: Each route is recorded as `BLOCK-ROUTE <step> <selected> <by>`.

Example:

```json
{
  "flow": "careful",
  "version": 2,
  "steps": [
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings."
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-review",
          "auth-touch"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "tickets"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "auth-touch",
      "type": "when",
      "version": 2,
      "inputs": {
        "condition": {
          "touches": "src/auth/"
        },
        "then": [
          "security-review"
        ]
      },
      "reason": "Sign-in code gets a security review even at level 2.",
      "at": "after_review"
    },
    {
      "id": "security-review",
      "type": "review",
      "version": 2,
      "inputs": {
        "reviewers": 1,
        "rounds": 2,
        "on_fail": "build",
        "scope": "ticket",
        "specialty": "security"
      },
      "reason": "Probe the sign-in change as a hostile caller."
    }
  ]
}
```

### decide: a fresh role picks

Page id: `decide`

Let a fresh read-only role (`by`) pick one of the options and route by its pick. An unattended run, a bad pick or `max` reached takes `default`. An option that routes to `build` needs `max`, and the default must not route to `build`.

Block: `decide` (version 2). Ratchet class of adding it: `stricter`.

Parameters:

- `by` (string, required)
- `question` (string, required)
- `options` (array of object, required)
- `default` (string, required)
- `max` (integer, optional)

Evidence: The `DECIDE` event and the pick with its reason are kept; `blocks progress` shows the pending decision.

Example:

```json
{
  "flow": "careful",
  "version": 2,
  "steps": [
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings."
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-review",
          "twice-failed"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "tickets"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "twice-failed",
      "type": "when",
      "version": 2,
      "inputs": {
        "condition": {
          "failures": {
            "at_least": 2
          }
        },
        "then": [
          "next-move"
        ]
      },
      "reason": "Two failed rounds usually mean the plan, not the code.",
      "at": "on_fail"
    },
    {
      "id": "next-move",
      "type": "decide",
      "version": 2,
      "inputs": {
        "by": "flow-architect",
        "question": "This ticket failed twice. What next?",
        "options": [
          {
            "id": "rebuild",
            "label": "Build again with the findings",
            "then": [
              "build"
            ]
          },
          {
            "id": "halt",
            "label": "Stop for the user",
            "then": [
              "stop"
            ]
          }
        ],
        "default": "halt",
        "max": 1
      },
      "reason": "A fresh architect reads the findings and picks the cheapest way on."
    }
  ]
}
```

### ask_human: the user picks

Page id: `ask_human`

Ask the user a question with options. Under auto the `default` is taken. Every `ask_human` outside the template needs a `default`.

Block: `ask_human` (version 2). Ratchet class of adding it: `stricter`.

Parameters:

- `question` (string, required)
- `options` (array of object, required)
- `card` (string, optional)
- `default` (string, required)
- `max` (integer, optional)

Evidence: The `ASK-HUMAN` event and the answer are kept; an unattended run records that the default was taken.

Example:

```json
{
  "flow": "careful",
  "version": 2,
  "steps": [
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings."
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-review",
          "risky-ticket"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "tickets"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "risky-ticket",
      "type": "when",
      "version": 2,
      "inputs": {
        "condition": {
          "touches": "migrations/"
        },
        "then": [
          "ask-before-risky"
        ]
      },
      "reason": "A ticket that touches migrations asks the user first.",
      "at": "before_build"
    },
    {
      "id": "ask-before-risky",
      "type": "ask_human",
      "version": 2,
      "inputs": {
        "question": "This ticket changes migrations. Build it now?",
        "options": [
          {
            "id": "go",
            "label": "Build it"
          },
          {
            "id": "hold",
            "label": "Stop and wait",
            "then": [
              "stop"
            ]
          }
        ],
        "default": "go",
        "max": 1
      },
      "reason": "The user decides before a risky ticket is built."
    }
  ]
}
```

## Changing a running flow

How a run's flow may change: the ratchet classes, `adopt`, `unsafe` and `blocks propose`.

### The ratchet classes

Page id: `ratchet-classes`

A change to the running flow is sorted by a pure classifier: `stricter` (adds a check, a ticket review, a read-only consult, a `when`, an `ask_human` or a `decide` by a read-only role), `scope` (adds a ticket), `looser` (removes or changes an appended step, adds `adopt`) and `forbidden` (changes a template step or the mode, adds `unsafe`, appends a step of another type or a writing agent, names an unregistered check). The overall class is the most severe.

Evidence: Each change is recorded as `BLOCK-CHANGE-<CLASS> <digest12> <outcome>`.

Example:

```json
{
  "flow": "careful",
  "version": 2,
  "steps": [
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings."
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-review",
          "auth-touch"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "tickets"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "auth-touch",
      "type": "when",
      "version": 2,
      "inputs": {
        "condition": {
          "touches": "src/auth/"
        },
        "then": [
          "security-review"
        ]
      },
      "reason": "Sign-in code gets a security review even at level 2.",
      "at": "after_review"
    },
    {
      "id": "security-review",
      "type": "review",
      "version": 2,
      "inputs": {
        "reviewers": 1,
        "rounds": 2,
        "on_fail": "build",
        "scope": "ticket",
        "specialty": "security"
      },
      "reason": "Probe the sign-in change as a hostile caller."
    }
  ]
}
```

### adopt: let stricter changes in

Page id: `adopt`

`"adopt": "stricter"` in the approved flow lets the run adopt a stricter proposal without asking. Without it, a stricter change waits for the user's yes, or is refused under auto.

Evidence: Adopted changes are committed and listed in `blocks progress` as changes.

Example:

```json
{
  "flow": "careful",
  "version": 2,
  "steps": [
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings."
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-review",
          "auth-touch"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "tickets"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "auth-touch",
      "type": "when",
      "version": 2,
      "inputs": {
        "condition": {
          "touches": "src/auth/"
        },
        "then": [
          "security-review"
        ]
      },
      "reason": "Sign-in code gets a security review even at level 2.",
      "at": "after_review"
    },
    {
      "id": "security-review",
      "type": "review",
      "version": 2,
      "inputs": {
        "reviewers": 1,
        "rounds": 2,
        "on_fail": "build",
        "scope": "ticket",
        "specialty": "security"
      },
      "reason": "Probe the sign-in change as a hostile caller."
    }
  ],
  "adopt": "stricter"
}
```

### unsafe: a flow looser than its mode

Page id: `unsafe`

`"unsafe": "<reason>"` marks a flow that is looser than its mode's template. Even then it may not drop a floor item, and a proposal cannot add the mark.

Evidence: The mark and its reason are kept with the approved flow.

Example:

```json
{
  "flow": "careful",
  "version": 2,
  "steps": [
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings."
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-review"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "tickets"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "test-first"
      ]
    }
  ],
  "unsafe": "This ticket set has no tests to run."
}
```

### blocks propose: change a running flow

Page id: `blocks-propose`

`feature-flow blocks propose <feature> <file>` sends `{reason, flow, tickets?}` to the run; the ratchet adopts, holds or refuses it. `--approve <digest>` commits a waiting change and `--discard <digest>` drops it. It needs the run's session and trust token.

Evidence: The diff, `CHANGE <class> <digest>` and the outcome are printed and recorded.

Example:

```json
{
  "flow": "careful",
  "version": 2,
  "steps": [
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings."
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-review",
          "auth-touch"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "tickets"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "auth-touch",
      "type": "when",
      "version": 2,
      "inputs": {
        "condition": {
          "touches": "src/auth/"
        },
        "then": [
          "security-review"
        ]
      },
      "reason": "Sign-in code gets a security review even at level 2.",
      "at": "after_review"
    },
    {
      "id": "security-review",
      "type": "review",
      "version": 2,
      "inputs": {
        "reviewers": 1,
        "rounds": 2,
        "on_fail": "build",
        "scope": "ticket",
        "specialty": "security"
      },
      "reason": "Probe the sign-in change as a hostile caller."
    }
  ]
}
```

## Recipes

Whole examples to copy and adjust.

### A security review on a touched path

Page id: `recipe-security-review`

Add a specialist review whenever a ticket touches sensitive code, whatever its level.

Evidence: A `BLOCK-ROUTE` for `auth-touch` and the review's verdict.

Example:

```json
{
  "flow": "careful",
  "version": 2,
  "steps": [
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings."
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-review",
          "auth-touch"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "tickets"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "auth-touch",
      "type": "when",
      "version": 2,
      "inputs": {
        "condition": {
          "touches": "src/auth/"
        },
        "then": [
          "security-review"
        ]
      },
      "reason": "Sign-in code gets a security review even at level 2.",
      "at": "after_review"
    },
    {
      "id": "security-review",
      "type": "review",
      "version": 2,
      "inputs": {
        "reviewers": 1,
        "rounds": 2,
        "on_fail": "build",
        "scope": "ticket",
        "specialty": "security"
      },
      "reason": "Probe the sign-in change as a hostile caller."
    }
  ]
}
```

### An architect after two failures

Page id: `recipe-architect-after-two-failures`

After two failed rounds, let a fresh architect pick between another build and stopping for the user.

Evidence: A `BLOCK-ROUTE` for `twice-failed`, then the `DECIDE` event with the pick.

Example:

```json
{
  "flow": "careful",
  "version": 2,
  "steps": [
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings."
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-review",
          "twice-failed"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "tickets"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "twice-failed",
      "type": "when",
      "version": 2,
      "inputs": {
        "condition": {
          "failures": {
            "at_least": 2
          }
        },
        "then": [
          "next-move"
        ]
      },
      "reason": "Two failed rounds usually mean the plan, not the code.",
      "at": "on_fail"
    },
    {
      "id": "next-move",
      "type": "decide",
      "version": 2,
      "inputs": {
        "by": "flow-architect",
        "question": "This ticket failed twice. What next?",
        "options": [
          {
            "id": "rebuild",
            "label": "Build again with the findings",
            "then": [
              "build"
            ]
          },
          {
            "id": "halt",
            "label": "Stop for the user",
            "then": [
              "stop"
            ]
          }
        ],
        "default": "halt",
        "max": 1
      },
      "reason": "A fresh architect reads the findings and picks the cheapest way on."
    }
  ]
}
```

### A question before a risky ticket

Page id: `recipe-question-before-risky-ticket`

Ask the user before a ticket that touches migrations is built; an unattended run takes the default.

Evidence: An `ASK-HUMAN` event and the user's pick, or the default under auto.

Example:

```json
{
  "flow": "careful",
  "version": 2,
  "steps": [
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings."
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-review",
          "risky-ticket"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "tickets"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "risky-ticket",
      "type": "when",
      "version": 2,
      "inputs": {
        "condition": {
          "touches": "migrations/"
        },
        "then": [
          "ask-before-risky"
        ]
      },
      "reason": "A ticket that touches migrations asks the user first.",
      "at": "before_build"
    },
    {
      "id": "ask-before-risky",
      "type": "ask_human",
      "version": 2,
      "inputs": {
        "question": "This ticket changes migrations. Build it now?",
        "options": [
          {
            "id": "go",
            "label": "Build it"
          },
          {
            "id": "hold",
            "label": "Stop and wait",
            "then": [
              "stop"
            ]
          }
        ],
        "default": "go",
        "max": 1
      },
      "reason": "The user decides before a risky ticket is built."
    }
  ]
}
```

### A check at the end

Page id: `recipe-check-at-end`

Run a registered check for each ticket after its review; register it in `commands.md` first.

Evidence: One check attempt per ticket with its exit code and output digest.

Example:

```json
{
  "flow": "careful",
  "version": 2,
  "steps": [
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings."
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-review",
          "compat-check"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "tickets"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "compat-check",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "compat"
      },
      "reason": "Run the project's compatibility check on every ticket.",
      "at": "after_review"
    }
  ]
}
```

## Program steps

The blocks of a version 3 flow, which the interpreter runs step by step: the brainstorm and scouts before the plan, the tester, the acceptance run and its fix tickets, consults, the plan repair and the handoff. Read them with `--version 3`.

### brainstorm: ask before the plan is written

Page id: `brainstorm`

Ask the planner's brainstorm questions before the plan is written, in the style `type` names (learn, map, quick, explore or by-user); `offer` lets the user choose first. The careful and feature templates carry one; small mode has none, so adding it there loosens the flow and needs the user's yes.

Block: `brainstorm` (version 3). Ratchet class of adding it: `looser`.

Parameters:

- `type` (one of learn, map, quick, explore, by-user, required)
- `offer` (boolean, optional)
- `helpers` (array of string, optional)

Evidence: A `BLOCK-STEP brainstorm` line, then the questions and the user's answers in the plan's decisions.

Example:

```json
{
  "flow": "small",
  "version": 3,
  "steps": [
    {
      "id": "plan-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "plan",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Cheap read-only helpers look at the code before the plan is written when the mode enables scouts.",
      "needs": [
        "brainstorm"
      ]
    },
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Skip the brainstorm and the independent plan-review handoff.",
      "needs": [
        "plan-scouts"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "tickets",
          "checkpoint",
          "feature-review",
          "tester",
          "acceptance-run",
          "acceptance-fixes",
          "feature-review-fixes",
          "plan-repair",
          "handoff"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "tester",
      "type": "tester",
      "version": 3,
      "inputs": {},
      "reason": "Have the tester write the acceptance tests from the spec before the first ticket."
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": 1,
        "max_lanes": 1,
        "batch_size": 5,
        "steps": [
          "smoke",
          "build-scouts",
          "build",
          "quick-gate",
          "floor-guard",
          "footprint",
          "test-first",
          "ticket-ask",
          "review-scouts",
          "boundary"
        ]
      },
      "reason": "Build ready tickets and hand off after 6 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review. Batch independent eligible tickets in serial fast scheduling with the gate on.",
      "needs": [
        "tester"
      ]
    },
    {
      "id": "checkpoint",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "end",
        "checks": [
          "done-when",
          "ticket-acceptance"
        ]
      },
      "reason": "Run the full gate and deferred checks at HEAD after the last ticket. Skip when no tickets are deferred.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "acceptance-run",
      "type": "acceptance_run",
      "version": 3,
      "inputs": {
        "on_fail": "acceptance-fixes"
      },
      "reason": "Run the approved acceptance command once every ticket is resolved.",
      "needs": [
        "checkpoint"
      ]
    },
    {
      "id": "acceptance-fixes",
      "type": "fix_tickets",
      "version": 3,
      "inputs": {
        "source": "acceptance",
        "max_rounds": 2
      },
      "reason": "A failed acceptance run opens bounded fix tickets and builds them.",
      "needs": [
        "acceptance-run"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "build"
      },
      "reason": "Review the deferred tickets at the end when there are any. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "checkpoint",
        "acceptance-fixes"
      ]
    },
    {
      "id": "feature-review-fixes",
      "type": "fix_tickets",
      "version": 3,
      "inputs": {
        "source": "feature-review",
        "max_rounds": 2
      },
      "reason": "A failed feature review opens bounded fix tickets and builds them.",
      "needs": [
        "feature-review"
      ]
    },
    {
      "id": "plan-repair",
      "type": "plan_repair",
      "version": 3,
      "inputs": {
        "on": "stuck"
      },
      "reason": "A stuck ticket repairs the plan once, then is built again from the repaired plan."
    },
    {
      "id": "handoff",
      "type": "handoff",
      "version": 3,
      "inputs": {
        "after_tickets": "by-mode"
      },
      "reason": "Hand off after the mode's default number of tickets so a fresh session continues.",
      "needs": [
        "feature-review-fixes"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "build",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Code and web scouts help the first attempt of a ticket when the mode enables them. Small mode has them off by default.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Scouts are off by default.",
      "needs": [
        "smoke",
        "build-scouts"
      ]
    },
    {
      "id": "quick-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Quick",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the quick gate only when the plan has a usable Quick command. A small batch can run its gate once for the batch.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "quick-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-ask",
      "type": "consult",
      "version": 3,
      "inputs": {
        "role": "architect",
        "from": "agent",
        "question": "Does the change hold a design choice the ticket does not settle?"
      },
      "reason": "When the builder raised a question, ask one read-only role and hand the answer to the review.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "review-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "review",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Cheap helpers read the change before the reviewer when the mode enables scouts.",
      "needs": [
        "ticket-ask"
      ]
    },
    {
      "id": "boundary",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "level": 3
        },
        "then": [
          "boundary-gate",
          "review-style"
        ]
      },
      "reason": "Use effective level after the diff, including Sensitive paths and required raises. Lower or unlevelled tickets defer their own full checks and review to the checkpoint.",
      "needs": [
        "review-scouts"
      ]
    },
    {
      "id": "boundary-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each",
        "checks": [
          "done-when",
          "ticket-acceptance"
        ]
      },
      "reason": "A level 3 ticket keeps the approved full gate and its own mapped checks."
    },
    {
      "id": "review-style",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "ticket_field": "Review",
          "equals": "full"
        },
        "then": [
          "full-spec",
          "full-quality"
        ],
        "otherwise": [
          "boundary-review"
        ]
      },
      "reason": "Use the approved Review field. A failed ticket review goes back to its builder within the level's round cap. The outer builder is beyond this branch's rework scope.",
      "needs": [
        "boundary-gate"
      ]
    },
    {
      "id": "full-spec",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-reviewer",
        "guide": "review",
        "access": "read"
      },
      "reason": "Check specification before quality."
    },
    {
      "id": "full-quality",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-reviewer",
        "guide": "review-quality",
        "access": "read"
      },
      "reason": "Give the ticket its separate quality pass.",
      "needs": [
        "full-spec"
      ]
    },
    {
      "id": "boundary-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-reviewer",
        "guide": "review-single",
        "access": "read"
      },
      "reason": "One reviewer checks specification and quality and probes the boundary."
    },
    {
      "id": "brainstorm",
      "type": "brainstorm",
      "version": 3,
      "inputs": {
        "type": "learn",
        "offer": true
      },
      "reason": "Ask what the user wants before the plan is written."
    }
  ]
}
```

### scout: cheap helpers read the code first

Page id: `scout`

Run cheap read-only helper agents at one phase (plan, build, review or consult) and hand their unverified findings to the next agent. `enabled: by-mode` lets the mode's settings decide. The example adds a scout for the consult phase inside the ticket loop.

Block: `scout` (version 3). Ratchet class of adding it: `stricter`.

Parameters:

- `phase` (one of plan, build, review, consult, required)
- `limit` (integer, required)
- `enabled` (boolean or the value "by-mode", required)
- `context` (string, optional): A plain text note from the flow author to the agent of this step, at most 2000 characters. The conductor adds it to the prompt after the guide; the guide's rules win.

Evidence: A `BLOCK-STEP` line for the scout and the helpers' findings in the next agent's prompt, marked unverified.

Example:

```json
{
  "flow": "careful",
  "version": 3,
  "steps": [
    {
      "id": "brainstorm",
      "type": "brainstorm",
      "version": 3,
      "inputs": {
        "type": "by-user",
        "offer": false
      },
      "reason": "Ask the brainstorm questions before the plan is written. Required in careful mode."
    },
    {
      "id": "plan-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "plan",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Cheap read-only helpers look at the code before the plan is written when the mode enables scouts.",
      "needs": [
        "brainstorm"
      ]
    },
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings.",
      "needs": [
        "plan-scouts"
      ]
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review",
          "tester",
          "acceptance-run",
          "acceptance-fixes",
          "feature-review-fixes",
          "plan-repair",
          "handoff"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tester",
      "type": "tester",
      "version": 3,
      "inputs": {},
      "reason": "Have the tester write the acceptance tests from the spec before the first ticket.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build-scouts",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-ask",
          "review-scouts",
          "ticket-review",
          "consult-scout"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate",
        "tester"
      ]
    },
    {
      "id": "acceptance-run",
      "type": "acceptance_run",
      "version": 3,
      "inputs": {
        "on_fail": "acceptance-fixes"
      },
      "reason": "Run the approved acceptance command once every ticket is resolved.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "acceptance-fixes",
      "type": "fix_tickets",
      "version": 3,
      "inputs": {
        "source": "acceptance",
        "max_rounds": 2
      },
      "reason": "A failed acceptance run opens bounded fix tickets and builds them.",
      "needs": [
        "acceptance-run"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "build"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets",
        "acceptance-fixes"
      ]
    },
    {
      "id": "feature-review-fixes",
      "type": "fix_tickets",
      "version": 3,
      "inputs": {
        "source": "feature-review",
        "max_rounds": 2
      },
      "reason": "A failed feature review opens bounded fix tickets and builds them.",
      "needs": [
        "feature-review"
      ]
    },
    {
      "id": "plan-repair",
      "type": "plan_repair",
      "version": 3,
      "inputs": {
        "on": "stuck"
      },
      "reason": "A stuck ticket repairs the plan once, then is built again from the repaired plan."
    },
    {
      "id": "handoff",
      "type": "handoff",
      "version": 3,
      "inputs": {
        "after_tickets": "by-mode"
      },
      "reason": "Hand off after the mode's default number of tickets so a fresh session continues.",
      "needs": [
        "feature-review-fixes"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "build",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Code and web scouts help the first attempt of a ticket when the mode enables them. The mode's settings decide.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke",
        "build-scouts"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-ask",
      "type": "consult",
      "version": 3,
      "inputs": {
        "role": "architect",
        "from": "agent",
        "question": "Does the change hold a design choice the ticket does not settle?"
      },
      "reason": "When the builder raised a question, ask one read-only role and hand the answer to the review.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "review-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "review",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Cheap helpers read the change before the reviewer when the mode enables scouts.",
      "needs": [
        "ticket-ask"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "review-scouts"
      ]
    },
    {
      "id": "consult-scout",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "consult",
        "limit": 2,
        "enabled": true
      },
      "reason": "Helpers read the code before the architect is asked.",
      "needs": [
        "ticket-ask"
      ]
    }
  ]
}
```

### tester: acceptance tests from the spec

Page id: `tester`

Have a tester write the acceptance tests from the spec before the build, or after the ticket `after_ticket` names. Every template carries one that runs before the first ticket; moving it later changes the scope of the flow.

Block: `tester` (version 3). Ratchet class of adding it: `none`.

Parameters:

- `after_ticket` (string, optional)
- `context` (string, optional): A plain text note from the flow author to the agent of this step, at most 2000 characters. The conductor adds it to the prompt after the guide; the guide's rules win.

Evidence: A `BLOCK-STEP tester` line and the acceptance tests under the plan's acceptance folder.

Example:

```json
{
  "flow": "careful",
  "version": 3,
  "steps": [
    {
      "id": "brainstorm",
      "type": "brainstorm",
      "version": 3,
      "inputs": {
        "type": "by-user",
        "offer": false
      },
      "reason": "Ask the brainstorm questions before the plan is written. Required in careful mode."
    },
    {
      "id": "plan-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "plan",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Cheap read-only helpers look at the code before the plan is written when the mode enables scouts.",
      "needs": [
        "brainstorm"
      ]
    },
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings.",
      "needs": [
        "plan-scouts"
      ]
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review",
          "tester",
          "acceptance-run",
          "acceptance-fixes",
          "feature-review-fixes",
          "plan-repair",
          "handoff"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tester",
      "type": "tester",
      "version": 3,
      "inputs": {},
      "reason": "Have the tester write the acceptance tests from the spec before the first ticket.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build-scouts",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-ask",
          "review-scouts",
          "ticket-review"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate",
        "tester"
      ]
    },
    {
      "id": "acceptance-run",
      "type": "acceptance_run",
      "version": 3,
      "inputs": {
        "on_fail": "acceptance-fixes"
      },
      "reason": "Run the approved acceptance command once every ticket is resolved.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "acceptance-fixes",
      "type": "fix_tickets",
      "version": 3,
      "inputs": {
        "source": "acceptance",
        "max_rounds": 2
      },
      "reason": "A failed acceptance run opens bounded fix tickets and builds them.",
      "needs": [
        "acceptance-run"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "build"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets",
        "acceptance-fixes"
      ]
    },
    {
      "id": "feature-review-fixes",
      "type": "fix_tickets",
      "version": 3,
      "inputs": {
        "source": "feature-review",
        "max_rounds": 2
      },
      "reason": "A failed feature review opens bounded fix tickets and builds them.",
      "needs": [
        "feature-review"
      ]
    },
    {
      "id": "plan-repair",
      "type": "plan_repair",
      "version": 3,
      "inputs": {
        "on": "stuck"
      },
      "reason": "A stuck ticket repairs the plan once, then is built again from the repaired plan."
    },
    {
      "id": "handoff",
      "type": "handoff",
      "version": 3,
      "inputs": {
        "after_tickets": "by-mode"
      },
      "reason": "Hand off after the mode's default number of tickets so a fresh session continues.",
      "needs": [
        "feature-review-fixes"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "build",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Code and web scouts help the first attempt of a ticket when the mode enables them. The mode's settings decide.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke",
        "build-scouts"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-ask",
      "type": "consult",
      "version": 3,
      "inputs": {
        "role": "architect",
        "from": "agent",
        "question": "Does the change hold a design choice the ticket does not settle?"
      },
      "reason": "When the builder raised a question, ask one read-only role and hand the answer to the review.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "review-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "review",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Cheap helpers read the change before the reviewer when the mode enables scouts.",
      "needs": [
        "ticket-ask"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "review-scouts"
      ]
    }
  ]
}
```

### acceptance_run: one explicit acceptance run

Page id: `acceptance_run`

Run the approved acceptance command once every ticket is resolved. `on_fail` names the `fix_tickets` step that opens fix tickets for a failure. A flow has at most one, and the templates carry it, so removing it is forbidden.

Block: `acceptance_run` (version 3). Ratchet class of adding it: `none`.

Parameters:

- `on_fail` (string, required)

Evidence: A `BLOCK-STEP acceptance-run` line with the command's exit code and a digest of its output.

Example:

```json
{
  "flow": "careful",
  "version": 3,
  "steps": [
    {
      "id": "brainstorm",
      "type": "brainstorm",
      "version": 3,
      "inputs": {
        "type": "by-user",
        "offer": false
      },
      "reason": "Ask the brainstorm questions before the plan is written. Required in careful mode."
    },
    {
      "id": "plan-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "plan",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Cheap read-only helpers look at the code before the plan is written when the mode enables scouts.",
      "needs": [
        "brainstorm"
      ]
    },
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings.",
      "needs": [
        "plan-scouts"
      ]
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review",
          "tester",
          "acceptance-run",
          "acceptance-fixes",
          "feature-review-fixes",
          "plan-repair",
          "handoff"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tester",
      "type": "tester",
      "version": 3,
      "inputs": {},
      "reason": "Have the tester write the acceptance tests from the spec before the first ticket.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build-scouts",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-ask",
          "review-scouts",
          "ticket-review"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate",
        "tester"
      ]
    },
    {
      "id": "acceptance-run",
      "type": "acceptance_run",
      "version": 3,
      "inputs": {
        "on_fail": "acceptance-fixes"
      },
      "reason": "Run the approved acceptance command once every ticket is resolved.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "acceptance-fixes",
      "type": "fix_tickets",
      "version": 3,
      "inputs": {
        "source": "acceptance",
        "max_rounds": 2
      },
      "reason": "A failed acceptance run opens bounded fix tickets and builds them.",
      "needs": [
        "acceptance-run"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "build"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets",
        "acceptance-fixes"
      ]
    },
    {
      "id": "feature-review-fixes",
      "type": "fix_tickets",
      "version": 3,
      "inputs": {
        "source": "feature-review",
        "max_rounds": 2
      },
      "reason": "A failed feature review opens bounded fix tickets and builds them.",
      "needs": [
        "feature-review"
      ]
    },
    {
      "id": "plan-repair",
      "type": "plan_repair",
      "version": 3,
      "inputs": {
        "on": "stuck"
      },
      "reason": "A stuck ticket repairs the plan once, then is built again from the repaired plan."
    },
    {
      "id": "handoff",
      "type": "handoff",
      "version": 3,
      "inputs": {
        "after_tickets": "by-mode"
      },
      "reason": "Hand off after the mode's default number of tickets so a fresh session continues.",
      "needs": [
        "feature-review-fixes"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "build",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Code and web scouts help the first attempt of a ticket when the mode enables them. The mode's settings decide.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke",
        "build-scouts"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-ask",
      "type": "consult",
      "version": 3,
      "inputs": {
        "role": "architect",
        "from": "agent",
        "question": "Does the change hold a design choice the ticket does not settle?"
      },
      "reason": "When the builder raised a question, ask one read-only role and hand the answer to the review.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "review-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "review",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Cheap helpers read the change before the reviewer when the mode enables scouts.",
      "needs": [
        "ticket-ask"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "review-scouts"
      ]
    }
  ]
}
```

### fix_tickets: bounded fix tickets

Page id: `fix_tickets`

Write bounded fix tickets from a failed acceptance run (`source: acceptance`) or a failed feature review (`source: feature-review`) and build them, at most `max_rounds` times. It needs its source step in `needs`.

Block: `fix_tickets` (version 3). Ratchet class of adding it: `none`.

Parameters:

- `source` (one of acceptance, feature-review, required)
- `max_rounds` (integer, required)

Evidence: A `BLOCK-STEP` line per round and the fix tickets in the plan.

Example:

```json
{
  "flow": "careful",
  "version": 3,
  "steps": [
    {
      "id": "brainstorm",
      "type": "brainstorm",
      "version": 3,
      "inputs": {
        "type": "by-user",
        "offer": false
      },
      "reason": "Ask the brainstorm questions before the plan is written. Required in careful mode."
    },
    {
      "id": "plan-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "plan",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Cheap read-only helpers look at the code before the plan is written when the mode enables scouts.",
      "needs": [
        "brainstorm"
      ]
    },
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings.",
      "needs": [
        "plan-scouts"
      ]
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review",
          "tester",
          "acceptance-run",
          "acceptance-fixes",
          "feature-review-fixes",
          "plan-repair",
          "handoff"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tester",
      "type": "tester",
      "version": 3,
      "inputs": {},
      "reason": "Have the tester write the acceptance tests from the spec before the first ticket.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build-scouts",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-ask",
          "review-scouts",
          "ticket-review"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate",
        "tester"
      ]
    },
    {
      "id": "acceptance-run",
      "type": "acceptance_run",
      "version": 3,
      "inputs": {
        "on_fail": "acceptance-fixes"
      },
      "reason": "Run the approved acceptance command once every ticket is resolved.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "acceptance-fixes",
      "type": "fix_tickets",
      "version": 3,
      "inputs": {
        "source": "acceptance",
        "max_rounds": 2
      },
      "reason": "A failed acceptance run opens bounded fix tickets and builds them.",
      "needs": [
        "acceptance-run"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "build"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets",
        "acceptance-fixes"
      ]
    },
    {
      "id": "feature-review-fixes",
      "type": "fix_tickets",
      "version": 3,
      "inputs": {
        "source": "feature-review",
        "max_rounds": 2
      },
      "reason": "A failed feature review opens bounded fix tickets and builds them.",
      "needs": [
        "feature-review"
      ]
    },
    {
      "id": "plan-repair",
      "type": "plan_repair",
      "version": 3,
      "inputs": {
        "on": "stuck"
      },
      "reason": "A stuck ticket repairs the plan once, then is built again from the repaired plan."
    },
    {
      "id": "handoff",
      "type": "handoff",
      "version": 3,
      "inputs": {
        "after_tickets": "by-mode"
      },
      "reason": "Hand off after the mode's default number of tickets so a fresh session continues.",
      "needs": [
        "feature-review-fixes"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "build",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Code and web scouts help the first attempt of a ticket when the mode enables them. The mode's settings decide.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke",
        "build-scouts"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-ask",
      "type": "consult",
      "version": 3,
      "inputs": {
        "role": "architect",
        "from": "agent",
        "question": "Does the change hold a design choice the ticket does not settle?"
      },
      "reason": "When the builder raised a question, ask one read-only role and hand the answer to the review.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "review-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "review",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Cheap helpers read the change before the reviewer when the mode enables scouts.",
      "needs": [
        "ticket-ask"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "review-scouts"
      ]
    }
  ]
}
```

### consult: ask one read-only role

Page id: `consult`

Ask one read-only role (architect, designer or po) a question mid-run and hand the answer to the next agent. `from` names who may raise it (`agent` waits for the builder's question). Adding one is stricter.

Block: `consult` (version 3). Ratchet class of adding it: `stricter`.

Parameters:

- `role` (one of architect, designer, po, required)
- `question` (string, required)
- `from` (string, optional)
- `context` (string, optional): A plain text note from the flow author to the agent of this step, at most 2000 characters. The conductor adds it to the prompt after the guide; the guide's rules win.

Evidence: A `BLOCK-STEP` line and the role's answer, recorded as a consultation.

Example:

```json
{
  "flow": "careful",
  "version": 3,
  "steps": [
    {
      "id": "brainstorm",
      "type": "brainstorm",
      "version": 3,
      "inputs": {
        "type": "by-user",
        "offer": false
      },
      "reason": "Ask the brainstorm questions before the plan is written. Required in careful mode."
    },
    {
      "id": "plan-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "plan",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Cheap read-only helpers look at the code before the plan is written when the mode enables scouts.",
      "needs": [
        "brainstorm"
      ]
    },
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings.",
      "needs": [
        "plan-scouts"
      ]
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review",
          "tester",
          "acceptance-run",
          "acceptance-fixes",
          "feature-review-fixes",
          "plan-repair",
          "handoff"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tester",
      "type": "tester",
      "version": 3,
      "inputs": {},
      "reason": "Have the tester write the acceptance tests from the spec before the first ticket.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build-scouts",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-ask",
          "review-scouts",
          "ticket-review",
          "design-consult"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate",
        "tester"
      ]
    },
    {
      "id": "acceptance-run",
      "type": "acceptance_run",
      "version": 3,
      "inputs": {
        "on_fail": "acceptance-fixes"
      },
      "reason": "Run the approved acceptance command once every ticket is resolved.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "acceptance-fixes",
      "type": "fix_tickets",
      "version": 3,
      "inputs": {
        "source": "acceptance",
        "max_rounds": 2
      },
      "reason": "A failed acceptance run opens bounded fix tickets and builds them.",
      "needs": [
        "acceptance-run"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "build"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets",
        "acceptance-fixes"
      ]
    },
    {
      "id": "feature-review-fixes",
      "type": "fix_tickets",
      "version": 3,
      "inputs": {
        "source": "feature-review",
        "max_rounds": 2
      },
      "reason": "A failed feature review opens bounded fix tickets and builds them.",
      "needs": [
        "feature-review"
      ]
    },
    {
      "id": "plan-repair",
      "type": "plan_repair",
      "version": 3,
      "inputs": {
        "on": "stuck"
      },
      "reason": "A stuck ticket repairs the plan once, then is built again from the repaired plan."
    },
    {
      "id": "handoff",
      "type": "handoff",
      "version": 3,
      "inputs": {
        "after_tickets": "by-mode"
      },
      "reason": "Hand off after the mode's default number of tickets so a fresh session continues.",
      "needs": [
        "feature-review-fixes"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "build",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Code and web scouts help the first attempt of a ticket when the mode enables them. The mode's settings decide.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke",
        "build-scouts"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-ask",
      "type": "consult",
      "version": 3,
      "inputs": {
        "role": "architect",
        "from": "agent",
        "question": "Does the change hold a design choice the ticket does not settle?"
      },
      "reason": "When the builder raised a question, ask one read-only role and hand the answer to the review.",
      "needs": [
        "design-consult"
      ]
    },
    {
      "id": "review-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "review",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Cheap helpers read the change before the reviewer when the mode enables scouts.",
      "needs": [
        "ticket-ask"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "review-scouts"
      ]
    },
    {
      "id": "design-consult",
      "type": "consult",
      "version": 3,
      "inputs": {
        "role": "architect",
        "question": "Is the design safe for the callers?",
        "from": "agent"
      },
      "reason": "Ask the architect before the review starts.",
      "needs": [
        "test-first"
      ]
    }
  ]
}
```

### plan_repair: repair a stuck plan

Page id: `plan_repair`

Repair the plan when a ticket is stuck (`on: stuck`) or the plan has a gap (`on: gap`), then build the ticket again from the repaired plan. Without one a stuck ticket stops the run. The example adds a gap repair to explore mode, which has none; the ratchet counts that as looser.

Block: `plan_repair` (version 3). Ratchet class of adding it: `looser`.

Parameters:

- `on` (one of stuck, gap, required)

Evidence: A `BLOCK-STEP plan-repair` line, the repaired plan's new revision and the ticket built again.

Example:

```json
{
  "flow": "explore",
  "version": 3,
  "steps": [
    {
      "id": "setup",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Which mode should follow exploration if the idea goes ahead?",
        "options": [
          {
            "id": "feature",
            "label": "Feature, the default"
          },
          {
            "id": "careful",
            "label": "Careful"
          }
        ]
      },
      "reason": "The guided setup chooses the eventual build mode, plus brainstorm type, scouts and helpers."
    },
    {
      "id": "explore",
      "type": "brainstorm",
      "version": 3,
      "inputs": {
        "type": "explore"
      },
      "reason": "Scout existing approaches and inform the exploration verdict.",
      "needs": [
        "setup"
      ]
    },
    {
      "id": "go-no-go",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Proceed with the idea?",
        "options": [
          {
            "id": "go",
            "label": "Go"
          },
          {
            "id": "no-go",
            "label": "No-go"
          }
        ]
      },
      "reason": "When the brainstorm type is Explore, No-go stops here and leaves no brief. Go continues to a brief. Other brainstorm types hand off the chosen option.",
      "needs": [
        "explore"
      ]
    },
    {
      "id": "feature-on-go",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "all": [
            {
              "decision": "go-no-go",
              "choice": "go"
            },
            {
              "decision": "setup",
              "choice": "feature"
            }
          ]
        },
        "then": [
          "feature-planning"
        ]
      },
      "reason": "Take the brief into feature planning only after Go.",
      "needs": [
        "setup",
        "go-no-go"
      ]
    },
    {
      "id": "feature-planning",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Hand the brief to the feature planner. Its plan approval controls the build. An already frozen Mode: explore plan uses standard build settings."
    },
    {
      "id": "careful-on-go",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "all": [
            {
              "decision": "go-no-go",
              "choice": "go"
            },
            {
              "decision": "setup",
              "choice": "careful"
            }
          ]
        },
        "then": [
          "careful-planning"
        ]
      },
      "reason": "Take the brief into careful planning only after Go.",
      "needs": [
        "setup",
        "go-no-go"
      ]
    },
    {
      "id": "careful-planning",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Hand the brief to the careful planner. Its plan approval controls the build. An already frozen Mode: explore plan uses standard build settings."
    },
    {
      "id": "gap-repair",
      "type": "plan_repair",
      "version": 3,
      "inputs": {
        "on": "gap"
      },
      "reason": "Repair the plan when it has a gap."
    }
  ]
}
```

### handoff: end the session cleanly

Page id: `handoff`

Stop the session cleanly after `after_tickets` tickets (a number, or `by-mode` for the mode's default) so a fresh session continues the run. The example hands off earlier than the template; an earlier handoff is stricter.

Block: `handoff` (version 3). Ratchet class of adding it: `stricter`.

Parameters:

- `after_tickets` (integer or the value "by-mode", required)

Evidence: A `BLOCK-STEP handoff` line and the `HANDOFF` receipt the next session reads.

Example:

```json
{
  "flow": "careful",
  "version": 3,
  "steps": [
    {
      "id": "brainstorm",
      "type": "brainstorm",
      "version": 3,
      "inputs": {
        "type": "by-user",
        "offer": false
      },
      "reason": "Ask the brainstorm questions before the plan is written. Required in careful mode."
    },
    {
      "id": "plan-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "plan",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Cheap read-only helpers look at the code before the plan is written when the mode enables scouts.",
      "needs": [
        "brainstorm"
      ]
    },
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings.",
      "needs": [
        "plan-scouts"
      ]
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review",
          "tester",
          "acceptance-run",
          "acceptance-fixes",
          "feature-review-fixes",
          "plan-repair",
          "handoff",
          "early-handoff"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tester",
      "type": "tester",
      "version": 3,
      "inputs": {},
      "reason": "Have the tester write the acceptance tests from the spec before the first ticket.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build-scouts",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-ask",
          "review-scouts",
          "ticket-review"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate",
        "tester"
      ]
    },
    {
      "id": "acceptance-run",
      "type": "acceptance_run",
      "version": 3,
      "inputs": {
        "on_fail": "acceptance-fixes"
      },
      "reason": "Run the approved acceptance command once every ticket is resolved.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "acceptance-fixes",
      "type": "fix_tickets",
      "version": 3,
      "inputs": {
        "source": "acceptance",
        "max_rounds": 2
      },
      "reason": "A failed acceptance run opens bounded fix tickets and builds them.",
      "needs": [
        "acceptance-run"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "build"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets",
        "acceptance-fixes"
      ]
    },
    {
      "id": "feature-review-fixes",
      "type": "fix_tickets",
      "version": 3,
      "inputs": {
        "source": "feature-review",
        "max_rounds": 2
      },
      "reason": "A failed feature review opens bounded fix tickets and builds them.",
      "needs": [
        "feature-review"
      ]
    },
    {
      "id": "plan-repair",
      "type": "plan_repair",
      "version": 3,
      "inputs": {
        "on": "stuck"
      },
      "reason": "A stuck ticket repairs the plan once, then is built again from the repaired plan."
    },
    {
      "id": "handoff",
      "type": "handoff",
      "version": 3,
      "inputs": {
        "after_tickets": "by-mode"
      },
      "reason": "Hand off after the mode's default number of tickets so a fresh session continues.",
      "needs": [
        "feature-review-fixes"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "build",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Code and web scouts help the first attempt of a ticket when the mode enables them. The mode's settings decide.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke",
        "build-scouts"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-ask",
      "type": "consult",
      "version": 3,
      "inputs": {
        "role": "architect",
        "from": "agent",
        "question": "Does the change hold a design choice the ticket does not settle?"
      },
      "reason": "When the builder raised a question, ask one read-only role and hand the answer to the review.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "review-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "review",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Cheap helpers read the change before the reviewer when the mode enables scouts.",
      "needs": [
        "ticket-ask"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "review-scouts"
      ]
    },
    {
      "id": "early-handoff",
      "type": "handoff",
      "version": 3,
      "inputs": {
        "after_tickets": 2
      },
      "reason": "Hand off after two tickets.",
      "needs": [
        "tickets"
      ]
    }
  ]
}
```

### context: a note for an agent step

Page id: `context`

Any `agent`, `review`, `scout`, `tester` or `consult` step of a version 3 flow may carry an `inputs.context`: a plain text note, at most 2000 characters, from the flow author to that step's agent. The conductor adds it to the prompt after the guide, under the heading `## Context from the flow for this step`. It adds to the guide and cannot change the agent's role, model, access or tools; where it disagrees with the guide, the guide wins. Adding, changing or removing a context is always `looser`, so it needs the user's yes, and the plan lint and the approval show it.

Evidence: The note appears in the step's prompt file under the heading, in `blocks explain`, and as a `carries a context` line in the plan's lint warnings.

Example:

```json
{
  "flow": "careful",
  "version": 3,
  "steps": [
    {
      "id": "brainstorm",
      "type": "brainstorm",
      "version": 3,
      "inputs": {
        "type": "by-user",
        "offer": false
      },
      "reason": "Ask the brainstorm questions before the plan is written. Required in careful mode."
    },
    {
      "id": "plan-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "plan",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Cheap read-only helpers look at the code before the plan is written when the mode enables scouts.",
      "needs": [
        "brainstorm"
      ]
    },
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings.",
      "needs": [
        "plan-scouts"
      ]
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review",
          "tester",
          "acceptance-run",
          "acceptance-fixes",
          "feature-review-fixes",
          "plan-repair",
          "handoff"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tester",
      "type": "tester",
      "version": 3,
      "inputs": {},
      "reason": "Have the tester write the acceptance tests from the spec before the first ticket.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build-scouts",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-ask",
          "review-scouts",
          "ticket-review"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate",
        "tester"
      ]
    },
    {
      "id": "acceptance-run",
      "type": "acceptance_run",
      "version": 3,
      "inputs": {
        "on_fail": "acceptance-fixes"
      },
      "reason": "Run the approved acceptance command once every ticket is resolved.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "acceptance-fixes",
      "type": "fix_tickets",
      "version": 3,
      "inputs": {
        "source": "acceptance",
        "max_rounds": 2
      },
      "reason": "A failed acceptance run opens bounded fix tickets and builds them.",
      "needs": [
        "acceptance-run"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "build"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets",
        "acceptance-fixes"
      ]
    },
    {
      "id": "feature-review-fixes",
      "type": "fix_tickets",
      "version": 3,
      "inputs": {
        "source": "feature-review",
        "max_rounds": 2
      },
      "reason": "A failed feature review opens bounded fix tickets and builds them.",
      "needs": [
        "feature-review"
      ]
    },
    {
      "id": "plan-repair",
      "type": "plan_repair",
      "version": 3,
      "inputs": {
        "on": "stuck"
      },
      "reason": "A stuck ticket repairs the plan once, then is built again from the repaired plan."
    },
    {
      "id": "handoff",
      "type": "handoff",
      "version": 3,
      "inputs": {
        "after_tickets": "by-mode"
      },
      "reason": "Hand off after the mode's default number of tickets so a fresh session continues.",
      "needs": [
        "feature-review-fixes"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "build",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Code and web scouts help the first attempt of a ticket when the mode enables them. The mode's settings decide.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace",
        "context": "This repo targets Python 3.9: keep new code free of newer syntax."
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke",
        "build-scouts"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-ask",
      "type": "consult",
      "version": 3,
      "inputs": {
        "role": "architect",
        "from": "agent",
        "question": "Does the change hold a design choice the ticket does not settle?"
      },
      "reason": "When the builder raised a question, ask one read-only role and hand the answer to the review.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "review-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "review",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Cheap helpers read the change before the reviewer when the mode enables scouts.",
      "needs": [
        "ticket-ask"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "review-scouts"
      ]
    }
  ]
}
```

## Recipes for a version 3 flow

Whole version 3 examples to copy and adjust.

### A tester after the first ticket

Page id: `recipe-tester-after-first-ticket`

Let the first ticket be built before the tester writes the acceptance tests, for a plan whose first ticket makes the tests possible. Only `after_ticket` changes, so the ratchet counts it as scope.

Evidence: A `BLOCK-STEP tester` line after ticket 01 resolves.

Example:

```json
{
  "flow": "careful",
  "version": 3,
  "steps": [
    {
      "id": "brainstorm",
      "type": "brainstorm",
      "version": 3,
      "inputs": {
        "type": "by-user",
        "offer": false
      },
      "reason": "Ask the brainstorm questions before the plan is written. Required in careful mode."
    },
    {
      "id": "plan-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "plan",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Cheap read-only helpers look at the code before the plan is written when the mode enables scouts.",
      "needs": [
        "brainstorm"
      ]
    },
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings.",
      "needs": [
        "plan-scouts"
      ]
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review",
          "tester",
          "acceptance-run",
          "acceptance-fixes",
          "feature-review-fixes",
          "plan-repair",
          "handoff"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tester",
      "type": "tester",
      "version": 3,
      "inputs": {
        "after_ticket": "01"
      },
      "reason": "Have the tester write the acceptance tests from the spec before the first ticket.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build-scouts",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-ask",
          "review-scouts",
          "ticket-review"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate",
        "tester"
      ]
    },
    {
      "id": "acceptance-run",
      "type": "acceptance_run",
      "version": 3,
      "inputs": {
        "on_fail": "acceptance-fixes"
      },
      "reason": "Run the approved acceptance command once every ticket is resolved.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "acceptance-fixes",
      "type": "fix_tickets",
      "version": 3,
      "inputs": {
        "source": "acceptance",
        "max_rounds": 2
      },
      "reason": "A failed acceptance run opens bounded fix tickets and builds them.",
      "needs": [
        "acceptance-run"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "build"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets",
        "acceptance-fixes"
      ]
    },
    {
      "id": "feature-review-fixes",
      "type": "fix_tickets",
      "version": 3,
      "inputs": {
        "source": "feature-review",
        "max_rounds": 2
      },
      "reason": "A failed feature review opens bounded fix tickets and builds them.",
      "needs": [
        "feature-review"
      ]
    },
    {
      "id": "plan-repair",
      "type": "plan_repair",
      "version": 3,
      "inputs": {
        "on": "stuck"
      },
      "reason": "A stuck ticket repairs the plan once, then is built again from the repaired plan."
    },
    {
      "id": "handoff",
      "type": "handoff",
      "version": 3,
      "inputs": {
        "after_tickets": "by-mode"
      },
      "reason": "Hand off after the mode's default number of tickets so a fresh session continues.",
      "needs": [
        "feature-review-fixes"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "build",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Code and web scouts help the first attempt of a ticket when the mode enables them. The mode's settings decide.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke",
        "build-scouts"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-ask",
      "type": "consult",
      "version": 3,
      "inputs": {
        "role": "architect",
        "from": "agent",
        "question": "Does the change hold a design choice the ticket does not settle?"
      },
      "reason": "When the builder raised a question, ask one read-only role and hand the answer to the review.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "review-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "review",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Cheap helpers read the change before the reviewer when the mode enables scouts.",
      "needs": [
        "ticket-ask"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "review-scouts"
      ]
    }
  ]
}
```

### A consult before the review

Page id: `recipe-consult-before-review`

Ask the architect a design question after the test-first check and before the review, whatever the builder raised; the answer goes to the reviewer.

Evidence: A `BLOCK-STEP design-consult` line and the architect's answer in the review prompt.

Example:

```json
{
  "flow": "careful",
  "version": 3,
  "steps": [
    {
      "id": "brainstorm",
      "type": "brainstorm",
      "version": 3,
      "inputs": {
        "type": "by-user",
        "offer": false
      },
      "reason": "Ask the brainstorm questions before the plan is written. Required in careful mode."
    },
    {
      "id": "plan-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "plan",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Cheap read-only helpers look at the code before the plan is written when the mode enables scouts.",
      "needs": [
        "brainstorm"
      ]
    },
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings.",
      "needs": [
        "plan-scouts"
      ]
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review",
          "tester",
          "acceptance-run",
          "acceptance-fixes",
          "feature-review-fixes",
          "plan-repair",
          "handoff"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tester",
      "type": "tester",
      "version": 3,
      "inputs": {},
      "reason": "Have the tester write the acceptance tests from the spec before the first ticket.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build-scouts",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-ask",
          "review-scouts",
          "ticket-review",
          "design-consult"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate",
        "tester"
      ]
    },
    {
      "id": "acceptance-run",
      "type": "acceptance_run",
      "version": 3,
      "inputs": {
        "on_fail": "acceptance-fixes"
      },
      "reason": "Run the approved acceptance command once every ticket is resolved.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "acceptance-fixes",
      "type": "fix_tickets",
      "version": 3,
      "inputs": {
        "source": "acceptance",
        "max_rounds": 2
      },
      "reason": "A failed acceptance run opens bounded fix tickets and builds them.",
      "needs": [
        "acceptance-run"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "build"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets",
        "acceptance-fixes"
      ]
    },
    {
      "id": "feature-review-fixes",
      "type": "fix_tickets",
      "version": 3,
      "inputs": {
        "source": "feature-review",
        "max_rounds": 2
      },
      "reason": "A failed feature review opens bounded fix tickets and builds them.",
      "needs": [
        "feature-review"
      ]
    },
    {
      "id": "plan-repair",
      "type": "plan_repair",
      "version": 3,
      "inputs": {
        "on": "stuck"
      },
      "reason": "A stuck ticket repairs the plan once, then is built again from the repaired plan."
    },
    {
      "id": "handoff",
      "type": "handoff",
      "version": 3,
      "inputs": {
        "after_tickets": "by-mode"
      },
      "reason": "Hand off after the mode's default number of tickets so a fresh session continues.",
      "needs": [
        "feature-review-fixes"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "build",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Code and web scouts help the first attempt of a ticket when the mode enables them. The mode's settings decide.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke",
        "build-scouts"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-ask",
      "type": "consult",
      "version": 3,
      "inputs": {
        "role": "architect",
        "from": "agent",
        "question": "Does the change hold a design choice the ticket does not settle?"
      },
      "reason": "When the builder raised a question, ask one read-only role and hand the answer to the review.",
      "needs": [
        "design-consult"
      ]
    },
    {
      "id": "review-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "review",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Cheap helpers read the change before the reviewer when the mode enables scouts.",
      "needs": [
        "ticket-ask"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "review-scouts"
      ]
    },
    {
      "id": "design-consult",
      "type": "consult",
      "version": 3,
      "inputs": {
        "role": "architect",
        "question": "Does the change hold a design choice the ticket does not settle?",
        "from": "agent"
      },
      "reason": "Ask the architect before the review starts.",
      "needs": [
        "test-first"
      ]
    }
  ]
}
```

### The acceptance run as an explicit block

Page id: `recipe-acceptance-run`

Every version 3 template names the acceptance run and its fix tickets as blocks: `acceptance-run` runs the approved command once all tickets are resolved, and `acceptance-fixes` builds the fixes. Keep both; a flow without them is forbidden.

Evidence: A `BLOCK-STEP acceptance-run` line, then `acceptance-fixes` rounds while it fails.

Example:

```json
{
  "flow": "careful",
  "version": 3,
  "steps": [
    {
      "id": "brainstorm",
      "type": "brainstorm",
      "version": 3,
      "inputs": {
        "type": "by-user",
        "offer": false
      },
      "reason": "Ask the brainstorm questions before the plan is written. Required in careful mode."
    },
    {
      "id": "plan-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "plan",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Cheap read-only helpers look at the code before the plan is written when the mode enables scouts.",
      "needs": [
        "brainstorm"
      ]
    },
    {
      "id": "plan",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "feature-planner",
        "guide": "plan",
        "access": "workspace"
      },
      "reason": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings.",
      "needs": [
        "plan-scouts"
      ]
    },
    {
      "id": "plan-review",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "plan-reviewer",
        "guide": "plan-review",
        "access": "read"
      },
      "reason": "Review the draft plan independently.",
      "needs": [
        "plan"
      ]
    },
    {
      "id": "plan-approval",
      "type": "ask_human",
      "version": 1,
      "inputs": {
        "question": "Build the reviewed plan?",
        "options": [
          {
            "id": "approve",
            "label": "Build the plan"
          },
          {
            "id": "revise",
            "label": "Revise the plan"
          }
        ]
      },
      "reason": "The guided workflow waits for approval unless the session is unattended.",
      "needs": [
        "plan-review"
      ]
    },
    {
      "id": "build-approved",
      "type": "when",
      "version": 1,
      "inputs": {
        "condition": {
          "decision": "plan-approval",
          "choice": "approve"
        },
        "then": [
          "base-gate",
          "tickets",
          "feature-review",
          "tester",
          "acceptance-run",
          "acceptance-fixes",
          "feature-review-fixes",
          "plan-repair",
          "handoff"
        ]
      },
      "reason": "Start the build of the approved plan. Already frozen plans enter at the build stage.",
      "needs": [
        "plan-approval"
      ]
    },
    {
      "id": "base-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Run the approved full gate once before the tester or first ticket. A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."
    },
    {
      "id": "tester",
      "type": "tester",
      "version": 3,
      "inputs": {},
      "reason": "Have the tester write the acceptance tests from the spec before the first ticket.",
      "needs": [
        "base-gate"
      ]
    },
    {
      "id": "tickets",
      "type": "for_each_ticket",
      "version": 1,
      "inputs": {
        "lanes": "auto",
        "max_lanes": 2,
        "steps": [
          "smoke",
          "build-scouts",
          "build",
          "ticket-gate",
          "floor-guard",
          "footprint",
          "done-when",
          "ticket-acceptance",
          "test-first",
          "ticket-ask",
          "review-scouts",
          "ticket-review"
        ]
      },
      "reason": "Build ready tickets and hand off after 3 tickets by default for a person. Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. An approved lane setting or FLOW_LANES can override the default. Dispatch a tester before the build when the plan names an Acceptance command and tests are due. Run the approved final Acceptance command when present. The approved Gate line can change cadence. Gate: off unsafe keeps the floor guard and footprint and calls for immediate review.",
      "needs": [
        "base-gate",
        "tester"
      ]
    },
    {
      "id": "acceptance-run",
      "type": "acceptance_run",
      "version": 3,
      "inputs": {
        "on_fail": "acceptance-fixes"
      },
      "reason": "Run the approved acceptance command once every ticket is resolved.",
      "needs": [
        "tickets"
      ]
    },
    {
      "id": "acceptance-fixes",
      "type": "fix_tickets",
      "version": 3,
      "inputs": {
        "source": "acceptance",
        "max_rounds": 2
      },
      "reason": "A failed acceptance run opens bounded fix tickets and builds them.",
      "needs": [
        "acceptance-run"
      ]
    },
    {
      "id": "feature-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 1,
        "rounds": 3,
        "scope": "feature",
        "on_fail": "build"
      },
      "reason": "Review the completed round when it contains deferred or already reviewed tickets. On failure the conductor opens a fix ticket and schedules it before reviewing again.",
      "needs": [
        "tickets",
        "acceptance-fixes"
      ]
    },
    {
      "id": "feature-review-fixes",
      "type": "fix_tickets",
      "version": 3,
      "inputs": {
        "source": "feature-review",
        "max_rounds": 2
      },
      "reason": "A failed feature review opens bounded fix tickets and builds them.",
      "needs": [
        "feature-review"
      ]
    },
    {
      "id": "plan-repair",
      "type": "plan_repair",
      "version": 3,
      "inputs": {
        "on": "stuck"
      },
      "reason": "A stuck ticket repairs the plan once, then is built again from the repaired plan."
    },
    {
      "id": "handoff",
      "type": "handoff",
      "version": 3,
      "inputs": {
        "after_tickets": "by-mode"
      },
      "reason": "Hand off after the mode's default number of tickets so a fresh session continues.",
      "needs": [
        "feature-review-fixes"
      ]
    },
    {
      "id": "smoke",
      "type": "command",
      "version": 1,
      "inputs": {
        "name": "Smoke",
        "timeout_seconds": 1800
      },
      "reason": "Run the plan's smoke check before work when configured. A failure stops the build handoff."
    },
    {
      "id": "build-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "build",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Code and web scouts help the first attempt of a ticket when the mode enables them. The mode's settings decide.",
      "needs": [
        "smoke"
      ]
    },
    {
      "id": "build",
      "type": "agent",
      "version": 1,
      "inputs": {
        "role": "ticket-builder",
        "guide": "build",
        "access": "workspace"
      },
      "reason": "Implement and commit the approved ticket. Code and web scouts can help eligible first attempts when enabled.",
      "needs": [
        "smoke",
        "build-scouts"
      ]
    },
    {
      "id": "ticket-gate",
      "type": "gate",
      "version": 1,
      "inputs": {
        "commands": [
          "Build",
          "Test",
          "Lint"
        ],
        "cadence": "each"
      },
      "reason": "Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks.",
      "needs": [
        "build"
      ]
    },
    {
      "id": "floor-guard",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "floor-guard"
      },
      "reason": "Protect the approved plan, tests and verification settings.",
      "needs": [
        "ticket-gate"
      ]
    },
    {
      "id": "footprint",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "footprint"
      },
      "reason": "Check the diff against approved Touches paths when present.",
      "needs": [
        "floor-guard"
      ]
    },
    {
      "id": "done-when",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "done-when"
      },
      "reason": "Run the ticket's declared checks when present.",
      "needs": [
        "footprint"
      ]
    },
    {
      "id": "ticket-acceptance",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "ticket-acceptance"
      },
      "reason": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
      "needs": [
        "done-when"
      ]
    },
    {
      "id": "test-first",
      "type": "run_check",
      "version": 1,
      "inputs": {
        "check_id": "test-first"
      },
      "reason": "When required by the ticket, prove the test failed before the fix.",
      "needs": [
        "ticket-acceptance"
      ]
    },
    {
      "id": "ticket-ask",
      "type": "consult",
      "version": 3,
      "inputs": {
        "role": "architect",
        "from": "agent",
        "question": "Does the change hold a design choice the ticket does not settle?"
      },
      "reason": "When the builder raised a question, ask one read-only role and hand the answer to the review.",
      "needs": [
        "test-first"
      ]
    },
    {
      "id": "review-scouts",
      "type": "scout",
      "version": 3,
      "inputs": {
        "phase": "review",
        "limit": 2,
        "enabled": "by-mode"
      },
      "reason": "Cheap helpers read the change before the reviewer when the mode enables scouts.",
      "needs": [
        "ticket-ask"
      ]
    },
    {
      "id": "ticket-review",
      "type": "review",
      "version": 1,
      "inputs": {
        "reviewers": 2,
        "rounds": "by-level",
        "scope": "ticket",
        "on_fail": "build"
      },
      "reason": "Review the checked change. Review: full uses sequential specification and quality passes. Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. A lane uses one reviewer for an ordinary leveled ticket.",
      "needs": [
        "review-scouts"
      ]
    }
  ]
}
```
