# Give the build and review prompts the step's context

Type: task
Status: resolved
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

**Built**: `phases/base.py` (`ticket_prompt` computes the context once before the `build` closure and passes `context=` to `prompts.build`: `of(ws.c, "build")` for the build word, else `of(ws.c, "review", key)` with `key` from `block_targets.extra(ws)["step"]` or None); `phases/build.py` (batch branch gets `context=of(ws.c, "build")`); `phases/final.py` (`context=of(ws.c, "feature-review")`); new `tests/py/test_step_context_build_review.py` (10 tests, committed first and seen failing).
Extra file: feature_flow/conductor/step_context.py - `lookup` only searches the program's own steps, so the step a route runs (a `when`'s `then`, an extra review) never matched its id; `of` now falls back to the approved flow's steps when a key is given.

**Proof**:
- `python3 -m unittest discover -s tests/py -p "test_step_context_build_review.py"` printed `Ran 10 tests ... OK`.
- `test_golden_flow.py` OK (5 tests), `test_interpreter_ticket.py` OK (9), `test_conductor_package.py` OK (6), `test_step_context_prompts.py` OK; `tests/py/golden` untouched (git status).
- Acceptance stories 1 and 2 run: story 1 and the ticket/feature-review tests pass; the 7 failures are ASK, scout and TEST prompts (ticket 05).
- Smoke parse check printed OK. Conductor files: base 113, build 154, final 195, step_context 57 lines.

**Decisions**: Passed `ws.c` (the Conductor, also `ws.c` of a lane Workspace) to `step_context.of`, since `program_for` wants the conductor. The context is computed once outside the `build` closure so a retry and a lane's second call reuse it. The lane head rewrite covers it because it lands in `head`.
The fallback in `of` runs only when a key is given, so an un-keyed review still gets only the program's own review steps.

**Shortcuts taken**: `step_context._nested` calls `interpreter._approved_v3` (private) and `interpreter.active`, to avoid changing `block_program.Program`, which is outside Touches. It re-reads the committed flow on each keyed call. Worth upgrading by giving `Program` a `nested` tuple. The extra-review test writes `block_extra` and `review_pass` into the state file itself, because version 3 `when` steps are pass-through handlers and no route parks a review yet; the prompt side (`block_targets.extra`) is what is proven.

**For later tickets**: Ticket 05 (ASK, scouts, TEST) must pass a phase for scouts (followups 03-1). `consult` steps nested in a route would need the same `_nested` fallback. `tests/py/timings.json` has no entry for the new test file (not in Touches).
