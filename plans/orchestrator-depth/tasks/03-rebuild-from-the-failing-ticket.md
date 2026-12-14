# Rebuild a failing story from the failing ticket onward

Type: task
Status: resolved
Blocked by: 02
Test first: yes
Level: 3
Story: level-3-stories
Floor: allow flow-edit
Builder: backend
Acceptance: python3 -m unittest discover -s plans/orchestrator-depth/acceptance -p "test_story_3_*.py" -v
Touches: feature_flow/conductor/storylevel.py, feature_flow/conductor/stories.py, feature_flow/conductor/checkpoint.py, tests/py/test_story_review.py, tests/py/test_story_drive.py, feature_flow/conductor/buildchecks.py

Today a failed story review (`stories.failed`) or a failed story-end run (`checkpoint.run` -> `checkpoint.reopen`) reopens one ticket. Make it that ticket and every later ticket of the same story (spec.md, Story 3 and Decisions).

- In `stories.failed` and in `checkpoint.run`'s story path (the gate blame, a Done when failure, a ticket acceptance failure), after the named ticket is reopened with the findings, every later ticket of its story that is resolved is reopened too: `Status: open` (`tickets.set_open`), one appended section `Rebuild` saying `ticket <NN> failed (<source>); this ticket was built on it and is built again`, committed in the same commit as the first ticket's reopen where `checkpoint.reopen` allows it (else one commit each). They leave the `deferred` list like the first one. A failure at the story's last ticket reopens only that ticket.
- `checkpoint.reopen` adds the reopened ticket to `no_batch` ("built alone"). For a story ticket do not: `stories.rest` leaves a `no_batch` ticket out of the build, which would split the story back into single builds. A ticket outside a story keeps `no_batch`.
- The round counter counts the failure once: `checkpoint_round` goes up by one per failure, not per reopened ticket, and the limit stop is unchanged.
- The next `BUILD` starts at the lowest reopened ticket and its prompt lists the later reopened ones (`stories.rest` as ticket 01 left it). A ticket resolved before the failing one is untouched.
- Tests, each failing first, in `tests/py/test_story_review.py` (a review failure naming the second ticket of 3: the second and third open, the first resolved, one `BUILD` for the second listing the third, `checkpoint_round` 1; a finding naming no ticket reopens the last only) and `tests/py/test_story_drive.py` (the full run failing at the second ticket's end: second and third reopened, one build; failing at the third: only it). Update the existing tests there that expect the old single reopen (`test_a_failed_review_reopens_the_named_ticket_and_the_story_runs_again`, `test_a_red_full_run_reopens_the_ticket_whose_end_fails_it`).
- **A reopened story ticket keeps its test-first pass** in `feature_flow/conductor/buildchecks.py` and `feature_flow/conductor/checkpoint.py`. When a story failure (story review fail, story-end full run fail, acceptance fail) or a footprint send-back reopens a story ticket whose test-first check already passed in this run, the rebuild keeps that pass instead of running test-first again from a new start. Today the new start is after the ticket's failing-test commit, so the check stops with `TESTFIRST-LOST-START`, and `resume` then counts later tickets' commits as the reopened ticket's. Log a stable line `TESTFIRST-KEPT <ticket>`. Test, failing first, in `tests/py/test_story_drive.py`: a reopened story ticket whose test-first passed earlier is not stopped by `TESTFIRST-LOST-START` and the log holds `TESTFIRST-KEPT`.

`checkpoint.py` is 177 lines and `stories.py` 195 (limit 400 each); put a helper longer than about 20 lines in `feature_flow/conductor/storylevel.py` (new, if ticket 01 did not make it), else in `stories.py`.

## Not in this ticket

- Re-tightening a lightened story after the failure: ticket 05 (it adds one call at these same places).
- A failure outside a story (the checkpoint of a plan without stories reopens one ticket, as now).
- Changing what the reviewer or the gate checks.

## Done when

- `test_story_review.py` and `test_story_drive.py` print `OK`, with the tests above among them.
- `test_checkpoint_drive.py` prints `OK` (a plan without stories reopens one ticket as before).
- `test_conductor_package.py` prints `OK`.
- A reopened story ticket whose test-first check passed earlier in this run is not stopped by `TESTFIRST-LOST-START`: the rebuild logs `TESTFIRST-KEPT`, and `test_story_drive.py` has a test for it and prints `OK`.

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_story_review.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_story_drive.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_checkpoint_drive.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
```

## Reference

- spec.md § Story 3, Edge cases, Decisions (rebuild)
- `feature_flow/conductor/stories.py` (`failed`, `rest`), `feature_flow/conductor/checkpoint.py` (`reopen`, `run`), `tests/py/test_story_review.py`

## Answer

Rebuild after the story-end failure (new scope bullet: a reopened story ticket keeps its test-first pass). The earlier reopen work below stays as built.

- **Built (this pass)**: `feature_flow/conductor/buildchecks.py` (new `kept(c)`, called first in `TestFirst.run` after the test-first wanted check; 395 lines): when the run log has a `TESTFIRST-PASS` for this ticket and its failing-test commit (`proof.test_commit`) is an ancestor of the new base, it logs `TESTFIRST-KEPT <ticket>` and the check passes without running; otherwise the check is as before, so a real lost start still stops with `TESTFIRST-LOST-START`. `tests/py/test_story_drive.py`: new `test_a_reopened_story_ticket_keeps_its_test_first_pass`, and `setup` got a `first=()` argument (tickets with `Test first: yes`) and a Test command that is also red where `tests/red.txt` exists without `w*/code.txt`. Failing-test commit `69e4f99` (failed with `TESTFIRST-FAIL`, `TESTFIRST-LOST-START`, `STOP`).
- **Proof (this pass)**: `test_story_drive.py` 16 tests OK; `test_story_review.py` OK; `test_checkpoint_drive.py` OK; `test_conductor_package.py` OK; `test_buildchecks.py` 19 OK; `test_proof.py` 53 OK; Smoke OK.
- **Decisions (this pass)**: no change in `checkpoint.py` was needed: every reopen path (story review, story-end run, acceptance, footprint send-back) ends in a build whose test-first check runs through `TestFirst.run`, so the one place is the check. The pass is read from the run log, not new state. The conductor's `resume` was not touched.
- **Shortcuts taken (this pass)**: the keep is by ticket number from the run log: a log that was reset keeps no pass, so the old stop applies.

Earlier answer:

- **Built**: `feature_flow/conductor/stories.py` (`reopen_after`: later resolved tickets of the story get a `Rebuild` section and `Status: open`); `feature_flow/conductor/checkpoint.py` (`reopen` calls it, commits the first ticket and the later ones in one commit with `git.commit_paths`, removes all of them from `deferred`, and adds to `no_batch` only a ticket outside a story); tests in `tests/py/test_story_review.py` and `tests/py/test_story_drive.py`. The failing-test commit is `9c481b3`. `stories.failed` needed no change: it goes through `checkpoint.reopen`, so the story review, the gate blame, a Done when failure and a ticket acceptance failure all share the one place. No new `storylevel.py` code was needed.
- **Proof**: `test_story_review.py` 16 tests OK, `test_story_drive.py` 15 tests OK, `test_checkpoint_drive.py` 12 tests OK, `test_conductor_package.py` 6 tests OK; the story 3 acceptance tests (5) OK; Smoke OK. Before the change 3 of the new or updated tests failed.
- **Decisions**: the round counter is untouched (`reopen` counts one round per call, and the later tickets are reopened inside that call). The `Rebuild` text is `ticket <NN> failed (<source>); this ticket was built on it and is built again`, where source is `story review of <name>` for a review and the checkpoint source (`gate`, a Done when or acceptance source) otherwise. A story ticket is recognised by `stories.of`, which needs `stories.active` (gate on).
- **Shortcuts taken**: none.
- **Review fixes**: none (no findings).
- **For later tickets**: ticket 05 adds its re-tighten call in `checkpoint.reopen` (both failure paths go through it) and in `stories.failed`; the existing tests `test_a_failed_review_reopens_the_named_ticket_and_the_story_runs_again` (renamed) and `test_the_rounds_are_counted_per_story`/`test_the_round_limit_stops_the_run` in `test_story_review.py` now finish ticket 03 as well. I did not replace the 20-line Status regex in `checkpoint.ticket_ends` with `tickets.status_of_text` (ticket 02 left it; it behaves the same).

Handoff: A reopened story ticket whose test-first passed earlier in the run logs `TESTFIRST-KEPT <ticket>` and is not stopped by `TESTFIRST-LOST-START` (`buildchecks.kept`). A failed story review or story-end run now reopens the failing ticket and every later resolved ticket of its story in `checkpoint.reopen`, in one commit and one round; ticket 05 can hook its re-tighten into `checkpoint.reopen` and `stories.failed`.

## Rebuild

ticket 01 failed (acceptance tests); this ticket was built on it and is built again
