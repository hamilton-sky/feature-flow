# Supervised planning and review

The workflow owns the runner, credentials, checkout, checkpoint transport and dispatch. Feature Flow owns the ticket graph, evidence checks, review policy, correction budget and approval receipt. The project supplies observable requirements, commands and fixtures. AI agents propose work and assess engineering evidence. The conductor decides which transition the evidence permits.

## Where earlier pilots stopped

| Priority | Observation | Change | Evidence |
|---|---|---|---|
| High | The pilot and planning guides disagreed on whether a fixed ticket budget needed another acceptance ticket. | The final implementation ticket runs the project bar. The independent tester owns the separate acceptance suite. | Guide rule 9 and review checks 3, 12 and 14 |
| High | The first review missed findings that consumed the next review. | Validate the draft before review and collect a decision with evidence for all 18 items. | `tests/py/test_plan_checklist.py` |
| High | Proof designs relied on a real clock, two frames or undocumented tools. | The optional browser checks catch known patterns. A reviewer must still verify fixture isolation, timing and actual behavior. | `tests/py/test_draft_checks.py` |
| High | Scope explanations or failures owned by a later ticket could override a passing pair. | Replay paired decisions, including negative cases, against the effective ticket graph. | `tests/py/test_paired_recovery.py` |
| Medium | A rejected ticket could inflate the completion count. | Reopen at exhaustion and account for older blocked snapshots. | `tests/py/test_levels.py` and `test_retro.py` |

## Execution contract

1. Start at an immutable baseline. Route using individual paths and preserve them across consultation. Keep scenario-specific paths and fixtures in the caller.
2. Apply grouping, topology, proof and check-block validation. A task containing the standalone line `Draft checks: browser` also opts into the browser conventions below.
3. Where the route includes independent review, enable `FLOW_PLAN_CHECKLIST=1` for a complete review. Each line in the reply body has the form `CHECK 03 PASS <evidence>`, `CHECK 03 FAIL <file, issue and correction>` or `CHECK 11 NA <reason>`. The same rows work in the named-agent reply and the structured JSON body. Keep the terminal verdict separate. Each check from 01 to 18 appears exactly once.
4. The engine validates applicability and the verdict, then saves the decision and evidence by number in private state. An incomplete or conflicting record stops. The execution policy binds the setting across preview, approval and resume. A positive record is checked again at approval.
5. With `FLOW_PLAN_REVISIONS=1`, a correctable failure can use one revision. The reviewer gets previous findings as untrusted data and must verify the actual changes. The next record distinguishes corrected, remaining and new failures by check number. A prior failure requires explicit resolution. New failures still block. A second failure ends the trial unless the citation-only exception below applies.

   With both settings above and `FLOW_PLAN_DOCS_FIX=1`, a valid second review failing only check 10 with no automated issues can request one read-only citation proposal. The engine accepts up to eight `SOURCE <line number> <HTTPS URL>` rows for existing map.md lines, preserves the previous draft and review privately, and appends only the URLs. Any other draft edit stops the run. The independent reviewer must reassess the entire draft, verify that the sources support the claims and explicitly pass check 10. A new or repeated failure ends the trial. No extra general revision is granted.

6. A human approves the exact new digest. Restore that checkpoint on a fresh runner for implementation. Verify the receipt, Git history, evidence and both retro formats at every handoff. A failed job never authorizes a continuation. Publication is separate.

## Browser checks

The last active ticket includes the exact configured Build and Test commands with an unconditional zero exit expectation. A narrower path check cannot replace Test. Keep the whole-suite Acceptance command outside ticket checks. For live time-dependent data avoid fixed filtered counts or explicitly identify the controlled fixture. Observe the delayed request before Clear can cancel it and prove the page processed the result. Document outside APIs such as a test reporter or glob matcher on a source line with its URL in map.md. Declare real network prerequisites on affected checks or use an isolated copy of locked dependencies.

Static checks recognize specific evidence patterns. They cannot establish that a URL supports a claim, a browser actually ran an assertion, or a reviewer assessed evidence correctly. Test-first execution, independent acceptance, reviewer decisions and whole-delivery checks still apply.

## Offline practice

Run `PYTHONPATH=.:tests/py python -m unittest test_draft_checks test_plan_checklist test_paired_recovery test_run_planning` on Unix or run the normal cross-platform suite. The regression cases use synthetic project data. Never commit raw provider responses, private checkpoints, authorization material or commercial project files.
