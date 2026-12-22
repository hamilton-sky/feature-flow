# Flow plugins

The core runs the five modes as fixed programs of steps. It does not run a user-written `flow.json`: a plan that carries one stops with a message, and the plan lint names it. Put an extra check in the plan's `commands.md` as a `Check` line.

Extra steps live in a separate package, [hamilton-sky/skywrights-flows](https://github.com/hamilton-sky/skywrights-flows). The core has one hook for it.

## The hook

`skywrights/conductor/interpreter.py` looks for an installed module named `skywrights_flows`, in the same Python environment as the conductor. The name is fixed: a plan cannot name code to import. A missing module is the normal case, remembered for the process, and the core behaves the same without it. Any other import error is raised.

When the module exists, `program_for` calls

```python
skywrights_flows.extend(program, mode)
```

once per compiled program. `program` is the mode's `Program` (`skywrights/plan/block_program.py`: `pre_plan`, `run_steps`, `ticket_steps` and `hooks`, each step a dict with `id`, `type`, `inputs`) and `mode` is its name. The function returns the `Program` to run. A new step type needs a handler: add it to `skywrights.conductor.handlers.HANDLERS` under `(scope, type)` when the module is imported. A step with no handler stops the run, as for any step.

The plugin runs inside the conductor with the conductor's trust, and the trusted runner does not hash it. Install only a package you trust.

`tests/py/test_flow_plugin.py` pins this: a full fake-launcher delivery runs to exit 0 with no plugin present, and a stub module is called once per program.
