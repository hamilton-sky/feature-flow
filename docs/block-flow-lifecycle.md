# How a feature moves through Block Flow

Read the solid arrows as execution paths. The dotted arrows lead to saved evidence or an operator view. A mode determines when checks and reviews occur. The same conductor handles an approved block template and a plan using the built-in defaults.

```mermaid
flowchart TD
    intent["User describes the outcome"] --> mode{"Use requested or suggested mode"}
    mode -->|"fix, small, feature, careful"| plan["Draft the plan and tickets"]
    mode -->|explore| explore{"Brainstorm and decide"}
    explore -->|Stop| stop["Record the decision and finish exploration"]
    explore -->|Go| plan
    plan --> configure["Set feature defaults, ticket specialties, checks and acceptance criteria"]
    configure --> approval{"Review and approve the plan"}
    approval -->|Revise| plan
    approval -->|Approve| start["Start conductor and pin approved selections"]
    start --> template{"Plan contains flow.json?"}
    template -->|Yes| admit{"Template and named checks admissible?"}
    admit -->|No| revise["Stop before dispatch and correct the plan"]
    revise --> plan
    admit -->|Yes| tests
    template -->|No| tests{"Independent acceptance tests due?"}
    tests -->|Yes| tester["Tester writes tests from the approved spec"]
    tester --> proof{"Conductor verifies the tester's work"}
    proof -->|Rework| tester
    proof -->|Accepted| schedule
    tests -->|No| schedule["Schedule ready tickets in serial, batches or lanes"]
    schedule --> build["Builder implements the ticket"]
    build --> gate{"Ticket verification and scheduled checks"}
    gate -->|Rework| build
    gate -->|Passed| policy{"Review due under mode and risk?"}
    policy -->|Now| review["Independent reviewer checks spec or quality"]
    review -->|Rework| build
    review -->|Pass| join
    policy -->|Deferred| join["Advance or merge the ticket"]
    join -->|More tickets| schedule
    join -->|Checkpoint or end| finish{"Configured checkpoint, feature review and acceptance"}
    finish -->|Fix or reopen| schedule
    finish -->|Checkpoint passed, work remains| schedule
    finish -->|All obligations satisfied| done["Done with reasons and evidence"]

    build -->|Question| advice["Consult architect, designer, PO, tester or reviewer"]
    review -->|Question| advice
    advice -->|Within approved scope| back["Resume the requesting builder or reviewer"]
    advice -->|User decision required| human["User answers the affected question"]
    human --> back
    back -->|Build request| build
    back -->|Review request| review
    schedule -->|Additional in-scope check needed| repair["Review and adopt an additive plan repair"]
    repair --> schedule

    gate -.-> evidence["Saved progress, specialty handoffs, check results and decisions"]
    advice -.-> evidence
    done -.-> evidence
    evidence -.-> views["Build page, CLI, read-only MCP and evidence replay"]
```

Review cadence follows the approved mode and ticket risk. A failed verification can return work to the builder. Exhausted retry budgets, an unresolved user decision, or an integrity failure can stop the run for operator action. A mid-run block repair can add a named check whose command the plan already approved. [Modes](modes.md) · [Block flow guide](block-flow.md)

## Routes, decisions and changes in a run

A run with a version 2 flow records, beside its check attempts, each route it took (the step, the boundary, the ticket, what was selected and by whom: the script, a fresh role, the user, the default or the limit), each change proposed to the flow (its class, digest and outcome: adopted, approved, pending, refused or discarded) and the decisions waiting for an answer. `feature-flow blocks progress` adds `routes`, `changes`, `pending` and `current_step`, and `blocks replay` interleaves routes and changes with check attempts by sequence. `feature-flow report` and the evaluation summarize them. The Build tab's Flow section shows the same record, with a waiting change's digest and the commands to approve or discard it. A run whose flow is version 1, or has none, shows none of this. See [routing a run and changing it](block-flow.md#route-a-run).

## BLOCK-STEP in the log

When a version 3 flow is approved for the run, the conductor writes `BLOCK-STEP <id>` to the run log at the moment a step acts: where the tester was handed out, where the acceptance run ran, where a consult or scout was dispatched. The id is the step's id in the document, so a flow that moves a step shows the new order in the log. A step that does nothing (a plan with no Acceptance command, a run with no `tester` step) logs nothing, and a run without `flow.json` or with a version 1 or 2 flow writes no `BLOCK-STEP` line. See [version 3](block-flow.md#version-3-the-flow-is-the-program).

## Choosing a specialist

A role owns an action. Its specialty adds focus topics to the prompt while the role keeps its existing tools, write access and decision authority. For example, a sign-in change could use these feature defaults in `commands.md`:

```markdown
Tester default: accessibility
Architect default: backend
```

The sign-in ticket could select:

```markdown
Builder: frontend
Reviewer: security
```

The feature acceptance tester gets the spec and the accessibility focus. The builder implements the UI. An independent reviewer examines authorization and sensitive data handling. If the builder needs advice on service boundaries, it can consult the backend architect. The PO can clarify the intended outcome and escalate a change in product scope to the user.

A ticket field takes priority over its role's feature default. An omitted field inherits. An explicit `none` clears the specialty for that role on that ticket. Ticket-level tester selections apply to testing advice on that ticket. The feature-wide acceptance tester uses the feature default. The Plan page lets an operator select these profiles before approving the plan.

Use `feature-flow blocks profiles` to list the built-in role and profile combinations. To add a project-specific specialty for a feature, commit `plans/<feature>/specialties.json` alongside its plan. For example:

```json
{
  "profiles": [
    {
      "role": "reviewer",
      "profile": "payments",
      "focus": ["Transaction consistency", "Duplicate charge prevention"]
    }
  ]
}
```

Select it with `Reviewer: payments`. Inspect the available profiles for that plan with `feature-flow blocks profiles <feature>` or the read-only MCP tool `blocks_profiles`. The catalog describes the plan being authored. During execution, the conductor uses the approved revision.

Use `feature-flow blocks progress <feature>` or open the Build tab to see the specialty actually handed out, its source, the prompt digest and the judged outcome when recorded. A requested prompt alone proves dispatch. The conductor records a verdict, verification result or consultation reference separately when it judges the work. [Consultations and MCP](block-integrations.md)
