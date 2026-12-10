# Compile a flow into a program and add the interpreter core

Type: task
Status: open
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

