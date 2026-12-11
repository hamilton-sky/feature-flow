# Give the build and review prompts the step's context

Type: task
Status: open
Blocked by: 01, 03
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Builder: backend
Acceptance: python3 -m unittest discover -s plans/agent-context/acceptance -p "test_story_1_*.py" -v
Touches: feature_flow/conductor/phases/base.py, feature_flow/conductor/phases/build.py, feature_flow/conductor/phases/final.py, tests/py/test_step_context_build_review.py (new)

Wire the context of the builder and the reviews into the prompts the conductor hands out (spec.md, Stories 1 and 2).

- `phases/base.ticket_prompt(ws, word, notes)`: pass `context=` into `prompts.build` (in the `build(notes, retry)` closure, so a retry, a lane and the lane's second call all carry it). For `word == "build"` it is `step_context.of(ws, "build")`. For a review word (`review`, `review-quality`, `review-single`) it is `step_context.of(ws, "review", key)` where `key` is the step id in `block_targets.extra(ws)["step"]` when an extra review is parked, else `None`.
- `Build.prompt` in `feature_flow/conductor/phases/build.py`: the batch branch calls `prompts.build(...)` itself; give it the same `context=step_context.of(ws, "build")`.
- `Final.prompt` in `feature_flow/conductor/phases/final.py`: pass `context=step_context.of(ws, "feature-review")` to `prompts.feature_review`.
- A session without an approved version 3 flow, or a step without a context, gets today's text (`of` returns `""`).
- Tests (new file; build the session the way `tests/py/test_interpreter_ticket.py` and `tests/py/test_golden_flow.py` do, with an approved `flow.json` made from `mode_flow_v3` with a context set in place): the BUILD prompt of ticket 01 holds the heading and the text, after the guide and before `Your task:`; the same after a send-back (retry) and for a lane; a batch prompt (fast mode) holds it once; the REVIEW prompt holds the `ticket-review` context, the pair's spec and quality prompts each hold it; an extra review appended with its own context uses its context and not `ticket-review`'s; the feature review prompt holds `feature-review`'s context; with no `flow.json` and with a flow without a context each prompt equals the prompt of the same session without `flow.json`, byte for byte.

The only skip allowed in this ticket is the optional-extra guard, `@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")` (or the same for `mcp`); any other skip is a finding.

## Not in this ticket

- The ASK, scout and TEST prompts: ticket 05.
- The pure section and builders: ticket 03.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_step_context_build_review.py"` prints `OK`.
- The golden recordings and the interpreter tests pass unchanged (the checks below print `OK`).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_step_context_build_review.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_golden_flow.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_interpreter_ticket.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
```

## Reference

- spec.md § Stories 1 and 2, Decisions (which step a prompt takes)
- `feature_flow/conductor/phases/base.py`, `build.py`, `final.py`, `review.py` (read-only), `feature_flow/conductor/block_targets.py` (read-only)

## Answer

