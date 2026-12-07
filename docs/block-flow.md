# Inspect a block flow

A flow describes the work as named steps. Each step has a block type, version, inputs and a reason. Its dependencies say what must finish before it becomes eligible. Use the block CLI to inspect the built-in modes or check a draft before proposing it to someone.

From this checkout, install the validator with `python -m pip install '.[blocks]'`. Listing blocks, getting a scaffold and printing a mode also work with the base installation.

```sh
feature-flow blocks list
feature-flow blocks get run_check
feature-flow blocks mode small > small.json
feature-flow blocks validate small.json
feature-flow blocks explain small.json
```

The five commands print JSON. `get` returns the input schema, result schema and a scaffold. To try adding verification, give the scaffold a unique step ID, fill in the check identifier and reason, and add it to the flow's steps. Use `validate` to check its input shape, references and graph. Use `explain` to inspect the declared dependencies and the parent of a nested step. Both commands can read standard input with `-`. A successful command exits with status 0. A well-formed document that fails validation produces findings on stdout and exits with status 1. Input errors such as malformed JSON produce a diagnostic on stderr and exit with status 2.

### Reading a mode

`blocks mode` accepts `fix`, `small`, `feature`, `careful` and `explore`. The template describes the default path. A ticket's risk, an explicit review override and the contents of an approved plan can affect an actual run. Explore begins with a planning choice. A Go decision leads to the selected build mode. See the [mode reference](modes.md).

### Where commands.md fits

Each feature has a `plans/<feature>/commands.md`. The project uses it to record the actual shell commands that build, test and lint the repository. It can also name a smoke check, an independent acceptance suite, sensitive paths and the mode. A project that uses unittest could have this line in its plan.

```markdown
Test: `python -m unittest discover -s tests`
```

The tester can write a new expectation from the spec. The conductor runs the frozen command and uses its exit status as evidence.

Block descriptions such as `command`, `run_check` and `gate` let an author describe where those checks belong. The five CLI operations read and describe data. Running a feature continues to use the established conductor and approved plan. See [plans and tickets](plans-and-tickets.md) and [commands and settings](commands-and-settings.md).

### Delivery order

1. Inspect and validate templates locally. Compare their decisions with the current conductor using the same ticket fixtures.
2. Introduce opt-in execution. Reuse plan repair for an in-scope additional check. Record the reason, output and next action for the CLI and the existing progress page.
3. Add an MCP adapter and consultation history when a client needs them. Consider replay against saved evidence. An external write integration would need its own design for interrupted requests and confirmation before retry.
