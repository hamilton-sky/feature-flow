# Leave a handoff note per ticket, give a fresh story builder the notes, and read a ticket's status from its header

Type: task
Status: open
Blocked by: 01
Test first: yes
Level: 3
Story: level-3-stories
Floor: allow flow-edit
Builder: backend
Acceptance: python3 -m unittest discover -s plans/orchestrator-depth/acceptance -p "test_story_[27]_*.py" -v
Touches: guides/build.md, feature_flow/conductor/stories.py, feature_flow/conductor/schedulers/batch.py, feature_flow/conductor/repair.py, feature_flow/plan/tickets.py, tests/py/test_story_drive.py, tests/py/test_recovery.py, tests/py/test_prompts.py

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

