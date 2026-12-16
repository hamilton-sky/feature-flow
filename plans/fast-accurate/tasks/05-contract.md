# Generate one response contract per role and review pass

Type: task
Status: resolved
Blocked by: 02
Test first: yes
Level: 3
Floor: allow flow-edit
Touches: feature_flow/conductor/contract.py, feature_flow/conductor/prompts.py, tests/py/test_contract.py, tests/py/test_contract_prompts.py, tests/py/test_prompts.py

Generate the response ending once. Verify each advertised example round-trips through the parser, including ASK. Deliver the assignment first and keep the required checks, same-revision evidence, restrictions and review scope in every prompt. Add compiled prompt regressions for all review variants and retry builders.

## Not in this ticket

- Changing the scheduling or review limits.

## Done when

- `python3 tests/shard.py only test_contract.py test_contract_prompts.py test_prompts.py` exits zero and prints `OK`.

```check
$ python3 tests/shard.py only test_contract.py test_contract_prompts.py test_prompts.py
exit 0
prints OK
```

## Reference

- plans/fast-accurate/spec.md

## Answer

The conductor generates one ending for each assigned role. Ticket review can ask a role for a decision. Feature review records unresolved questions as findings. The gate note can only credit an exact command at the reviewed commit on a clean tree. A plan-only skip retains the original proof revision.

The first lane run exposed a prompt assembly regression. Building a second prompt without notes and splicing it by character count dropped retry and refresh evidence. `feature_flow/conductor/phases/base.py` now builds once, with script paths resolved separately from the evidence. I updated the prompt recordings, assignment-order tests and gate evidence tests. The 76 context, planner, fixture and builder tests passed.
