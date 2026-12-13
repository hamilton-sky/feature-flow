# Add the agent contract and read every reply through it

Type: task
Status: open
Blocked by: —
Test first: yes
Level: 3
Floor: allow flow-edit
Builder: backend
Reviewer: api-compatibility
Acceptance: python3 -m unittest discover -s plans/agent-contract/acceptance -p "test_story_2_*.py" -v
Touches: feature_flow/conductor/contract.py, feature_flow/conductor/replies.py, feature_flow/conductor/phases/review.py, feature_flow/conductor/phases/ask.py, feature_flow/conductor/block_decide.py, tests/py/test_contract.py

Add the contract module and make the conductor read every agent reply it reads today through it (spec.md, Story 2 and Interfaces).

- New module `feature_flow/conductor/contract.py` (new): `STATUSES`, `TARGETS`, `ROLES` (the role table in spec.md, Interfaces), `Reply`, `parse(text, role)` and `parse_each(text, role)`. Leave the renderers (`block`, `ending`) as stubs or leave them out. The ticket that adds the section to every prompt writes them.
- Move the `VERDICT` and `ANSWER` patterns from `replies.py` into the contract. Keep the names importable from `replies.py` (and so from `feature_flow.conductor`: `section_after` and `demote` stay there). Make `section_after` also stop at a `STATUS:`, `EVIDENCE:` or `ASK:` line, so a `## Question` never swallows them.
- `feature_flow/conductor/phases/review.py` `record_verdict`: read the verdict, the `LEVEL:` lines and, for a pair, each reply through `contract.parse` or `contract.parse_each`. Keep `pair_verdict` and every log event as they are. On a reply's `problem`, record no verdict and return `RETRY <problem>`, as `RETRY no review verdict` is returned today.
- `feature_flow/conductor/phases/ask.py` `Ask.record_answer`: read `ANSWER:` and `RULING:` through `contract.parse(text, "consultant")`, with the same `RETRY` rule.
- `block_decide.py` `_reply`: find the `DECIDE:` line through `contract.parse(text, "decider")`. Keep its size limit, its `Stop` text and the option and reason it returns.
- Tests in `tests/py/test_contract.py` (new): every row of the spec's role table, the old lines alone, contract lines plus old lines, a disagreeing `STATUS:`, a disagreeing `ASK:` role, `blocked` without an old line, a harness marker line in front, indented or fenced lines not read, and a pair file. Through the CLI (`verdict` in a session, as `tests/py/test_review_pass.py` drives one): the `RETRY` text for a disagreement and for `blocked`.

## Not in this ticket

- The `## Do and don't` section and the ending sentence in the prompts: they depend on this ticket and come in the prompts ticket.
- The guides' and role files' wording of the endings: the roles and guides ticket.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_contract.py"` prints `OK`.
- Old-style replies are recorded as before: the review, ask (with `RULING:` lines), decide and golden tests pass unchanged (the checks below print `OK`). No file under `tests/py/golden/` changes.

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_contract.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_review_pass.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_ask_drive.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_block_decide.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_tester_drive.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_golden*.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
```

## Reference

- spec.md § Story 2, Interfaces (contract lines, role keys, module), Decisions (wrap, disagreement, blocked)
- `feature_flow/conductor/replies.py`, `feature_flow/conductor/phases/review.py` (`record_verdict`, `pair_verdict`, `LEVEL_LINE`), `feature_flow/conductor/phases/ask.py` (`RULING`, `record_answer`), `feature_flow/conductor/block_decide.py` (`_PICK`, `_reply`)

## Answer
