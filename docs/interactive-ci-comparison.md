# Comparing the interactive and CI branch with 0.69.0

The comparison uses [main at c15b28e](https://github.com/hamilton-sky/feature-flow/tree/c15b28e) and [branch code at a39915a](https://github.com/hamilton-sky/feature-flow/tree/a39915a). Both versions route work and use project checks. The biggest changes are who answers questions, what an approval covers, and what evidence the next run can reuse.

This page compares two historical revisions. See [managed delivery](managed-delivery.md) for the current architecture and [CI](ci.md) for the supported approval, recovery and publication procedure.

## How a request starts

```mermaid
flowchart TB
    subgraph Main["Main · 0.69.0"]
        M[Task or plan] --> MR[Route or load plan]
        MR --> MQ[Quick edit]
        MR --> MP[Planned change]
        MP --> MD[Return digest to caller]
        MD --> MC[Caller resubmits with approval]
        MC --> MG[Execute project checks]
        MQ --> MG
        MG --> MS[Latest outcome]
    end
    subgraph Branch["Branch · same router in both environments"]
        B[Task or plan] --> BM{Who decides?}
        BM -->|Terminal| BI[Ask on the terminal]
        BM -->|CI| BC[Use supplied decisions or pause]
        BI --> BR[Route or load plan]
        BC --> BR
        BR --> BQ[Quick edit within scope]
        BR --> BP[Check declared requirements and plan]
        BP --> BA[Approve plan, commands and Git revision]
        BA --> BG[Run checks and verify evidence]
        BQ --> BG
        BG --> BS[Outcome, attempt history and next action]
    end
```

The terminal prompts only when a decision is needed. Redirected input cannot silently approve. Both interfaces keep stdout machine-readable. Discovery can still pause for a decision, and a quick edit does not need a full plan. On a new task the engine checks the configured launcher and simple command names before agents start. Optional project probes run from a trusted checkout. A command supplied by a draft waits for approval.

## How a planned run earns acceptance

```mermaid
flowchart TD
    Source[Declared project requirements] --> Spec[Same IDs and behavior in spec]
    Spec --> Named[IDs in named acceptance checks]
    Named --> Probe{Initial evidence for new tests}
    Probe -->|Setup failure, timeout or conflicting results| Harness[Return to tester with private diagnostics]
    Harness -->|Bounded retry| Probe
    Harness -->|Budget spent| Stop[Blocked with recovery advice]
    Probe -->|Expected product failures| Build[Implement and run project checks]
    Build --> Accept{Acceptance at current commit}
    Accept -->|Failed| Fix[Bounded repair]
    Accept -->|Passed| Review{Feature review}
    Review -->|Changes needed| Fix
    Fix -->|Changed commit| Build
    Fix -->|Budget spent| Stop
    Review -->|Approved and final checks pass| Done[Completed]
```

The diagram illustrates a planned run with new acceptance tests and feature review enabled. A project can supply existing tests. When it does, verify the starter independently if the tests need to demonstrate missing behavior. Marking every ticket resolved cannot substitute for final acceptance.

| Decision | Main | Branch |
|---|---|---|
| Interactive questions | Return control to caller during planning | Answer in a terminal, or pause |
| CI | `--non-interactive` | `--ci`, with legacy alias supported |
| Approval | Plan, layout and effective commands | Also includes the Git commit. A new revision needs review |
| Scope after consultation | New assessment can replace earlier facts | Keep established files and the higher assessed risk |
| Evidence | Named acceptance IDs and legacy output | Also structured counts, product failure classification and contradiction checks |
| Reuse | Clean commit and gate configuration | Also checks ignored local inputs within [bounded limits](performance.md) |
| Recovery | Last attempt can hide prior failures | Keep sanitized attempts, distinguish resolved from accepted and point to private evidence |

## Adopting the branch

1. Keep existing commands. Add [project probes and explicit requirements](commands-and-settings.md#check-the-runner-and-map-requirements) where they are useful.
2. Use the [language-independent contract](verification-contract.md) for custom runners. Keep [PyRepnix or RepNix](repository-checks.md) under project control.
3. Pin the reviewed revision in CI and require both exit zero and a completed result. Export only the [sanitized retrospective](retro.md). A successful preview is not a delivery.

The engine cannot infer whether a test actually enforces a story just by matching its ID. Use an independent product check for important requirements. An environment probe checks the environment where it runs. A sandbox can have different permissions.
