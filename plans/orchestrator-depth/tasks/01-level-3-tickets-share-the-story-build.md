# Let a level 3 ticket stay in its story's build, with a strict story review and a checklist

Type: task
Status: open
Blocked by: —
Test first: yes
Level: 3
Story: level-3-stories
Floor: allow flow-edit
Builder: backend
Acceptance: python3 -m unittest discover -s plans/orchestrator-depth/acceptance -p "test_story_1_*.py" -v
Touches: feature_flow/conductor/storylevel.py, feature_flow/conductor/stories.py, feature_flow/conductor/schedulers/batch.py, feature_flow/conductor/phases/build.py, feature_flow/conductor/policy/review.py, tests/py/test_story_drive.py, tests/py/test_story_review.py, tests/py/test_policy.py

Today a level 3 ticket is built alone, in three places. This ticket takes each out, for tickets that belong to a story (spec.md, Story 1 and Decisions).

- **`stories.rest`** in `feature_flow/conductor/stories.py`: drop the two `level_of(...) >= 3` exclusions (the first ticket's and each later one's). Keep the `alone` exclusion and the blocked-by rule. Its `level_of` argument stays only if something still needs it (otherwise remove it and the lambda in `BatchScheduler.story_for`).
- **`BatchScheduler.judge_batch`** in `feature_flow/conductor/schedulers/batch.py`: the failure `a batch cannot defer its review, so build it alone` for `c.measure_level() >= 3` applies only to a ticket that is in no story (a fast-mode batch). A story ticket that measures level 3 is recorded for its story (see the checklist below) and passes the per-ticket checks as any other.
- **`Build.judge`** in `feature_flow/conductor/phases/build.py` and **`policy.review.after_checks`**: a level 3 ticket that is in a story (`stories.of(...)` is not None) and is built alone (the last open ticket of its story) defers its review like a level 2 ticket, and does not run its own full gate and Done when (the `ws.checkpointing() and level >= 3` branch): the story's end runs them. A level 3 ticket in no story keeps both. Give `after_checks` a keyword (for example `story=False`) rather than reading state in the pure function.
- **The story's depth and checklist** in `stories.begin_review`, `stories.notes` and `stories.pair`: a story's level is the highest level of its tickets (declared: `Level: 3`, `Review: full`, `Type: convert` through `policy.levels.declared`; measured: a `Sensitive:` path in a ticket's diff, recorded in a run-state key when `judge_batch` or `Build.judge` measures it). When the story has a level 3 ticket, `story_review` takes depth `strict` if the planned depth is `light` or `lightest` (a planned `none` stays `none`, the final review is its review; the floor is spec.md's Story 4), and `stories.notes` adds to both reviewers of the pair one checklist line per level 3 ticket: its number, why it is level 3 (the reason `levelcalc.base_level` or `policy.levels.describe` already words), and the instruction to probe it as a hostile caller, as the review guide says for level 3. It logs `STORY-LEVEL3 <story> <numbers>` once when the review starts.
- Tests, each failing first. `tests/py/test_story_drive.py`: replace `test_a_level_3_ticket_of_a_story_is_built_alone` by one where a 3 ticket story with a middle `Level: 3` ticket is one `BUILD` whose prompt lists all three, with `STORY-BUILD s1 3` and no `REVIEW` before the story's end; update `open_tickets_of` (it skips `Level: 3`); add a level 3 ticket outside any story that is still built alone. `tests/py/test_story_review.py`: a story planned `light` with a level 3 ticket is reviewed as a pair, and the prompt names the ticket and its reason; a planned `strict` one the same; a `Sensitive:`-measured one too. `tests/py/test_policy.py`: `after_checks` with the new keyword defers at level 3.

`stories.py` is 195 lines and `batch.py` 227: stay under 400 (`test_conductor_package.py`); put anything long in a new module `feature_flow/conductor/storylevel.py`.

## Not in this ticket

- The `depth` command and the floor that keeps a level 3 story at `light` or above after a change: ticket 04 (this ticket only sets `strict` at the review's start).
- The handoff note and a fresh builder's prompt: ticket 02. Rebuilding from the failing ticket: ticket 03.
- Parallel lanes for stories (still refused).

## Done when

- `test_story_drive.py` and `test_story_review.py` and `test_policy.py` print `OK`, and the first holds a test where a story with a level 3 ticket is one `BUILD` with `STORY-BUILD s1 3` in the log.
- The review of a story planned `light` that holds a level 3 ticket is a pair (the `REVIEW` line ends `pair`), and each prompt names the level 3 ticket and why.
- A level 3 ticket outside a story is still built alone with its own review.
- `test_conductor_package.py` and `test_batch_drive.py` print `OK`.

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_story_drive.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_story_review.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_policy.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_batch_drive.py"
prints OK
```

## Reference

- spec.md § Story 1, Design, Decisions (level 3 story, level 3 alone)
- `feature_flow/conductor/stories.py` (`rest`, `begin_review`, `notes`), `feature_flow/conductor/schedulers/batch.py` (`story_for`, `judge_batch`), `feature_flow/conductor/phases/build.py` (`judge`), `feature_flow/conductor/policy/review.py` (`after_checks`), `feature_flow/conductor/levelcalc.py`, `tests/py/test_story_drive.py` (`setup`, `finish`, `drive`)

## Answer

