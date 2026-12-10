# Compile a flow into a program and add the interpreter core

Type: task
Status: resolved
Blocked by: 02, 03
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Builder: backend
Touches: feature_flow/plan/block_program.py (new), feature_flow/conductor/interpreter.py (new), feature_flow/conductor/handlers/ (new), pyproject.toml, tests/py/test_interpreter_program.py (new)

The core of the interpreter, with no call site wired yet (the conductor behaves exactly as before after this ticket).

- `feature_flow/plan/block_program.py` (new, pure, no I/O): `compile_program(flow) -> Program` for a valid version 3 flow. `Program.pre_plan` (the steps before `build-approved`, in order), `Program.run_steps` (run-level steps after it, in the topological order of `needs`, ties by document position; `tickets` is one entry), `Program.ticket_steps` (the ids of `tickets.inputs.steps` in document order, each with its step), `Program.hooks` (a `tester` with `after_ticket` is a hook of the ticket loop, keyed by ticket number; it is not in `run_steps` then). Every step keeps its dict so handlers read its inputs.
- `feature_flow/conductor/interpreter.py` (new): `program_for(c)` returns the program of the approved version 3 flow (the pinned `flow.json` the runtime already reads through `block_runtime`), and `compile_program(mode_flow_v3(mode))` when the plan has no `flow.json` or a version 1 or 2 one (those keep `block_routes` at their five boundaries untouched). `walk(c, scope, ctx)` runs the steps of `scope` (`"run"` or `"ticket"`) in program order: for each, `HANDLERS[(scope, step["type"])]` is called with `(c, step, ctx)` and returns `None` (nothing to do, go on) or a `Result` with the line the session must act on (the walk returns it at once) and `ran` (the step did something now). When `ran` and a version 3 flow is approved for the run, the walk logs `BLOCK-STEP <id>` (`c.log`, with the ticket number for ticket steps). A run with no version 3 flow writes no log event and no state key from the walk.
- `feature_flow/conductor/handlers/__init__.py` (new): `HANDLERS` maps `(scope, type)` (scope is `"pre_plan"`, `"run"` or `"ticket"`) to a function. It is built by importing every module in the package (`pkgutil.iter_modules`) and merging each module's `HANDLES = {(scope, type): function}`, so a later ticket adds a module and edits no registry. `handlers/_default.py` (new) registers a no-op pass-through for every `(scope, type)` this feature does not move (`command`, `gate`, `run_check`, `review`, `agent`, `when`, `decide`, `ask_human`, `for_each_ticket`, `parallel`, `scout`, `consult`, `brainstorm`, `plan_repair`, `handoff`, `tester`, `acceptance_run`, `fix_tickets`) and tickets 05 to 09 replace them one by one: an entry from any other module replaces the default; two non-default modules claiming the same key is an import error. A step with no entry stops `start` before any work is dispatched: `STOP Block Flow step <id> has no handler for type <type>`.

New code only goes in new files (conductor modules stay under 400 lines). `pyproject.toml` lists every package by name under `[tool.setuptools] packages`: add `"feature_flow.conductor.handlers"` after `"feature_flow.conductor.schedulers"`, or the built wheel ships without the handlers.

Tests (`tests/py/test_interpreter_program.py`, new): `compile_program` of each mode's document gives the run-level order below and the ticket steps equal `tickets.inputs.steps`; a document with `tester.after_ticket` puts the tester in `hooks` and not in `run_steps`; a document with `acceptance-run` moved before `feature-review` compiles in that order; the walk, with fake handlers, calls them in document order, returns the first `Result`, logs `BLOCK-STEP` only with a version 3 flow (a fake conductor with `log`), and `STOP`s on a missing handler. Run-level order for `feature`: `base-gate, tester, tickets, remainder-checkpoint, acceptance-run, acceptance-fixes, feature-review, feature-review-fixes`, plus `plan-repair` and `handoff` where `mode_flow_v3` puts them.

The only skip allowed in this ticket is the optional-extra guard, `unittest.skipUnless(find_spec("jsonschema"), ...)` or the same for `mcp`; any other skip, or a skip of another kind, is a floor failure.

## Not in this ticket

