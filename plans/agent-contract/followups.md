# Follow-ups: agent-contract

What the run left for later: minor findings of passing reviews, the findings a level 2 ticket passed with after 2 review rounds, and Done when checks this host could not pass. Each is a candidate for a cleanup ticket.

## 01-contract-and-parser (left for later)

- 1. minor feature_flow/conductor/contract.py (parse_each): a pair file whose first reply is `STATUS: blocked` with no `REVIEW:` line, followed by a normal second reply, hands the blocked lines to the second reply's part. The result is `RETRY STATUS: blocked disagrees with REVIEW: PASS`, not `RETRY blocked: <why>`, and the blocked reply is not listed. It still retries and records no verdict, so only the message is wrong. Split the part at a `STATUS: blocked` line without an old line, or document the limit. (no rule) (pair review)
- 2. minor feature_flow/conductor/replies.py and contract.py (CONTRACT_LINE): the pattern has no end anchor, so any line starting `STATUS: done...`, `ASK: po...` or `EVIDENCE:...` ends a `## Question` or `## Why` section. `STATUS: doneness` is an example. The strict `_STATUS` and `_ASK` patterns exist, so use them (EVIDENCE: has no strict form). The effect is a truncated section, never a wrong verdict. (no rule) (pair review)
- 3. minor feature_flow/conductor/phases/ask.py (RULING, line 23): the pattern is now duplicated in contract.py (`_RULING`), and the copy in ask.py only strips the line from the displayed answer. Import one of them so they cannot drift apart. (no rule) (pair review)
- 4. minor feature_flow/conductor/contract.py (_live), compatibility note and no change needed: a verdict, `ANSWER:`, `DECIDE:` or `LEVEL:` line inside a closed code fence was recorded before and is now ignored. A reviewer that wraps its whole reply in a fence gets `RETRY no review verdict`. The ticket asks for this ("fenced lines not read"). The guide already tells reviewers not to fence. The tests cover it. For the decider the result is a hard `Stop`, not a retry, and its message is "has no last line DECIDE:". Say so in the release notes in the docs ticket. (no rule) (pair review)
- 5. minor feature_flow/conductor/phases/review.py (record_verdict): the reply is parsed twice (once for the verdict, once more for the level) and the `problem != "no review verdict"` test compares against a message string. Read the level from the first parse. (no rule) (pair review)

## 02-do-and-dont-in-every-prompt (left for later)

- 1. minor feature_flow/conductor/contract.py: `block` and `ending` repeat the same unknown-role check, and `_OLD_LINES` and `_READ_ONLY` duplicate role knowledge that `ROLES` already holds. Fold the check into one helper (for example inside `_lines`). A later ticket that adds a role must remember to edit three tables. (no rule) (pair review)
- 2. minor feature_flow/conductor/prompts.py, planning.py, scouts.py: several rewritten lines pass 120 characters (the `replan` parts list, the `plan` task, the consult `task`, `scouts.prompt`). Wrap them like the surrounding code. (no rule) (pair review)
- 3. minor feature_flow/conductor/contract.py `_EXTRA["planner"]`: the "bar ticket records and resolves" sentence is put in every planner prompt, including the Block Flow repair prompt and the re-plan fold. The repair prompt's own text says to edit only `flow.json`, so the two can conflict. The spec asks for the sentence in planner prompts, so I did not fail on it. (no rule) (pair review)

## 03-gate-note-in-review-prompts (left for later)

- 1. minor feature_flow/conductor/buildchecks.py (gate_note): with an empty or None sha the not-passed note reads "at commit :" with a blank sha - say "at an unknown commit" in that case. (no rule) (pair review)
- 2. minor tests/py/test_gate_note.py: no test covers a lane-merged feature review, or a gate failure inside the batch loop clearing the record. The po ruled the lane acceptance test wrong, so the tester owns the lane test. Add a batch-failure clearing test only if cheap. (no rule) (pair review)

## 04-after-build-unreadable-ticket (left for later)

- 1. minor scripts/flow-trust.py (supervise, UNREADABLE refusal): the caller-controlled ticket (cut to 200 chars) and sha (cut to 64) go into the STOP line unsanitised. An argv value with an embedded newline, such as "x\nFLOW-EDIT ...", would print extra stdout lines that look like runner output. The runner exits 1 and no state changes, and the caller only forges its own output, so I rate it minor. The new tests check only well-formed input. Replace control characters with repr() or ascii() before formatting. (no rule) (pair review)
- 2. minor tests/py/timings.json: no entry for the new test_trust_after_build file. Run `python3 tests/shard.py time` to refresh it. (rule: CONTRIBUTING.md: after adding or slowing down a test file, refresh tests/py/timings.json with `python3 tests/shard.py time`) (pair review)
- 3. minor scripts/flow-trust.py (supervise): UNREADABLE fires whenever flow_edit returns None and the ticket is unreadable. That includes a run-state mismatch, which flow_edit's `trust.split(".")[1:]` check catches, and the message then names the ticket instead of the real cause. This matches the ticket's stated order, so it is acceptable. Not a security hole, because the refusal still accepts no edit. (no rule) (pair review)

