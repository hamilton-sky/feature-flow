# Inspect and run a block flow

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

Block descriptions such as `command`, `run_check` and `gate` let an author describe where checks belong. See [plans and tickets](plans-and-tickets.md) and [commands and settings](commands-and-settings.md).

### Opt in before the build

Start from the built-in template for the feature's plan mode. For a feature in `fix` mode, save it as follows.

```sh
feature-flow blocks mode fix > plans/export/flow.json
```

To add an executable check, append a `run_check` step to the template's `steps` array and give it a reason. This example adds a feature-level check after the tickets finish.

```json
{
  "id": "compatibility",
  "type": "run_check",
  "version": 1,
  "inputs": {"check_id": "compat"},
  "needs": ["tickets"],
  "reason": "Verify that an existing reader can still open its saved exports."
}
```

Append `compatibility` to the `then` array in the template's `build-approved.inputs`. This puts the new step in the same branch as its `tickets` dependency. Keep the existing step definitions and array entries.

Define the check's command in the same plan's `commands.md`. In this example, `check_compat.py` is a check the project provides and runs from the repository root.

```markdown
Block check compat: `python3 check_compat.py`
```

Run `feature-flow blocks validate plans/export/flow.json`, then approve and commit the plan with the flow definition and its command. Start and advance the feature through the usual trusted conductor. A plan without `flow.json` follows the default conductor path. The runtime uses the supported steps in the committed template and approved check commands. See [commands and settings](commands-and-settings.md#commands) for the trusted runner setup and options.

### Check a single ticket

For a check tied to ticket `03`, set its inputs to `{"check_id": "compat", "ticket": "03"}` and its dependencies to `["build"]`. Append its step ID to `tickets.inputs.steps`. The check runs after that ticket's build checks. Keep the named command in the approved `commands.md`.

### Add a check during a run

Use plan repair when you need to add an in-scope check. The run keeps its existing plan revision and evidence until the repair is reviewed and accepted.

1. Ask for a repair through the trusted runner and append the new step and its branch entry in `flow.json`. Use a check ID already registered in the approved `commands.md`.
2. Check the repair against the run's baseline through the same runner.
3. On approval, commit the plan edits and advance the feature through the runner.

With the current digest and session token, the operator's repair and continuation calls are:

```sh
FLOW_TRUST="$digest" FLOW_SESSION="$token" python3 -I scripts/flow-trust.py export replan-prompt repair
FLOW_TRUST="$digest" FLOW_SESSION="$token" python3 -I scripts/flow-trust.py export repair-check
# After the approved repair is committed:
FLOW_TRUST="$digest" FLOW_SESSION="$token" python3 -I scripts/flow-trust.py export next
```

Carry the digest from the latest `TRUST` line to each subsequent call.

A flow-only repair preserves prior passing results. A later implementation commit can cause the check to run again against the new revision. If a check fails, review its saved output, commit the implementation fix, then advance the run with `next`.

### Read progress and evidence

```sh
feature-flow blocks progress export
feature-flow brainstorm-page export --out /tmp/export.html
```

Progress prints the recorded plan revision, check ID, ticket when applicable, reason, result, evidence and next action as JSON. Open **Flow** in the page's **Build** tab to read the same record. A recorded check includes its checked revision, exit status and saved output. A repair records the previous and accepted plan revisions with the reason and the added checks.

`available` means a block record could be read. Read the individual check results to tell whether each check is pending, running, passed, failed or interrupted. `unavailable` means no block record has been saved for this feature, including older runs. `unknown` means the saved record could not be read or did not match the last runner manifest. The CLI and page also show the active conductor phase, role, ticket and next action when recorded, including waits for a reviewer or a user answer.

The Git revision and command and output digests identify an attempt. The readout checks the run state's exact bytes against the local runner manifest and reports whether they match. Legacy state without a manifest is marked `unverified`. Both readouts operate on saved progress.

### Delivery order

1. Inspect and validate templates locally. Compare their decisions with the current conductor using the same ticket fixtures.
2. Add an MCP adapter and consultation history when a client needs them. Consider replay against saved evidence. An external write integration would need its own design for interrupted requests and confirmation before retry.
