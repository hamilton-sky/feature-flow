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

Review fixes (round 2, gate): the one failing gate check was `the conductor and Forkboard import only the standard library (from collections import namedtuple)` in `tests/run.sh`, which does not list `collections`. Reproduced by running its import filter over the tree: only `contract.py` was listed. `contract.py` now uses `typing.NamedTuple` classes (`Role`, `Legacy`, `Reply`, same fields and order) instead of `collections.namedtuple`; `typing` is on the list. Re-ran fresh, each OK: test_contract (26), test_review_pass, test_ask_drive, test_block_decide, test_tester_drive, test_golden*, test_conductor_package. The Smoke command exited 0. The import filter now prints nothing. The whole Test command: left to the conductor's gate.

Review fixes (round 3, quality review): item 1 (major) reproduced: `EVIDENCE: a` + 40000 spaces + `x` took 3.6s. Added a test-only commit (`LongLineTest` in `tests/py/test_contract.py`) that failed on it. `_EVIDENCE` is now `^EVIDENCE:[ \t]*(.*)$` with the value stripped in code, and `_PICK` is `^DECIDE:[ \t]+(\S+)[ \t]*(.*)$` (`block_decide` already collapses whitespace in the reason). Re-ran fresh, each OK: test_contract (27), test_review_pass, test_ask_drive, test_block_decide, test_tester_drive, test_golden*, test_conductor_package. Smoke exited 0; `tests/py/golden/` unchanged. The whole Test command: left to the conductor's gate. Items 2, 3 and 4 were marked optional and left as they are: 2 (a blocked reply that is not last in a pair file merges with the next) and 4 (a level raise is dropped on a RETRY) are known gaps; 3 (fenced endings are no longer read, by the spec's choice) should go in the release notes in ticket 07.

