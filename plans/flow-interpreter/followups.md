# Follow-ups: flow-interpreter

What the run left for later: minor findings of passing reviews, the findings a level 2 ticket passed with after 2 review rounds, and Done when checks this host could not pass. Each is a candidate for a cleanup ticket.

## 01-v3-catalog (left for later)

- 1. minor feature_flow/plan/block_rules_v3.py: `_TICKET = re.compile(r"^[0-9]{2}$")` with `.match` accepts "12\n", because `$` matches before a trailing newline. The schema pattern rejects it first when called through `validate_flow` (I checked "1\n"), so it only shows if `check` is called directly. Use `re.fullmatch` or `\Z`. (no rule) (pair review)
- 2. minor tests/py/test_blocks_v3.py: `test_a_tickets_step_must_exist_in_a_build_mode` does a redundant `del flow["steps"][0]` before it filters the same step out. Drop the `del`. (no rule) (pair review)

## 02-mode-templates-v3 (left for later)

- 1. minor feature_flow/plan/block_modes_v3.py (_ticket_steps): `by_id[first]["needs"] = ["review-scouts"]` overwrites the first review step's own needs instead of adding to them. The old edge to test-first survives only via the chain test-first -> ticket-ask -> review-scouts. Use `_add_need(by_id[first], "review-scouts")`, as is done for build and plan. (no rule) (pair review)
- 2. minor feature_flow/plan/block_modes_v3.py (_arrange): in fix mode the end-of-run steps are inserted before the first top-level `smoke`. That works only because the ticket-level steps sit in the flat list after the run-level ones. Anchor the insertion on `tickets` or `build-approved` instead. (no rule) (pair review)
- 3. minor feature_flow/plan/block_modes_v3.py: `feature-review.inputs.on_fail` is rewritten from `tickets` to `build`, which deviates from "keeps its inputs". It is justified and recorded: the architect's answer is in decisions.md, the validator rejects `tickets`, and the test lists it as a named exception. The planner still needs to add it to spec.md's exceptions sentence. (no rule) (pair review)
