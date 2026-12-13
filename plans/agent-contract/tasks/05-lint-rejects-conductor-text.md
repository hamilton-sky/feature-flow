# Make the plan lint reject ticket text that sets conductor states or runs conductor commands

Type: task
Status: resolved
Blocked by: —
Test first: yes
Level: 2
Floor: allow flow-edit
Builder: backend
Acceptance: python3 -m unittest discover -s plans/agent-contract/acceptance -p "test_story_5_*.py" -v
Touches: feature_flow/plan/lint.py, guides/plan.md, guides/plan-review.md, tests/py/test_lint_conductor_text.py

Fix bug C (spec.md, Problem and Story 5). A planner told the last ticket to park itself. `Build.judge` hands any ticket that is not resolved out again, and the acceptance route waits for every ticket to resolve, so the run looped.

- In `feature_flow/plan/lint.py`, add the rule in spec.md (Interfaces, "Plan lint rule") as a step of `lint()`, so `--lint` and `plan-accept` run it and `--check` does not. It reads each ticket above its `## Answer`, skips the header's own `Status:` line, and reports one error per offending line with the ticket label, the line number and the matched text.
- The command list is a constant in `lint.py`, since `feature_flow/plan/` may not import the CLI. A test pins it to `COMMANDS` in `feature_flow/cli.py`.
- `guides/plan.md`: add ticket rule 14. No ticket text sets a ticket status other than `open` or `resolved`, or runs a conductor command; only the orchestrator does, and `--lint` rejects it. Extend rule 9: the acceptance ticket runs the bar, records the results in its Answer and resolves, even when a command fails, because the conductor runs the acceptance tests itself once every ticket is resolved. Add rule 14 to the list of what `--lint` fails in Step 5.
- `guides/plan-review.md`: add a check that fails the plan for a ticket that parks itself, sets another conductor status, or runs a conductor command, and for an acceptance ticket that does anything but record and resolve.
- Tests in `tests/py/test_lint_conductor_text.py` (new), linting fixture plans through `feature_flow.plan.lint.plan_problems` and through the CLI. Cover every example in Story 5 (each offends), and each of these passes:
  - the header's own status line holding the folded-ticket value a re-plan writes (spec.md, Story 5);
  - text under `## Answer` and an appended `## Review findings` holding `REVIEW: FAIL`;
  - a ticket naming `scripts/flow.py` and `scripts/flow-trust.py` as files to change;
  - the acceptance-fix ticket from `feature_flow/conductor/schedulers/end.py` `acceptance_ticket` and the fix ticket from `feature_flow/conductor/phases/final.py` `fix_ticket`, written with their own code.

## Not in this ticket

- The other guides' endings and the role files: the roles and guides ticket.
- How `Build.judge` treats a ticket left unresolved: out of scope (spec.md, Scope).

## Done when

- `python3 -m unittest discover -s tests/py -p "test_lint_conductor_text.py"` prints `OK`.
- The existing lint and plan tests pass (the checks below print `OK`), and the plans of this repository's earlier features are not what the test lints.
- `guides/plan.md` has rule 14 and the extended rule 9, and `guides/plan-review.md` has the new check (the reviewer reads them).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_lint_conductor_text.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_lint.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_plan_flow_lint.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_plan.py"
prints OK
```

## Reference

- spec.md § Problem (bug C), Story 5, Interfaces (plan lint rule), Decisions (what the lint rule matches)
- `feature_flow/plan/lint.py` (`lint`, `plan_problems`), `feature_flow/plan/tickets.py` (`STATUS_WORDS`, read-only), `feature_flow/cli.py` (`COMMANDS`, read-only)

## Answer

- **Built**: `feature_flow/plan/lint.py` (`CONDUCTOR_COMMANDS`, `conductor_text_problems`, called per ticket from `lint()`); `guides/plan.md` (rule 14, rule 9 extended, Step 5 list); `guides/plan-review.md` (check 14); `tests/py/test_lint_conductor_text.py` (new, 15 tests; committed failing first as c36639e).
- **Proof**: `python3 -m unittest discover -s tests/py -p "test_lint_conductor_text.py"` printed `Ran 15 tests ... OK`; `test_lint.py` OK (10), `test_plan_flow_lint.py` OK (7), `test_plan.py` OK (23); also `test_proof.py` OK (50), `test_step_context_show.py` OK (8), `test_layout.py` OK (7); acceptance `test_story_5_*.py` OK (13); Smoke exit 0. Guides: rule 14 and the extended rule 9 are in `guides/plan.md`, check 14 in `guides/plan-review.md` (diff shows them). The whole Test command is left to the conductor's gate.
- **Decisions**: the rule is a step of `lint()` only, so `--check` and `block_propose` (strict=False) never run it. Backticks are stripped before matching. Patterns follow spec.md exactly; the matched text printed is the leftmost match. The header skip is the first line in the first 20 starting with `Status:`. The test pins `CONDUCTOR_COMMANDS` equal to `cli.COMMANDS`.
- **Shortcuts taken**: none.
- **For later tickets**: the new rule flags some earlier features' tickets under `plans/*/tasks/` (they quote `flow.py <feature> next` and so on), so `--lint` on those old plans now fails; no test lints them. Ticket 06 also edits `guides/plan.md` and `guides/plan-review.md`: rule 14 and check 14 are now the last entries. Ticket 07's docs should mention the new `--lint` error.
