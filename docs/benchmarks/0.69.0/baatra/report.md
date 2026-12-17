# Feature Flow 0.69.0 production readiness

**No-go for unattended production CI.** Keep a human review step for a pilot. The first run of each entry path required intervention. The engine stopped on unresolved work. It did not falsely report a successful delivery.

[Download the full report, linked evidence and generated source](readiness.zip). Extract the archive and open `report.md` to follow the evidence links.

## Independent final retest

A fresh archive of ba4988a passed install, production build, typecheck, 11/11 unit tests, 8/8 generated acceptance criteria and 1/1 data-only city check. Independent Chromium checks passed 5/8. The same six-column table broke desktop, mobile and JavaScript-disabled cases. The generated tests checked fewer details than the source story. The local source snapshot is the blocked engine output, for inspection only.

## What was tested

The published CLI ran locally on macOS with Codex and gpt-6.2-sol. Feature Flow source 5aa4804 passed 49 focused tests. The benchmark used Baatra stories 2.1 and 2.2 from c21453c, a Next.js starter, Hebrew RTL, local business fixtures and loopback HTTP. It excluded Supabase, deployment, live users and the remaining epics. This was a single-lane local benchmark. The live run did not exercise other operating systems or a hosted CI runner.

## What happened

1. **Task without plan.** Auto chose feature and consulted the architect about Friday closing hours. After four agent calls the planner asked for an acceptance command. A retry asked for named acceptance criteria. Changing the brief was blocked while a draft existed. I restored the original brief, configured the Node runner and IDs in the disposable project and reused the selected route. First stop · Second stop
2. **Generated draft.** The reviewer rejected the draft. The retrospective omitted the reasons. A Sol agent recovered eight findings from local launcher history, including missing aggregate test reporting, a missing test clock contract and a sandbox restriction. No rejected draft was approved.
3. **Supplied plan.** A separate Sol agent produced a two-ticket plan with a plan-specific aggregate runner. I reviewed and approved this separate local benchmark plan. The tester reported eight failures. Independent replay showed all eight were HTTP 500s. Ticket 01 stopped after two tries. The retro reported zero gate failures. The ticket revealed the worker could not bind Node IPC or loopback. The same five tests passed on the host before and after switching from tsx --test to node --import tsx --test. Resume repeated the stop. A Sol agent intervened outside the driver.
4. **Independent control.** A separate Sol implementation passed its build and five tests. The browser suite found missing component-level RTL required by FR30 in five of eight cases. The data-only city check passed. An initial Playwright URL type error was corrected without changing assertions. Control evidence
5. **Deterministic CLI checks.** Scripted agents exercised quick execution, risk escalation, invalid inputs, bounded repair, resume and approval changes. Draft and effective command edits invalidated approval. A committed edit to the planned target did not. Approval covers draft and commands, so pin CI to the reviewed revision. A successful direct resume hid earlier failed checks and agent effort. Case report

## Recovery and independent verification

- Original replay reproduced eight HTTP 500 failures. The starter declared CommonJS while the app used ESM. The generated tester treated every HTTP assertion as a product failure. The engine accepted the summary. This shows the risk of trusting self-reported failure IDs without an independent readiness check.
- Switching to ESM and webpack got ticket 01 through its HTTP tests. The engine blocked mid-run config edits under the floor guard. I preserved the stop. The fixed-clock results suite still timed out on webpack.
- **Manual recovery** in another copy used ESM, Node with the tsx loader, and the original Turbopack dev server. Sol finished ticket 02 outside the driver and changed a Hebrew mode label after browser feedback. Seven unit tests, typecheck, production build, 8/8 original acceptance IDs, 8/8 browser cases and the data-only city test passed. This proves feasibility with intervention.
- **Clean rerun** used a fresh starter with ESM, Node loader, webpack, only the plan-local commands, explicit component RTL, clock and environment guidance. I approved the revised local plan separately. The native Sol tester wrote new acceptance tests. An independent replay confirmed two missing homepage behaviors and six missing-route 404s, with a passing build and no harness errors. Both supplied runs used medium reasoning for the Codex launcher.

## Clean run outcome

**Blocked, exit 12 at ba4988a.** The [native retrospective](evidence/retro-clean.md) reports 38m 28s, five builds, five resolved tickets including three repair tickets, four reviews, seven catches, zero gate or guard failures and no recommendations. “Resolved” is a ticket count. The final reviewer still marked story 2.2 unmet. The top-level run JSON showed zero agent calls despite the driver's work, so it does not measure total agent effort.

The run log records the initial acceptance pass at 15269a6. Review led to fixes for duplicate filters, call labels, Friday cutoff, missing phones and bracketed filters. The [last review](evidence/final-review.txt) stopped on three approved fixtures without neighborhoods or hours. Those gaps were in the starter. The review correctly detected them but only after the repair budget was spent. No false completion was observed. The acceptance audit found that the final completion check is revision-aware, but another review may start before repaired code is retested against the whole acceptance suite.

The first independent clean browser run passed 5/8. Economic mode had six columns. Story 2.2 requires Business, Category, Status, Location and Action. The supplied plan's sketch also diverged from the story by substituting Hours for Status and changing the order. I missed that discrepancy in approval. This is a requirements and test coverage gap shared by the benchmark setup and generated implementation.

## Fixes before unattended rollout

| Priority | Change | Verification |
|---|---|---|
| P0 | Preflight the effective project commands and worker permissions before expensive planning. Require readiness evidence independent of the generated tests. Distinguish an infrastructure failure from an expected failing assertion. | A runner denied IPC, broken app startup or test harness timeout stops with a specific actionable error. An absent planned route can still be a valid failing test. |
| P0 | Preserve review findings, terminal reason, affected ticket and next action in CI JSON and retro. Distinguish ticket resolution from final feature acceptance. | A rejected plan needs no launcher transcript to diagnose. A blocked 5/5 run lists its open findings and repair limit. |
| P0 | Require traceability from each original requirement to the plan and independent checks. Check fixture completeness and group related review issues in the first pass. | The five-column contract and every card's hours, neighborhood and call action are checked against the original story. Keep these checks in the project. The engine only needs a generic evidence contract. |
| P1 | Preserve attempt history and totals through resume. Rerun aggregate acceptance at each changed revision before spending another review round. | A failure followed by success retains failed gates and agent calls. A repair that breaks only acceptance is caught before another review. |
| P1 | Bind CI execution to the reviewed revision or revalidate affected paths. Document approval scope and supported recovery after config changes. | Moving a planned file after review requires explicit revalidation. A blocked operator can restart safely from a corrected baseline. |

Keep the existing review and configuration safeguards. For a supervised pilot, archive every attempt, pin the reviewed commit, run independent project acceptance on the final revision and require successful terminal status before merging. Re-run both entry paths without interventions before expanding rollout.
