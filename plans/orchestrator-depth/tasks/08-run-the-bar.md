# Run the bar and the acceptance tests, and record the results

Type: task
Status: resolved
Blocked by: 07
Test first: no
Level: 1
Floor: allow flow-edit
Builder: docs
Touches: .feature-flow/state/draft/orchestrator-depth/tasks/08-run-the-bar.md

This ticket changes no file but its own Answer. It runs the proof of the bar (spec.md, Goal and the bar) once every other ticket is resolved, and records what the commands printed.

- Run `bash tests/run.sh` (about 11 minutes) and copy its last lines into the Answer.
- Run the Acceptance line of commands.md, `python3 -m unittest discover -s plans/orchestrator-depth/acceptance -v`, and copy its last lines into the Answer.
- Resolve the ticket with both results written down, whether or not they passed (a failure is reported by the conductor's own acceptance run and the final review, not fixed here).

## Not in this ticket

- Any fix to code, tests or docs: a failure is recorded, not repaired.

## Done when

- The Answer holds the last lines of `bash tests/run.sh` (with the `failed` count; it is long, so not in the check block) and of the acceptance command.
- The acceptance command ran all 48 tests: it prints `Ran 48 tests` (its exit code is not checked here; the 2 ruled-wrong tests may still fail until the tester changes them).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s plans/orchestrator-depth/acceptance -v || true
prints Ran 48 tests
```

## Reference

- spec.md § Goal and the bar; commands.md (`Test:`, `Acceptance:`)

## Answer

- **Built**: no file changed but this ticket.
- **Proof**:
  - `bash tests/run.sh` last lines: `  ok    and TESTFIRST-FAIL in the log` then `467 passed, 0 failed`. The bar passes. No test_blocks_mcp failure appeared (no "mcp" line in the output).
  - `python3 -m unittest discover -s plans/orchestrator-depth/acceptance -v` ended `Ran 48 tests in 95.836s` / `FAILED (failures=2)` (exit 1, no `OK`). The two failures are the known ones in test_story_1_level_3_tickets_share_the_story_build.py, ruled TEST WRONG by the product owner (ticket 01 `## Consulted`): `test_a_level_3_ticket_outside_any_story_is_built_alone_with_its_own_review` and `test_the_checklist_names_a_ticket_with_a_sensitive_path`. The other 46 passed.
  - The "prints OK" bullet is therefore not met as written; it is recorded, not repaired, as the ticket says.
- **Decisions**: resolved with both results written down, as the ticket asks.  The acceptance command was re-run at HEAD 0b77538 (same 2 failures); the `467 passed, 0 failed` bar result is from the earlier run at this same code (no code changed since).
- **Shortcuts taken**: none
- **For later tickets**: none. The conductor's own acceptance run and final review judge the 2 TEST WRONG failures.

Handoff: bar is 467 passed, 0 failed; acceptance is 46 of 48 passing, the 2 failures being the product-owner-ruled TEST WRONG tests in test_story_1_*.py.

## Review findings (round 1, checkpoint, done when)

its Done when checks failed at the checkpoint, with every ticket since the last one built.

$ python3 -m unittest discover -s plans/orchestrator-depth/acceptance -v
  wanted: exit 0 and output containing 'OK'
  got: exit 1
  the last lines of its output:

    FEATURE
    - tickets met: <NN, NN, ...> | NOT MET: <NN: the bullet>
    1. blocker|major|minor <file> (ticket NN): <finding> - <what to change>

    STATUS: done
    EVIDENCE: <the command you ran and what it printed>
    REVIEW: PASS

The indentation above only marks where the template starts and stops. Write your own report flush left, as plain text, and **do not wrap it in a code fence**.

`STATUS: fail` goes with `REVIEW: FAIL`; if you cannot finish, end `STATUS: blocked` with the reason on `EVIDENCE:`. The last line of your whole reply must be exactly `REVIEW: PASS` or `REVIEW: FAIL`, flush left, with nothing after it. The flow takes the last line that matches `^REVIEW: (PASS|FAIL)[[:space:]]*$`, so a decorated verdict line is not found and counts as no verdict.

`PASS` only if every ticket is met and there is no `blocker` or `major` finding. `minor` findings are listed but do not fail the review. When in doubt, fail it and say why.

---

## Do and don't

Do:
- End your reply with these lines, flush left, nothing after them: `STATUS: done | fail | ask | blocked`, `EVIDENCE: <the command you ran and what it printed>`, `ASK: <role>` (only with STATUS: ask), `REVIEW: PASS`, `REVIEW: FAIL`.
- Put the command you ran and what it printed on the `EVIDENCE:` line.
- Write `MET (conductor)` only for a Done when bullet a conductor note says passed (the gate or the ticket's check block) at the commit you review. To ask, put the question under `## Question` and end `STATUS: ask`, `ASK: <role>`, `REVIEW: ASK <role>`.

Don't:
- Run a conductor command (`start`, `next`, `prompt`, `verdict`, `reset`, `resume`, `fast`, `mode`, `propose`, `decide`, `plan-accept` and the rest of `scripts/flow.py`, `scripts/flow-trust.py`, `feature-flow resume`, `feature-flow blocks propose`): only the orchestrator, the session that started you, runs them, and a second caller breaks the run's state.
- Set a ticket's `Status:` to `parked`, `wontfix` or a waiting word, or write text that tells anyone to: the conductor treats every status but `resolved` as unfinished and hands the build out again.
- Edit a file or commit: your reply is your only output.

Your task: review the whole feature `f` (feature pass), from commit `b43faad996d2ff1c84a6d7b729eb6bb947a5e19a` to HEAD. The plan is in `plans/f`. These tickets were built in fast mode without a review of their own: 01, 02, 03.
Run `git log` and `git status` yourself before you start: a git snapshot taken when your session began can be stale.
Do not edit any file or create a commit. Your final reply must end with these lines, flush left, in this order: `STATUS: done | fail | ask | blocked`, `EVIDENCE: <the command you ran and what it printed>`, `ASK: <role>` (only with STATUS: ask), and last, exactly `REVIEW: PASS` or `REVIEW: FAIL`.
The conductor notes: the conductor ran the full gate and each of these tickets' Done when checks at HEAD, and they passed; each ticket also passed the floor guard and the footprint check as it was built. read the combined diff for what those checks cannot see. this is a checkpoint, not the end: tickets not built yet are not part of this review, so do not report what they will add
The conductor notes: the conductor's gate ran the whole Test command (`"/usr/local/bin/python3" -c "import glob, sys; open(r'/tmp/tmpyu99wetd/full-runs.txt', 'a').write('x'); sys.exit(1 if glob.glob('w*/bad.txt') else 0)"`) at commit 9f1a6a03683c and it passed: count a Done when bullet that asks for the Test command, or a part of it, to pass as MET (conductor)
The conductor notes: this is the review of story `s1`, not of the whole feature: only its tickets are in scope

----------------------------------------------------------------------
Ran 48 tests in 103.418s

FAILED (failures=2)
