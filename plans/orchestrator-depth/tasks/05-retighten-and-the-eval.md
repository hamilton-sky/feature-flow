# Put a failing lightened story back to its planned depth, and count depth in the eval

Type: task
Status: open
Blocked by: 04
Test first: yes
Level: 3
Story: depth-command
Floor: allow flow-edit
Builder: backend
Acceptance: python3 -m unittest discover -s plans/orchestrator-depth/acceptance -p "test_story_5_*.py" -v
Touches: feature_flow/conductor/depth.py, feature_flow/conductor/stories.py, feature_flow/conductor/checkpoint.py, feature_flow/conductor/schedulers/batch.py, feature_flow/conductor/phases/final.py, feature_flow/commands/eval_counts.py, feature_flow/commands/evaluate.py, tests/py/test_depth.py, tests/py/test_evaluate.py

The re-tighten and the eval (spec.md, Story 5).

- **`depth.retighten(c, story, source)`** (in `depth.py`): when the story's depth in force differs from its planned one, set the `story_depth` pair back to the planned depth and log `DEPTH <story> <from>-><to> re-tighten: <source>`; when it is already the planned depth, do nothing and log nothing. `source` is one of `quick check`, `full run`, `story review`, `acceptance`.
- **Where it is called**, one call each, with the story of the failing ticket: a story ticket's quick check or other per-ticket check failing (`BatchScheduler.judge_batch`'s failure branch, and the send-back of a story ticket built alone in `Build.judge`); the story-end full run, Done when or ticket acceptance failing (`checkpoint.run`'s three `reopen` paths); a failing story review (`stories.failed`); the final acceptance failing (`feature_flow/conductor/phases/final.py`, where `ACCEPT-FAIL` is logged): every story whose depth differs from its planned one. A failure outside a story changes nothing.
- **The eval.** `eval_counts.counts` (events only) gains `depth_retightens` (the `DEPTH` events whose reason starts `re-tighten:`) and `level3_stories` (the `STORY-LEVEL3` events). `evaluate.py` adds `depth_changes` to `totals`: a list of `{story, from, to, reason}` read from the `DEPTH` events' detail (`<story> <from>-><to> <reason>`), in log order, re-tightens included; `[]` and zeros for a run without any. `eval_counts.line` shows `depth changes N (re-tightened M), stories with a level 3 ticket K` when any is non zero, and the line for a run with none is what it is today. Read what the log keeps: `report.py`'s row is `(ticket, event, detail)`; check how `evaluate.py` splits an event name from its detail before relying on the detail text.
- Tests, each failing first. `tests/py/test_depth.py` (new in ticket 04, extended here): a story lightened to `light` whose quick check fails is `strict` again with the `DEPTH ... re-tighten: quick check` line, and is rebuilt; the same for a red full run, a failing story review and a failing final acceptance; a story that was never lightened logs no `DEPTH`. `tests/py/test_evaluate.py`: `totals` holds `depth_changes`, `depth_retightens`, `level3_stories` from a log with those events, and none of them changes another total for a log without them.

`depth.py` stays under 400 lines; `checkpoint.py` (177) and `batch.py` (227) get at most a call each.

## Not in this ticket

- Rebuilding onward from the failing ticket: ticket 03 (this ticket adds one call beside its changes).
- The `depth` command and the floor: ticket 04. `drive --depth`: ticket 06.
- Other eval fields, the report command or `docs/` (ticket 07).

## Done when

- `test_depth.py` and `test_evaluate.py` print `OK`, with a re-tighten test for each of the four sources.
- `test_story_drive.py`, `test_story_review.py` and `test_checkpoint_drive.py` print `OK` (the calls change nothing for a story that was not lightened).
- `test_conductor_package.py` prints `OK`.

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_depth.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_evaluate.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_story_drive.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_story_review.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_checkpoint_drive.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
```

## Reference

- spec.md § Story 5, Design (log events)
- `feature_flow/commands/eval_counts.py`, `feature_flow/commands/evaluate.py` (the run counts), `feature_flow/commands/report.py` (log rows), `feature_flow/conductor/phases/final.py`, `tests/py/test_evaluate.py`

## Answer

