# Follow-ups: flow-interpreter

What the run left for later: minor findings of passing reviews, the findings a level 2 ticket passed with after 2 review rounds, and Done when checks this host could not pass. Each is a candidate for a cleanup ticket.

## 01-v3-catalog (left for later)

- 1. minor feature_flow/plan/block_rules_v3.py: `_TICKET = re.compile(r"^[0-9]{2}$")` with `.match` accepts "12\n", because `$` matches before a trailing newline. The schema pattern rejects it first when called through `validate_flow` (I checked "1\n"), so it only shows if `check` is called directly. Use `re.fullmatch` or `\Z`. (no rule) (pair review)
- 2. minor tests/py/test_blocks_v3.py: `test_a_tickets_step_must_exist_in_a_build_mode` does a redundant `del flow["steps"][0]` before it filters the same step out. Drop the `del`. (no rule) (pair review)
