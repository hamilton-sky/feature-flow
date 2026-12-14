# Leave a handoff note per ticket, give a fresh story builder the notes, and read a ticket's status from its header

Type: task
Status: resolved
Blocked by: 01
Test first: yes
Level: 3
Story: level-3-stories
Floor: allow flow-edit
Builder: backend
Acceptance: python3 -m unittest discover -s plans/orchestrator-depth/acceptance -p "test_story_[27]_*.py" -v
Touches: guides/build.md, feature_flow/conductor/stories.py, feature_flow/conductor/schedulers/batch.py, feature_flow/conductor/repair.py, feature_flow/plan/tickets.py, tests/py/test_story_drive.py, tests/py/test_recovery.py, tests/py/test_prompts.py, feature_flow/conductor/checkpoint.py, tests/py/test_story_review.py

Two things that both read a ticket's own text: the handoff note (spec.md, Story 2) and the status of a ticket whose text holds findings (Story 7).

- **The note.** In `guides/build.md`, Step 9 (Resolve) adds one bullet after **For later tickets**: end the Answer with one line `Handoff: <what is done; what the next ticket of the story needs to know>`, one or two sentences. A test in `tests/py/test_prompts.py` pins that the build prompt text holds `Handoff:`.
- **The prompt.** `stories.handoffs(c, story_name)` (new, in `stories.py`): the `Handoff:` line of each resolved ticket of the story, in number order, as `[(number, text)]`, with `no handoff note` for a resolved ticket that has none (read from the ticket's `## Answer` only, the last `Handoff:` line in it). `BatchScheduler.batch_note` for a story adds, before the list of tickets to build, a paragraph `Resolved tickets of this story, with the note each left:` and one line per resolved ticket. Nothing is added when no ticket of the story is resolved. A fresh builder already starts at the first open ticket (`SerialScheduler.pick_ticket` takes the first ready one), so no scheduling changes: test that, with the first ticket resolved before `start`.
- **The status.** `tickets.status(path)` reads the first `Status:` line in the first 20 lines; `repair.resolved_changed` reads the whole text with a multiline, case-insensitive pattern, so a reviewer's `STATUS: done` inside `## Review findings` counts as resolved and any repair of that ticket is refused. Add `tickets.status_of_text(text)` (the same rule as `status`, on a string, `status` calls it) and use it in `resolved_changed`; also use it for the two copies of the same pattern in `checkpoint.ticket_ends` and `BatchScheduler.ticket_ends` (they already cut to 20 lines, so only the shared helper changes).
- Tests, each failing first. `tests/py/test_story_drive.py`: with ticket 01 of a 3 ticket story resolved and carrying `Handoff: db table added`, the `BUILD` line names ticket 02 and its prompt holds that line and the story name; a resolved ticket with no note shows `no handoff note`. `tests/py/test_recovery.py`: a repair of a plan whose open ticket has a `## Review findings` section with `STATUS: done` passes `repair-check` and the committed-repair check; a repair that edits a ticket resolved by its header is still refused.

## Not in this ticket

- Rebuilding from the failing ticket: ticket 03. The story's level 3 handling: ticket 01.
- A note format the conductor validates (`Handoff:` missing is not an error).
- Changing the Answer of an already resolved ticket in a finished plan.

## Done when

- `test_story_drive.py`, `test_recovery.py` and `test_prompts.py` print `OK`.
- The build guide Step 9 names the `Handoff:` line: `grep -q "Handoff:" guides/build.md` exits 0.
- `python3 -c "from feature_flow.plan import tickets; print(tickets.status_of_text('Status: open\n\n## Review findings\n\nSTATUS: done\n'))"` prints `open`.

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_story_drive.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_recovery.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_prompts.py"
prints OK
$ grep -q "Handoff:" guides/build.md
exit 0
$ python3 -c "from feature_flow.plan import tickets; print(tickets.status_of_text('Status: open\n\n## Review findings\n\nSTATUS: done\n'))"
prints open
```

## Reference

- spec.md § Story 2, Story 7
- `guides/build.md` (Step 9), `feature_flow/conductor/schedulers/batch.py` (`batch_note`), `feature_flow/conductor/repair.py` (`resolved_changed`, `committed`), `feature_flow/plan/tickets.py` (`status`), `tests/py/test_recovery.py`

## Answer

- **Built**: `guides/build.md` (Step 9 bullet **Handoff**); `feature_flow/conductor/stories.py` (`handoffs`, `handoff_text`); `feature_flow/conductor/schedulers/batch.py` (`batch_note` puts the paragraph first for a story; `ticket_ends` uses `status_of_text`); `feature_flow/conductor/phases/build.py` (a story ticket built alone gets the same paragraph appended to its prompt); `feature_flow/plan/tickets.py` (`status_of_text`, `status` calls it); `feature_flow/conductor/repair.py` (`resolved_changed` uses it); tests in `tests/py/test_story_drive.py` (`finish(..., handoff=)`, 3 tests), `tests/py/test_recovery.py` (`RepairWithFindings`, 3 tests), `tests/py/test_prompts.py` (1 test). The failing-test commit is `0c0601c`.
- **Proof**: `test_story_drive.py` 14 tests OK, `test_recovery.py` 43 tests OK, `test_prompts.py` 17 tests OK; `grep -q "Handoff:" guides/build.md` exit 0; `tickets.status_of_text('Status: open\n\n## Review findings\n\nSTATUS: done\n')` prints `open`. Also OK: `test_story_review.py` (16), `test_checkpoint_drive.py` (12), `test_conductor_package.py` (6), the story 2 and 7 acceptance tests (6 tests, OK), Smoke. Before the change 3 drive tests and 2 recovery tests and 1 prompt test failed.
- **Decisions**: the paragraph reads `Story `<name>`.` then `Resolved tickets of this story, with the note each left:` then `- NN: Handoff: <text>` or `- NN: no handoff note`; the story name line makes the name come before the notes. A fresh builder is usually a build of one ticket (the batch is not set), so the paragraph is also appended in `Build.prompt` for a single story ticket. `handoffs` reads only the text after `## Answer`, the last `Handoff:` line.
- **Shortcuts taken**: none.
- **Review fixes**: none (no findings).
- **For later tickets**: I did not touch `feature_flow/conductor/checkpoint.py` (not in Touches, so it would be a second extra file): its `ticket_ends` still has the same 20-line regex, which already behaves like `status_of_text`; ticket 03 (which touches checkpoint.py) may swap it for `tickets.status_of_text(text) in tickets.DONE` and drop the then unused `import re` if nothing else uses it. When a story ticket is built after a partial batch, the earlier tickets of the story stay resolved and show up in this paragraph.

Extra file: feature_flow/conductor/phases/build.py - a story ticket built alone (no batch) takes its prompt from `ticket_prompt`, which has no place for the note, and the acceptance test needs the note at the last ticket of a story.

- **Review fixes**: footprint finding (round 1, latest): `checkpoint.py` and `tests/py/test_story_review.py` were changed by ticket 03's commits, which count in this range. The plan repair (commit 3863e14) added both to this ticket's Touches, so they are no longer outside it; I made no code change. Re-ran the check block: test_story_drive.py (15 tests) OK, test_recovery.py (43) OK, test_prompts.py (17) OK, `grep -q "Handoff:" guides/build.md` exit 0, `status_of_text(...)` prints `open`. The only remaining extra file is the one named above.
- **Footprint finding (round 1)**: this is the only path outside Touches, and it is named in the line above as the one extra file; the plan did not need to change.

Re-checked after the plan repair: the check block passes again (test_story_drive.py 15, test_recovery.py 43, test_prompts.py 17 OK; grep exit 0; status_of_text prints `open`).

Handoff: Handoff notes are read by `stories.handoff_text` (batch prompt and single story ticket prompt) and `tickets.status_of_text` is the shared status rule; ticket 03 can reuse `status_of_text` in `checkpoint.ticket_ends`.

## Review findings (round 1, footprint check)

the build changed paths outside the ticket's `Touches:` line (guides/build.md feature_flow/conductor/stories.py feature_flow/conductor/schedulers/batch.py feature_flow/conductor/repair.py feature_flow/plan/tickets.py tests/py/test_story_drive.py tests/py/test_recovery.py tests/py/test_prompts.py): feature_flow/conductor/phases/build.py. tickets run side by side because their Touches do not overlap, so change only what Touches names. if the ticket cannot be done inside it, say so in the Answer and stop: the plan has to change, not the footprint. one file the ticket truly needs (a test that pins the old behaviour, a generator) may be named in the Answer as `Extra file: <path> - <why>`, when it is the only one

## Review findings (round 1, footprint check)

the build changed paths outside the ticket's `Touches:` line (guides/build.md feature_flow/conductor/stories.py feature_flow/conductor/schedulers/batch.py feature_flow/conductor/repair.py feature_flow/plan/tickets.py tests/py/test_story_drive.py tests/py/test_recovery.py tests/py/test_prompts.py): feature_flow/conductor/checkpoint.py, feature_flow/conductor/phases/build.py, tests/py/test_story_review.py. tickets run side by side because their Touches do not overlap, so change only what Touches names. if the ticket cannot be done inside it, say so in the Answer and stop: the plan has to change, not the footprint. one file the ticket truly needs (a test that pins the old behaviour, a generator) may be named in the Answer as `Extra file: <path> - <why>`, when it is the only one

## Rebuild

ticket 01 failed (acceptance tests); this ticket was built on it and is built again

## Answer (reopen note)

Reopened only because the story-end acceptance check failed on ticket 01 (two tests ruled TEST WRONG, the tester fixes them) and ticket 03's rule reopens every later ticket of the story. No code change. Re-ran the check block: test_story_drive.py (15 tests) OK, test_recovery.py (43) OK, test_prompts.py (17) OK, `grep -q "Handoff:" guides/build.md` exit 0, `status_of_text(...)` prints `open`.

Handoff: unchanged: code of ticket 02 is as built; only the story rebuild reopened it.
