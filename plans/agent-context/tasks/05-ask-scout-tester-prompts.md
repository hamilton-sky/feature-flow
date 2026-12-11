# Give the consult, scout and tester prompts the step's context

Type: task
Status: resolved
Blocked by: 01, 03
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Builder: backend
Acceptance: python3 -m unittest discover -s plans/agent-context/acceptance -p "test_story_2_*.py" -v
Touches: feature_flow/conductor/phases/ask.py, feature_flow/conductor/phases/test.py, feature_flow/conductor/planning.py, feature_flow/conductor/facade.py, tests/py/test_step_context_ask_scout_tester.py (new)

The rest of the prompts the conductor writes for an agent step (spec.md, Story 2).

- `Ask.prompt` in `feature_flow/conductor/phases/ask.py`: add `step_context.of(ws, "consult", key)` after the role text and the focus, before the task, where `key` is `ws.get("ask_step")` when set (the id a `consult` step stored when it handed the question out), else `"ticket-ask"` (the builder's or reviewer's own `ASK:`). Clear nothing: `ask_step` is set today only by `ticket_agents._consult`; check it is reset or overwritten so a later reactive ask never takes a stale step id, and fix that in `ask.py` if it is not.
- `Test.prompt` in `feature_flow/conductor/phases/test.py`: pass `context=step_context.of(ws, "tester")` to `prompts.tester`.
- Scouts: the phase of a scout prompt is the phase the pending phase asks for: `build` for Build, `review` for Review and the feature review, `consult` for Ask. Where the prompt of scout k is written (`planning.one_scout`, called by `facade.scout_prompt`), pass `context=step_context.of(ws, "scout", phase)` to `scouts.prompt` for those three; derive the phase from `ws.pending()` (a small mapping in `step_context` is fine, add it there if `planning.py` would grow past its limit). The plan scouts (`plan_scout_prompt`) get none.
- Tests (new file; same session setup as the build and review tests of this feature): the ASK prompt of a `consult` step holds that step's context and not another consult's; the ASK of an agent's own `ASK:` reply holds `ticket-ask`'s; the TEST prompt (`before the first ticket` and `after_ticket`) holds the tester's context; `scout-prompt` of a build scout holds the `build-scouts` context, of a review scout the `review-scouts` context, of a consult scout the consult-phase scout's; two build scout steps give both texts in document order; a plan scout prompt never holds one; each prompt without context equals the prompt of the same session without `flow.json`, byte for byte.

The only skip allowed in this ticket is the optional-extra guard, `@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")` (or the same for `mcp`); any other skip is a finding.

## Not in this ticket

- The build and review prompts: ticket 04.
- Refusing a context on a plan scout: ticket 01.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_step_context_ask_scout_tester.py"` prints `OK`.
- The ask, scout, tester and golden tests pass unchanged (the checks below print `OK`).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_step_context_ask_scout_tester.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_golden.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_interpreter_agents.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
```

## Reference

- spec.md § Story 2, Decisions
- `feature_flow/conductor/phases/ask.py`, `test.py`, `feature_flow/conductor/planning.py` (`one_scout`), `feature_flow/conductor/handlers/ticket_agents.py` (read-only)

## Answer

Resumed after an interrupted run: the checks were re-run at HEAD and pass, no code change.

**Built**: `feature_flow/conductor/phases/ask.py` (context between focus and task, key = `ask_step` or `ticket-ask`; `ask_step` cleared when a question goes to the user), `phases/test.py` (`context=step_context.of(ws.c, "tester")`), `planning.py` (`one_scout` takes `ws=None`; context only when a phase ws is given, so plan scouts get none), `facade.py` (passes `ws`, line count still 299), new `tests/py/test_step_context_ask_scout_tester.py` (13 tests, committed alone first as `test(agent-context): 05 failing test`; 9 failed for the right reason).
Extra file: feature_flow/conductor/step_context.py - the ticket allows the scout phase mapping there (`SCOUT_PHASES`, `scout_phase`).

**Proof** (each run fresh after the last edit):
- `python3 -m unittest discover -s tests/py -p "test_step_context_ask_scout_tester.py"`: Ran 13, OK.
- `test_golden.py`: Ran 14, OK. `test_interpreter_agents.py`: Ran 8, OK. `test_conductor_package.py`: Ran 6, OK.
- Also OK: `test_workspace`, `test_scouts_drive` (9), `test_tester_drive` (16), `test_step_context_prompts` (17), `test_step_context_build_review` (10), `test_layout` (7), and the acceptance `test_story_2_*.py` (13). The whole Test command is left to the conductor's gate.

**Decisions**:
- Stale `ask_step`: `_consult` sets it, `judge` clears it only after an answer, so an escalation to the user (`hand_out` past MAX_ASKS) left it behind and a later builder ASK would have taken the consult's context. Fixed in `hand_out`'s user/escalate branch (the test drives two answered asks, injects the stale id, and a third ask escalates). A routed-to-po ask keeps it, since the consult is still waiting.
- Scout phase comes from the pending phase: build, review, final (feature review) -> review, ask -> consult. Any other phase gives no context.
- `one_scout` got an optional `ws` rather than a `context` string, so the facade stays line neutral.

**Shortcuts taken**: none.

**For later tickets**: `step_context.of` takes `ws.c`. A tester step with `after_ticket` is a hook and is found by `lookup`; the test moves the template's tester with `after_ticket = "01"`.
