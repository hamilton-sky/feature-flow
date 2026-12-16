# Generate one response contract per role and review pass

Type: task
Status: open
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