- Calling the walk from the schedulers and phases: tickets 05 to 08.
- The pre-plan walk (`plan-steps`): ticket 09.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_interpreter_program.py"` prints `OK`.
- The recordings and the package rules still pass (the checks below print `OK`).
- `pyproject.toml` lists `feature_flow.conductor.handlers` under `[tool.setuptools] packages` (the last check below prints `listed`).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_interpreter_program.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_golden.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
$ python3 -c "from feature_flow.plan.block_program import compile_program; from feature_flow.plan.block_modes_v3 import mode_flow_v3; p = compile_program(mode_flow_v3('feature')); print('order', [s['id'] for s in p.run_steps][:3])"
prints order ['base-gate', 'tester', 'tickets']
$ python3 -c "import re; t = open('pyproject.toml').read(); print('listed' if re.search(r'^\s*\"feature_flow\.conductor\.handlers\",', t, re.M) else 'missing')"
prints listed
```

## Reference

- spec.md, Design, Decisions (compile to a program, wrap the phases), Edge cases
- `feature_flow/conductor/block_runtime.py` (`active`, `_pinned`), `feature_flow/conductor/block_routes.py` (the walk for the five boundaries; read-only, stays as it is), `tests/py/test_conductor_package.py`

## Answer

**Built**: `feature_flow/plan/block_program.py` (`Program`, `compile_program`), `feature_flow/conductor/interpreter.py` (`program_for`, `walk`), `feature_flow/conductor/handlers/` (`__init__.py` with `HANDLERS`, `_default.py`, `_result.py` with `Result(line, ran=False)`), `pyproject.toml` (package listed), `tests/py/test_interpreter_program.py` (27 tests, committed alone first as `2b83c14`, failing on the missing module).

**Proof**:
- `python3 -m unittest discover -s tests/py -p "test_interpreter_program.py"`: Ran 27 tests, OK.
- `test_golden.py`: Ran 14 tests, OK. `test_conductor_package.py`: 6 tests, OK. Also `test_layout.py` (7) and `test_blocks_v3.py` (16): OK.
- The `compile_program(mode_flow_v3('feature'))` one-liner printed `order ['base-gate', 'tester', 'tickets']`.
- The pyproject check printed `listed`. The Smoke command (3.9 parse) exited 0.
- Whole Test command: left to the conductor's gate.

**Decisions**:
- Top-level steps are those no other step owns through `then`/`otherwise`/`steps` (`build-approved`'s own `then` is ignored). Pre-plan is the top-level steps before `build-approved` (all of them when there is none, as in explore); run steps are those after it. Run steps are ordered by Kahn's algorithm: the earliest document position among the ready steps goes first; a `needs` cycle raises `ValueError`. A need that names a step outside the run level is ignored.
- `Program.hooks` maps ticket number to a tuple of tester steps. `Program.ticket_steps` is a tuple of step dicts in `tickets.inputs.steps` order. `Program.approved` is a field set only by `program_for`.
- A version 3 flow is detected from the approved revision's `flow.json` (read with `admission.blobs`, checked against the saved `flow_digest`), not from `data["version"]`, which is 2 for version 3. A version 1 or 2 flow, or none, compiles `mode_flow_v3(mode)` with `approved=False`, so no log event is written.
- `walk` checks every step of the scope for a handler before calling any, so a missing one stops with `STOP Block Flow step <id> has no handler for type <type>` before any work. `c.log` already writes the run's current ticket number, so `BLOCK-STEP <id>` carries it for ticket steps.
- The handler registry loads `_default` first, then other non-underscore modules; the second non-default claim on a key raises `ImportError`.

**Shortcuts taken**: `program_for` does not call `_pinned` (it needs `FLOW_TRUSTED` and the cwd); it only re-checks the flow digest. The call sites in tickets 05 to 08 run after `start` already pinned the revision. If a call site can run before `start`, add `_pinned` there. `_default` registers every type for every scope, including types that make no sense in a scope; those are harmless no-ops.

**For later tickets**: a handler is `function(c, step, ctx)` returning `None` or `Result(line, ran)` (import from `feature_flow.conductor.handlers._result`). A new handler module defines `HANDLES = {(scope, type): fn}` and needs no registry edit. `ctx` is passed through untouched. The tester hook is `program.hooks[number]`, and `plan-repair`/`handoff` sit in `run_steps` last. `interpreter.py` is a conductor module (400-line cap).

## Review findings (round 1, gate (full))

gate: output in /home/user/feature-flow-interp/.feature-flow/state/gate-flow-interpreter.log
gate: attempt output in /home/user/feature-flow-interp/.feature-flow/state/gate-attempts/gate-flow-interpreter.log.d/tmpkvqtydk0.log
gate: Test: bash tests/run.sh
gate: Test failed after 8m42s. the last lines of its output:
  ok    the Codex skill saves the review reply in .feature-flow/state/
smoke-real.sh, prepare only
  ok    --prepare builds the project without any model installed
  ok    it says no model was called
  ok    and tells a codex user what to type
  ok    the project is installed for codex only
  ok    the plan passes the ticket check
  ok    and the first ticket is the one that is ready
  ok    it is one clean commit
  ok    a folder that is not empty is refused
  ok    --prepare defaults to claude
  ok    and tells a claude user what to type
  ok    the project is installed for claude only
  ok    without RUN_REAL or --prepare nothing runs
  ok    RUN_REAL=1 without --interactive runs nothing either
  ok    an unknown FLOW_AGENT is refused
  ok    and the script itself says what is allowed
  ok    and it creates nothing
  ok    --prepare without a folder is refused
  ok    --interactive without RUN_REAL is refused
  ok    an unknown option is refused
  ok    --interactive: a session that ends without HANDOFF, DONE or STOP exits 1
  ok    and says so
  ok    and prints the recovery command
  ok    and starts no second session
  ok    the session is started as a user would type it
smoke-real.sh, the prepared demo driven through the checks
  ok    the demo drive: next hands out BUILD for 01
  ok    the demo reaches REVIEW with the checks on
  ok    and the log has GATE-PASS
  ok    and GUARD-PASS
  ok    and DONEWHEN-PASS
  ok    and TESTFIRST-PASS
  ok    after one PASS the demo gets its second REVIEW
  ok    after the second PASS it gets BUILD for 02
  ok    the demo with test and code in one commit is built again
  ok    with a test first finding
  ok    and TESTFIRST-FAIL in the log

466 passed, 1 failed

### Review fixes (round 1)

- Gate failure "the conductor and Forkboard import only the standard library" (`tests/run.sh`): `import pkgutil` in `handlers/__init__.py` is not on that check's allowlist. Editing the check would weaken it and `tests/run.sh` is outside Touches, so the registry now finds its modules with `pathlib` (`*.py` beside `__init__.py`, skipping other `_` names but keeping `_default`) and loads them with `importlib.import_module`, both already allowed. This is used instead of the ticket's parenthetical `pkgutil.iter_modules` because of that check. Behaviour is the same: `_default` first, then sorted, the second non-default claim is an `ImportError`.
- Proof: the check's grep line from `tests/run.sh` now prints nothing (its `ok` branch); `test_interpreter_program.py` 27 tests OK, `test_golden.py` 14 OK, `test_conductor_package.py` 6 OK; the order one-liner printed `order ['base-gate', 'tester', 'tickets']`; the pyproject check printed `listed`; the 3.9 parse exited 0. Whole Test command: left to the conductor's gate.
- Test edit (own new file, inside Touches): the two registry tests patched `handlers.pkgutil.iter_modules`; they now patch `handlers.Path` with a fake that lists the same names.

## Review findings (round 2, floor guard)

floor guard: the diff weakens the bar instead of meeting it
suppress: feature_flow/conductor/handlers/__init__.py: from feature_flow.conductor.handlers._result import Result  # noqa: F401  (re-exported for handlers)
suppress: tests/py/test_interpreter_program.py: mine = lambda c, s, x: None  # noqa: E731
if a finding is intended, the ticket needs a line like: Floor: allow <category>

- Round 2 (floor guard): removed both `# noqa` comments. `handlers/__init__.py` now declares `__all__ = ["HANDLERS", "Result"]`, which re-exports `Result` with no suppression; `tests/py/test_interpreter_program.py` uses `def mine(c, s, x): return None` instead of the lambda. Behaviour is the same. No other `noqa`, `type: ignore` or skip was added: the only skip is the `skipUnless(find_spec("jsonschema"))` guard on one test, the repo's existing convention for the optional blocks extra (jsonschema is installed here, so it ran).
- Proof (fresh): `test_interpreter_program.py` Ran 27, OK; `test_golden.py` Ran 14, OK; `test_conductor_package.py` Ran 6, OK; the order one-liner printed `order ['base-gate', 'tester', 'tickets']`; the pyproject check printed `listed`. Whole Test command: left to the conductor's gate.
