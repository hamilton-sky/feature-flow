# Managed delivery in Skywrights

[Quick start](../README.md#quick-start) · [Routing](routing.md) · [CI commands](ci.md) · [Retro](retro.md)

A delivery can span several jobs. Each call to `skywrights run` can record another attempt under the same delivery ID. The approved scope, original Git baseline and recorded checks connect those attempts. A job can finish successfully because it reached an expected pause. A product decision still requires evidence for the exact commit.

## Who does what?

| Component | Responsibility |
| --- | --- |
| Operator or CI controller | Supplies trusted inputs, restores the exact checkout and private state, obtains decisions, records process exits and controls GitHub access. |
| Skywrights CLI | Routes the request, checks approval, starts or resumes the driver and records a decision with evidence and next action. |
| Conductor and launcher | The conductor selects work and applies checks. The launcher starts the assigned planner, tester, builder, reviewer or adviser. |
| Project repository | Supplies runnable commands, tests and acceptance criteria. Independent CI verifies the submitted commit in a new checkout. |
| Publisher and maintainer | A trusted job checks the receipt. A separate Git operation can push the reviewed commit. The maintainer reviews the draft and decides whether to merge. |

## The 17 phases

These numbers describe responsibilities. Some repeat within one delivery. A handoff can happen before the final review, and reporting also runs after a stop.

```mermaid
flowchart TD
    A["1 Intake"] --> B["2 Preflight and recovery"]
    B -->|new request| C["3 Route"]
    C --> D{"4 Work path"}
    D -->|Quick| Q["Scoped edit and project checks"]
    D -->|Explore| X["Discovery or clarification"]
    D -->|Fix, Small, Feature or Careful| E["5 Prepare or validate plan"]
    E --> F{"6 Exact approval?"}
    F -->|needs a decision| N
    F -->|approved| G["7 Prepare verification"]
    G --> H["8 Schedule next work"]
    H --> I["9 Build and commit"]
    I --> J["10 Verify ticket"]
    J -->|repair allowed| I
    J -->|checks satisfied| K["11 Review when due"]
    K -->|changes requested| I
    K -->|more work| H
    K -->|ready| L["12 Verify and review whole delivery"]
    H -->|time or ticket limit| M["13 Save handoff"]
    B -->|validated resume| H
    Q --> N["14 Decide outcome"]
    X --> N
    L --> N
    M --> N
    N --> O["15 Persist decision and evidence"]
    O --> P["16 Export Retro and JSON"]
    P -->|decision or handoff resolved| B
    P -->|eligible success| R["17 Verify receipt and optionally open draft"]
    P -->|blocked| S["Inspect findings and next action"]
```

### Start and approve

1. **Intake.** Supply exactly one of `--task`, `--ticket`, `--plan` or `--resume`. Use a stable feature name, a trusted clean worktree and a working branch. Record the starting commit.
2. **Preflight and recovery.** Acquire exclusive access. Check launcher and project prerequisites. On resume, restore the history, state, policy and pending assignments together. Run `skywrights doctor FEATURE --portable` first.
3. **Route.** `--route auto` uses the assessment, risk and scope. A supplied plan carries its own mode. A restored delivery keeps its approved policy. A preview does not launch agents.
4. **Work path.** Quick edits the allowed files directly and checks the resulting revision. Explore seeks a decision. Fix requires a diagnosed cause and a test-first ticket. Small, Feature and Careful vary planning, gates and review depth. See [mode defaults](modes.md).
5. **Plan.** A new task can produce a private draft with a spec, ticket dependencies and commands. Feature and Careful require a separate plan review. A supplied plan must already be committed. Check that each declared requirement maps to an observable acceptance criterion.
6. **Approval.** Inspect the exact baseline, digest, scope, commands, launcher, model assignments and limits. CI stops for a decision. Repeat the original request with the reviewed digest. New open tickets require a [linked amendment](ci.md#approve-additional-tickets). A changed requirement or acceptance contract needs a new review.

### Execute and recover

7. **Prepare verification.** Establish a healthy base when required. For new executable acceptance criteria, a tester establishes the expected product failures and verifies existing behavior. Missing dependencies or a timeout cannot establish a failing product test.
8. **Schedule.** Select eligible work from the ticket graph. Check roles, commitment to the plan and review cadence. Managed CI uses one lane. An external assignment stays pending until its matching reply arrives.
9. **Build.** The builder commits the ticket changes. A test-first ticket gets two builder calls: a red call that commits only the failing test, which the engine runs once in place and records, then the fix call.
10. **Verify.** Apply the due project gates, ticket checks, changed-path and test-integrity checks. CI requires positive test evidence. Empty, skipped or contradictory results can block the delivery even when a command exits zero.
11. **Review.** Run the reviews the mode asks for: a pair per story (or per checkpoint) in `careful`, one per story and one of the whole delivery in `feature`, one at the end in `fix` and `small`. Preserve findings through retries. Incomplete paired replies require recovery of the original pair. An unresolved negative review cannot be cleared by a new passing reply alone.
12. **Whole delivery.** Reconcile all approved tickets from the original baseline, including additions. Check final verification, configured acceptance and the whole-delivery review on the submitted revision. A resolved ticket list alone cannot establish completion.
13. **Pause and recovery.** Time and ticket limits can return 14 or 15. Save the exact Git history and private checkpoint. A fresh runner resumes the same delivery and advances the attempt. Inspect other stops individually using the [exit-code table](ci.md#exit-codes).

### Decide, report and publish

14. **Decision.** Read the producer exit, JSON status, outcome, revision and next action together. A planned success needs exit 0, completed status, feature acceptance and delivery acceptance. Quick reports scoped success only. A successful preview does no delivery work.
15. **Persistence.** Record the decision and attempt history in the private delivery record. A stale, incomplete or inconsistent receipt blocks publication. Keep the original stdout and exit outside the checkout.
16. **Reports.** Inspect [Retro and per-attempt exports](retro.md#per-attempt-reports) after each saved decision, including pauses. Record reporting failures separately. The retrospective can describe a failed attempt successfully.
17. **Publication.** Use [publish](ci.md#verify-and-optionally-open-a-draft) with independent expected inputs, the original producer JSON and exit. A trusted controller can push a verified revision and require project CI. With `--draft`, Skywrights checks the remote head and base, then creates or reuses a matching draft. Promotion, merge and deployment remain separate decisions.

## GitHub Actions example

The [ai-teammate controller](https://github.com/hamilton-sky/ai-teammate) owns the GitHub jobs. Its general workflow invokes the Claude skill, pushes a branch and can mark a PR ready. The separate [Baatra pilot](https://github.com/hamilton-sky/ai-teammate/tree/main/pilot) exercises the managed CLI across manual dispatches. It keeps checkpoints encrypted, gates publication on independent Baatra CI and stops at a draft. The pilot is specific to its approved baseline and task.

The workflow can check evidence consistency. Humans still need to judge whether the tests cover the actual product behavior and whether the public diff is safe to share. See [limits](limits.md).