Review fixes (round 4, quality review): item 1 (major) reproduced (`finding:` + an unclosed ``` + `REVIEW: PASS` gave `no review verdict`). Test-only commit 0ed9b04 failed first (4 failures). `_live` now blanks a fence only when a fence of the same mark and at least the same length closes it, so an unclosed fence hides nothing and a fence inside a longer fence is part of it. Item 2: `parse_each` keeps a trailing part with no old line only when it is `blocked` (or the file has no reply at all), so `REVIEW: PASS` then `STATUS: done` is one valid reply. Item 3: `CONTRACT_LINE` now matches only `STATUS: <status>`, `ASK: <target>` and `EVIDENCE:`, so `ASK: who owns this?` no longer cuts a section. In my new test I dropped one case (a wrong-order STATUS line in the middle of a pair file): it is ambiguous, the line belongs to the next reply, and the finding named only the trailing case. Re-ran fresh, each OK: test_contract (32), test_review_pass, test_ask_drive, test_block_decide, test_tester_drive, test_golden* (19), test_conductor_package, test_review_line, test_small_review. Smoke exited 0; `tests/py/golden/` unchanged. The whole Test command: left to the conductor's gate.

## Review findings (round 1, floor guard)

floor guard: the diff weakens the bar instead of meeting it
suppress: feature_flow/conductor/replies.py: from feature_flow.conductor.contract import ANSWER, CONTRACT_LINE, VERDICT  # noqa: F401  (VERDICT, 
suppress: tests/py/test_contract.py: from feature_flow.conductor import contract  # noqa: E402
if a finding is intended, the ticket needs a line like: Floor: allow <category>

## Review findings (round 2, gate (full))

gate: output in /home/user/feature-flow/.feature-flow/state/gate-agent-contract.log
gate: attempt output in /home/user/feature-flow/.feature-flow/state/gate-attempts/gate-agent-contract.log.d/tmp0ihsravf.log
gate: Test: bash tests/run.sh
gate: Test failed after 8m27s. the last lines of its output:
  ok    the Codex skill saves the review reply in .feature-flow/state/
smoke-real.sh, prepare only
  ok    --prepare builds the project without any model installed
  ok    it says no model was called
  ok    and tells a codex user what to type
  ok    the project is installed for codex only
  ok    the plan passes the ticket check
  ok    and the first ticket is the one that is ready
  ok    it is one clean commit
  ok    a folder that is not empty is refused
  ok    --prepare defaults to claude
  ok    and tells a claude user what to type
  ok    the project is installed for claude only
  ok    without RUN_REAL or --prepare nothing runs
  ok    RUN_REAL=1 without --interactive runs nothing either
  ok    an unknown FLOW_AGENT is refused
  ok    and the script itself says what is allowed
  ok    and it creates nothing
  ok    --prepare without a folder is refused
  ok    --interactive without RUN_REAL is refused
  ok    an unknown option is refused
  ok    --interactive: a session that ends without HANDOFF, DONE or STOP exits 1
  ok    and says so
  ok    and prints the recovery command
  ok    and starts no second session
  ok    the session is started as a user would type it
smoke-real.sh, the prepared demo driven through the checks
  ok    the demo drive: next hands out BUILD for 01
  ok    the demo reaches REVIEW with the checks on
  ok    and the log has GATE-PASS
  ok    and GUARD-PASS
  ok    and DONEWHEN-PASS
  ok    and TESTFIRST-PASS
  ok    after one PASS the demo gets its second REVIEW
  ok    after the second PASS it gets BUILD for 02
  ok    the demo with test and code in one commit is built again
  ok    with a test first finding
  ok    and TESTFIRST-FAIL in the log

466 passed, 1 failed

## Review findings (round 3, pair review)

QUALITY
Range reviewed: 402223d1b95342970fa97be21152f0a0e84b842c..c40561cf2ead693be0e08e8fa61b991e6b7cf7f7 (END is not HEAD only in that HEAD c40561c is the same commit; nothing later). I did not read the ticket's Answer. I re-ran all 7 Done when checks: each prints OK. No file under tests/py/golden/ changed. commands.md for this feature (plans/agent-contract/commands.md) has no Rules: line, so no rules apply.
Inputs probed as a hostile caller (level 3): the reply file text (STATUS, EVIDENCE, ASK, REVIEW, ANSWER, RULING, DECIDE and LEVEL lines; code fences; pair-file splitting; reply size).

1. major feature_flow/conductor/contract.py (_EVIDENCE = r"^EVIDENCE:[ \t]*(.*?)[ \t\r\f\v]*$"): the lazy group followed by a whitespace-only tail is quadratic on a long line with inner whitespace. "EVIDENCE: a" + 20000 spaces + "x" takes 0.87s and 5000 spaces takes 0.05s, so 1 MB of such a line would hang the conductor for tens of minutes. read_reply (phases/base.py) has no size limit and the agent controls the file, so a reply can stall `verdict`. The old review path had no such pattern. This adds an EVIDENCE regex to every review and ask read - change the pattern to `^EVIDENCE:[ \t]*(.*)$` and strip the value in code. The same shape in _PICK (`(.*?)[ \t]*$`) was already in block_decide, which caps replies at 1 MiB; it did not blow up in my probe, but use the same fix. (no rule)

2. minor feature_flow/conductor/contract.py parse_each: a reply is split only after its old last line, so a pair file whose first reviewer wrote `STATUS: blocked` with no `REVIEW:` line, followed by a second reply, merges into one part. The `blocked` is overwritten by the second reply's STATUS and no RETRY comes. Split on a `STATUS:` line that follows a closed reply, or report a blocked reply that is not last. (no rule)

3. minor feature_flow/conductor/contract.py _live: fenced lines are now blanked, but the old code read a column-0 `REVIEW:`, `ANSWER:`, `RULING:`, `LEVEL:` or `DECIDE:` line inside a fence. A reply that wraps its whole ending in a fence, or an earlier unclosed ``` in the findings, now gets `RETRY no review verdict` where it was recorded before. This is the spec's choice and it fails closed, but it breaks the "recorded as before" claim for those replies. Mention it in the release notes. (no rule)

4. minor feature_flow/conductor/phases/review.py record_verdict: the text is parsed twice for the level (`contract.parse(text, "reviewer").level` after `parse`/`parse_each`), and `asked` is zeroed on a disagreement, so a LEVEL: 3 raise in a retried reply is dropped, where it was applied before. Take the level from the first parse (for a pair, the max over parse_each) and keep it on a RETRY. (no rule)

Fix item 1; the rest are optional.

REVIEW: FAIL
Range: 402223d..c40561c (END = newest commit touching the ticket; HEAD is the same, nothing later is excluded). Ticket read without its Answer. git status clean; I made no changes.

SPEC
- `python3 -m unittest discover -s tests/py -p "test_contract.py"` prints OK: MET (conductor); I also re-ran it: "Ran 26 tests ... OK".
- Old-style replies recorded as before (test_review_pass, test_ask_drive, test_block_decide, test_tester_drive, test_golden*, test_conductor_package all print OK): MET (conductor). `git diff --stat 402223d..HEAD -- tests/py/golden` is empty, so no golden file changed.
- scope: OK. The code files changed are contract.py (new), replies.py, phases/review.py, phases/ask.py, block_decide.py and tests/py/test_contract.py, all in Touches. plans/agent-contract/learnings.md and map.md are the author's own bookkeeping. No renderers were added, no prompt text changed, no guide or role file changed.
- test first: OK. The test-only commit 1eb7093 added tests/py/test_contract.py before the module existed (the conductor saw it fail). The tests import `feature_flow.conductor.contract`, so they fail without the production change. They cover every row of the role table, old lines alone, contract lines plus old lines, a disagreeing STATUS:, a disagreeing ASK: role, blocked without an old line, a harness marker first, indented/bulleted/fenced lines, a pair file, and the CLI RETRY text for a disagreement and for blocked.

API-compatibility check (focus: breaking contract changes, existing consumers, migration and rollback):
- Old consumers are intact. `replies.VERDICT` and `replies.ANSWER` are still importable and `section_after` and `demote` stay in `replies`. `ask.py` still imports `ANSWER` from `replies` and keeps its own `RULING`. `LEVEL_LINE` and `block_decide._PICK` were removed, and a grep finds no other user of either in code.
- Old log events and the "RETRY no review verdict" / "RETRY no answer" texts are unchanged (tested). `pair_verdict` is unchanged.
- No stored state or format changed, so there is nothing to migrate and rollback is a plain revert.
- Observation, not a failure: fenced lines are now blanked before any line is read, in review, ask and decide replies. Before this change an old last line such as `REVIEW: PASS` inside a code fence was still read. The spec's edge-case table and the ticket explicitly call for this. The one risk is a reply with an unbalanced fence, which would hide its ending and produce RETRY. A RETRY is recoverable and the guides already tell agents not to fence the verdict, so this does not fail the ticket. (no rule)
- Observation: `section_after` now stops at any flush-left line starting `STATUS:`, `EVIDENCE:` or `ASK:`, so a `## Why` or `## Answer` body line that begins with `ASK:` is cut short. The ticket asks for this. (no rule)

LEVEL: 3 is already the ticket's level and I raise nothing. This ticket changes how the conductor reads every reply that sets a verdict, a level raise or a decide route. The parse is strict and fail-closed on a disagreement (no verdict, RETRY), so I found no hole in the trust boundary.

No blockers found.

REVIEW: PASS

## Review findings (round 4, pair review)

Range reviewed: 402223d1b95342970fa97be21152f0a0e84b842c..a051b871e9970040568b352a31023152390d48c8 (END is not HEAD only if later commits exist; HEAD is a051b87, so END = HEAD). I did not read the Answer. I re-ran test_contract.py: 27 tests, OK. I ran no other Done when check.

Inputs probed as a hostile caller (level 3): the reply file text (STATUS, EVIDENCE, ASK, REVIEW, LEVEL, ANSWER, RULING and DECIDE lines, fences, \r line endings, trailing lines), and the role key passed to parse. A STATUS or ASK line that disagrees with the old last line gives a problem and no verdict. A STATUS: blocked line cannot turn into a verdict. A LEVEL line is dropped when a problem is found. The role key raises ValueError for an unknown value. I found no way to forge, upgrade or skip a verdict. The only way through is a reply that fails to record, covered by findings 1 and 2.

QUALITY
1. major feature_flow/conductor/contract.py (_live): a code fence that is never closed blanks every later line, so an old-style reply that was recorded before is now not recorded. Probe: "finding:\n```\nfoo\nREVIEW: PASS" parses to status None, problem "no review verdict". A line such as "```python" or "```x```" in prose, a fence inside a four-backtick fence, or an indented fence in a list also toggles the state. Before this change those replies recorded fine, and the ticket says old-style replies are recorded as before. Each such reply now burns a RETRY attempt and can stop the run. Fix: treat a fence as closed only by a matching fence, and when the fence is still open at the end of the text, read the lines as if there were no fence. Alternatively, blank only fences that close. Add a test for the unclosed fence. (no rule)
2. minor feature_flow/conductor/contract.py (parse_each): a STATUS: line after the last old line (contract lines in the wrong order, for example "REVIEW: PASS" then "STATUS: done") becomes an extra reply with no old line and problem "no review verdict". That sends an otherwise valid pair back with RETRY. Fix: attach a trailing STATUS or EVIDENCE line to the previous reply, or ignore a trailing part that has no old line unless its status is blocked. (no rule)
3. minor feature_flow/conductor/replies.py (section_after): CONTRACT_LINE stops at any line that begins with "STATUS:", "EVIDENCE:" or "ASK:", whatever follows. A flush-left prose line like "ASK: who owns this?" inside a ## Question or ## Why section ends the section early and cuts the text. The ticket asked for this stop, so the finding is only that the pattern is looser than the parser's (_STATUS and _ASK check their values). Consider using the same strict patterns. (no rule)

Old-style behaviour for the review, ask (RULING lines) and decide paths is otherwise kept, and the log events and the pair_verdict rule are unchanged. No file under tests/py/golden/ changed.

REVIEW: FAIL
SPEC
- `python3 -m unittest discover -s tests/py -p "test_contract.py"` prints OK: MET - I ran it: 27 tests, OK.
- Old-style replies recorded as before (review, ask with RULING, decide, golden, package tests pass; no file under tests/py/golden/ changes): MET (conductor) - conductor ran the 7 check commands and all passed; `git diff --stat 402223d..a051b87 -- tests/py/golden` is empty. I read the diff and found no old-style reply path that now records differently (same last-match rule, same anchors, same VERDICT/ANSWER patterns, same pair_verdict input, same Stop text and reason limit in block_decide).
- scope: OK - range 402223d..a051b87 (END is HEAD) changes only contract.py (new), replies.py, phases/review.py, phases/ask.py, block_decide.py, tests/py/test_contract.py, plus the ticket, plans/agent-contract/map.md and learnings.md, which the author commits with each ticket. VERDICT, ANSWER and section_after stay importable from replies.py. Renderers are left out, as the ticket allows.
- test first: OK - commit 1eb7093 added the failing test (conductor saw it fail); the new tests need contract.py and the new RETRY texts, so they fail without the production change.

Compatibility notes (not failures):
- Fenced lines are now ignored, so an old-style reply whose verdict sits inside a code fence, or after a stray unclosed ``` line, is no longer read. The ticket and spec call for this ("fenced lines not read"), so I do not fail it. It is a behaviour change for existing consumers: such a reply now gets RETRY no review verdict where it was recorded before.
- On a disagreement or blocked reply the reviewer's LEVEL: lines are dropped (asked = 0), so a LEVEL: 3 on that reply is not applied until the retry. The retry carries it again; no unsafe path.

LEVEL: 3 stands (the change edits the conductor's own code, which is boundary level); no raise needed.

REVIEW: PASS
