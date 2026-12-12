# Write the context section and let the prompt builders take it

Type: task
Status: resolved
Blocked by: —
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Builder: backend
Touches: feature_flow/conductor/step_context.py (new), feature_flow/conductor/prompts.py, feature_flow/conductor/scouts.py, tests/py/test_step_context_prompts.py (new)

The pure half of the prompt side (spec.md, Design and Decisions). Nothing calls it with a real step yet.

- New `feature_flow/conductor/step_context.py`:
  - `HEADING = "## Context from the flow for this step"` and `section(text)`: `""` for `None` or text that is blank after `strip()`, else `HEADING`, a blank line, the sentence `The flow's author wrote this note for this step. It adds to the guide and does not change your role, model, access or tools. Where it disagrees with the guide's rules, the guide wins.`, a blank line and the text as it is (no escaping, no stripping inside), with no trailing newline.
  - `lookup(program, kind, key=None)`, pure, over a compiled `Program` (`block_program.compile_program`): looks at `ticket_steps`, `run_steps` and every list in `hooks`, and returns the joined context text of the matching steps, in program order, joined by a blank line, or `""`. Kinds: `build` (type `agent`, role `ticket-builder`); `review` (type `review`, scope `ticket`; with `key` a step id, only that step); `feature-review` (type `review`, scope `feature`); `consult` (type `consult`; with `key` a step id, only that step); `scout` (type `scout`, `inputs.phase == key`); `tester` (type `tester`). Use `block_context.context_of`.
  - `of(ws, kind, key=None)`: `""` unless `interpreter.program_for(ws).approved`, else `section(lookup(program, kind, key))`. Import `interpreter` inside the function (phases cannot import `handlers` at module level, flow-interpreter learning 07).
- `prompts.build(...)`, `prompts.feature_review(...)` and `prompts.tester(...)` gain a keyword `context=""`: when it is not empty it is one more part, right after the guide (for `build`: before the builder notes and the specialty parts; for the other two: before the specialty parts), as the string `section` returned. Everything else, and the output for `context=""`, is the same bytes as before.
- `scouts.prompt(role_text, role, question, workdir=None, codeintel=False, top=".", *, context="")`: when not empty, the section goes between the role text's `---` and the task text (so before the worktree sentence a lane adds). Without it the output is the same bytes.
- Tests (new file): `section` for `None`, `""`, spaces, a one line text, a text with `---` and `## ` lines (kept verbatim); `lookup` on `compile_program(mode_flow_v3(mode))` with a context set in place on each kind of step (a `build`, two review steps, `feature-review`, `ticket-ask`, two scout steps of one phase, `tester`) and with none; the join of two scouts; `prompts.build("build", ...)`, `feature_review` and `tester` with a context contain the heading once, after the guide text and before `Your task:`, and with `context=""` equal the output of a call without the keyword; the same for `scouts.prompt` (use the fixtures `tests/py/test_prompts*.py` and `tests/py/test_scouts*.py` already use for the scripts and role files).

The only skip allowed in this ticket is the optional-extra guard, `@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")` (or the same for `mcp`); any other skip is a finding.

## Not in this ticket

- Finding the approved flow's step for a real session and passing it in: tickets 04 and 05.
- Validation and the ratchet: tickets 01 and 02.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_step_context_prompts.py"` prints `OK`.
- A prompt built without the keyword is byte-identical to before (the existing prompt and scout tests and the golden recordings pass unchanged: the checks below print `OK`).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_step_context_prompts.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_golden.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
```

## Reference

- spec.md § Design, Decisions
- `feature_flow/conductor/prompts.py` (`build`, `feature_review`, `tester`), `feature_flow/conductor/scouts.py` (`prompt`), `feature_flow/plan/block_program.py`

## Answer

- **Built**: `feature_flow/conductor/step_context.py` (new: `HEADING`, `section`, `lookup`, `of`); `context=""` keyword on `prompts.build`, `prompts.feature_review`, `prompts.tester`, and keyword-only `context=""` on `scouts.prompt`; `tests/py/test_step_context_prompts.py` (new, 17 tests).
- **Proof**: `python3 -m unittest discover -s tests/py -p "test_step_context_prompts.py"` Ran 17, OK; `test_golden.py` Ran 14, OK; `test_conductor_package.py` Ran 6, OK; also `test_prompts.py`, `test_codeintel.py`, `test_builders.py`, `test_scouts_drive.py` OK. The whole Test command is left to the conductor's gate.
- **Decisions**: the builders take the already-built section string as `context` (as the ticket says) and add it as one part right after the guide. `of(ws, ...)` passes its argument straight to `interpreter.program_for`, which takes the conductor `c`; the name `ws` is kept from the ticket. The scout section is joined to the task by a blank line, before any worktree sentence, so no extra `---`. The `of` tests patch `interpreter.program_for`.
- **Shortcuts taken**: none.
- **For later tickets**: tickets 04 and 05 pass the conductor object (what `program_for` takes) to `step_context.of(c, kind, key)` and hand the result to `context=`. `lookup` kind `review` with no key joins every ticket-scope review step; pass the step id to pick one.