## 05-lint-rejects-conductor-text (left for later)

- 1. minor feature_flow/plan/lint.py: the verb pattern `(set|mark|change|move) ... (parked|wontfix|...)` flags innocent prose such as "Set up the needs-info state parser" or "move the needs-info handling into x". It matches the spec's pattern, and the error names the line, so the planner can reword. Nothing to change unless a real plan trips it. (no rule) (pair review)
- 2. minor feature_flow/plan/lint.py: a line break between `Set` and the state word, `Status = parked`, `**Status**: parked`, and a quoted command word (`scripts/flow.py f 'next'`) all pass. The spec defines the patterns as single-line, so this is by design. The plan-review check 14 is the backstop. (no rule) (pair review)
- 3. minor feature_flow/plan/lint.py: the first `Status:` line in the first 20 lines is skipped whatever its value, so a fresh ticket that begins `Status: parked` passes lint. The spec requires this for folded tickets. (no rule) (pair review)
- 4. minor tests/py/timings.json: the new test file is not listed. `tests/shard.py` gives an unlisted file a default time, so nothing breaks. Run `python3 tests/shard.py time` when convenient. (rule: CONTRIBUTING.md: refresh timings.json after adding a test file) (pair review)

## 06-roles-and-guides (left for later)

- 1. minor tests/py/test_roles_contract.py: the tests only check that `STATUS:` and `EVIDENCE:` appear somewhere in a file, and for guides only that the first `STATUS:` comes before the last old last line. A role or guide that mentions them in prose but ends with the wrong lines would pass, and the `ASK:` and `blocked` wording is never checked - assert the lines appear in the reply template or ending paragraph (for example a block containing STATUS, EVIDENCE and the old last line in order). (no rule) (pair review)
- 2. minor tests/py/timings.json: no entry for test_roles_contract (CONTRIBUTING.md asks for a refresh after adding a test file). tests/shard.py weighs a missing file by size, so nothing breaks - run `python3 tests/shard.py time` when convenient. (rule: CONTRIBUTING.md: after adding a test file, refresh timings.json) (pair review)
- 3. minor guides/plan.md, guides/replan.md: `STATUS: ask` plus `ASK: <role>` goes with `PLAN: QUESTIONS`, but the open questions can name several roles, including `user:`. The guide does not say which role goes on `ASK:` - name the first open question's role, or `user` when any question is the user's. (no rule) (pair review)
- 4. minor agents/flow-advisor.md, agents/flow-architect.md, flow-designer.md, flow-po.md: the contract wording differs between the consult roles (`ASK: user` in the shape, in prose, or only in the ANSWER: USER sentence). It is correct but repeated three times in the same words - fine to leave. (no rule) (pair review)

## 07-docs-and-release (left for later)

- 1. minor docs/how-it-works.md: the "Do and don't" paragraph says roles must not "set a ticket's `Status:` to anything but `open` or `resolved`", but contract.block() only forbids `parked`, `wontfix` or a waiting word - say "to `parked`, `wontfix` or a waiting word" to match the code. (no rule) (pair review)
- 2. minor docs/how-it-works.md: "the problem carries your `EVIDENCE:` text as the reason" - "your" has no referent in a doc for people; say "the agent's `EVIDENCE:` text". (no rule) (pair review)

## feature review (left for later)

- 1. minor plans/agent-contract/map.md (ticket 08): the ticket asks for one new line under "Decisions so far". The 08 line, and the 01-07 lines, sit after "- None blocking." under "## Open questions", and lines 02 to 08 have no "- " bullet prefix. Move them under "## Decisions so far" as bullets. (no rule) (feature review)
- 2. minor tests/py/timings.json (tickets 01-05, 06): the new files test_contract, test_contract_prompts, test_gate_note, test_lint_conductor_text, test_trust_after_build and test_roles_contract are not in the timings file. CONTRIBUTING.md says to refresh it with `python3 tests/shard.py time` after adding a test file. shard.py handles a missing file, so the only effect is a less even shard split. Refresh the timings. (rule: CONTRIBUTING.md: refresh tests/py/timings.json after adding a test file) (feature review)
- 3. minor plans/agent-contract/map.md (ticket 08): the 08 line says the acceptance run had 2 failures. The product owner then ruled on them and 530eb3a changed the tests, and the acceptance run now passes (81 OK). Optionally append "po-ruled, now 81 OK". (no rule) (feature review)
