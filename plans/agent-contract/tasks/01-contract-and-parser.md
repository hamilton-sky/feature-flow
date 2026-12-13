# Add the agent contract and read every reply through it

Type: task
Status: resolved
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

Built: new `feature_flow/conductor/contract.py` (`STATUSES`, `TARGETS`, `ROLES`, `Reply`, `parse`, `parse_each`, the `VERDICT`/`ANSWER` patterns, `CONTRACT_LINE`; no renderers). `replies.py` imports `VERDICT`/`ANSWER` from it (still importable there) and `section_after` also stops at `STATUS:`/`EVIDENCE:`/`ASK:` lines. `phases/review.py` `record_verdict`, `phases/ask.py` `record_answer` and `block_decide.py` `_reply` read through `contract.parse`/`parse_each`; dead `LEVEL_LINE`, `VERDICT` import, `_PICK` and unused `re` imports removed. New `tests/py/test_contract.py` (26 tests; test-only commit 1eb7093 failed first on the missing module).

Proof (each run fresh, exit 0, last line `OK`): test_contract.py 26 tests OK; test_review_pass.py 12 OK; test_ask_drive.py 11 OK; test_block_decide.py 14 OK; test_tester_drive.py 16 OK; test_golden*.py 19 OK; test_conductor_package.py 6 OK; test_review_line, test_review_ticket_rev, test_small_review OK. `git status` shows no change under `tests/py/golden/`. Acceptance story 2: 25 tests OK. Smoke command printed nothing and exited 0. The whole Test command: left to the conductor's gate.

Decisions: a reply that has a problem other than no verdict is recorded like a missing verdict (`verdict` state `none`, log `VERDICT-NONE`/`ANSWER-NONE`) so the existing retry limit applies, and a disagreeing or blocked reply raises no level. A decide reply that disagrees or is blocked stops with `the reply <path> cannot be read: <problem>`; a reply with no DECIDE line keeps its old Stop text. Lines inside a code fence are blanked before reading (the ticket and spec require it; the old code read them). A pair file's trailing reply with `STATUS: blocked` and no old line counts as a reply in `parse_each`, so it gives `RETRY blocked: ...`.

Shortcuts taken: none.

For later tickets: `contract.py` has no `block`/`ending` yet; ticket 02 adds them (keep wording there, `prompts.py` is near its limit). `Reply.legacy` is `Legacy(text, groups)`; `ROLES[role]` is `Role(statuses, legacy pattern, missing-problem text)`. Roles with no old line (builder, tester, scout) report `no STATUS line` as the problem when none is given.


Review fixes (round 1, floor guard): removed both `noqa` suppressions. In `replies.py` the `# noqa: F401` was not needed (`VERDICT`, `ANSWER` and `CONTRACT_LINE` are all used in `section_after`, and the names stay importable from there). In `tests/py/test_contract.py` the contract module is now loaded with `importlib.import_module` after the `sys.path` insert, so there is no late import to silence. Re-ran fresh, each printing OK: test_contract, test_review_pass, test_ask_drive, test_block_decide, test_tester_drive, test_golden*, test_conductor_package. No file under `tests/py/golden/` changed. The whole Test command: left to the conductor's gate.

## Review findings (round 1, floor guard)

floor guard: the diff weakens the bar instead of meeting it
suppress: feature_flow/conductor/replies.py: from feature_flow.conductor.contract import ANSWER, CONTRACT_LINE, VERDICT  # noqa: F401  (VERDICT, 
suppress: tests/py/test_contract.py: from feature_flow.conductor import contract  # noqa: E402
if a finding is intended, the ticket needs a line like: Floor: allow <category>
