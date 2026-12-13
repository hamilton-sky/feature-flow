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
