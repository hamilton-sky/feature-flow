# Inspect and run a block flow

[Full lifecycle diagram and specialist profiles](block-flow-lifecycle.md)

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

Use `blocks add-check` to schedule a feature-wide check after the tickets finish. Run it from the root of the feature's Git worktree with the trusted runner installed, an active approved Block Flow run, its `FLOW_SESSION` token and the latest `FLOW_TRUST` digest. Start with a clean worktree and finish any busy lanes or conflicting repair before requesting the change.

The check must already have a named `Block check` binding in the approved `commands.md`. In this example, the `export` plan approved the `compat` command above and left it unscheduled in `flow.json`. The interactive command asks why the check belongs in the feature and shows the proposed change.

```sh
export FLOW_TRUST="$digest" FLOW_SESSION="$token"
feature-flow blocks add-check export compat --after tickets
```

The runner checks that the session owns the run, that the binding can be used at this boundary and that the change is a valid repair of the approved plan. Review the diff for `plans/export/flow.json`. It appends one version 1 `run_check` step with the check ID, reason and `needs: ["tickets"]`. The diff also adds the step ID to `build-approved.inputs.then`.

In a terminal, `y` commits the reviewed change and advances the run. Enter or `n` discards the draft and restores the original flow. If a proposal has changed since review, the command stops so you can inspect it. Follow the conductor handoff and carry the last `TRUST` value into your next command.

From chat or another noninteractive client, supply the reason when preparing a new draft. The preview leaves it unstaged. Show the diff, then use its `APPROVAL` digest and the latest `TRUST` from the preview for the decision:

```sh
feature-flow blocks add-check export compat --after tickets --reason "Verify that existing readers can open the new exports."
# Set FLOW_TRUST to the latest TRUST line's value and approval to the APPROVAL line's value.
feature-flow blocks add-check export compat --after tickets --approve "$approval"
```

Use `--discard "$approval"` in place of `--approve "$approval"` if the user declines. Approval commits only the flow change. The conductor preserves earlier check evidence and runs the new check when its dependencies finish.

If the repository uses commit hooks, the command shows a scoped Git commit command so those hooks run normally. Commit the reviewed file, then submit the same approval digest with the latest trust digest. A changed draft requires a new review. Automatic commits honor Git's signing setting.

Repeat the preview for the same check to see its pending draft again. If that feature-wide check is already scheduled, a new request reports `ALREADY scheduled Block Flow check compat` and leaves the plan unchanged. Each binding can be used once, so a binding already scheduled for a ticket cannot also be added at the feature boundary.

#### Add a ticket-specific check with plan repair

For a check tied to one ticket, use the trusted runner's manual repair path. Run `replan-prompt repair`, edit `flow.json` as in [Check a single ticket](#check-a-single-ticket), and run `repair-check`. On approval, commit the checked `flow.json` and run `next`. Carry the latest `TRUST` digest between calls. See the [trusted runner commands](commands-and-settings.md#commands).

A flow-only repair preserves prior passing results. A later implementation commit can cause the check to run again against the new revision. If a check fails, review its saved output, commit the implementation fix, then advance the run with `next`.

### Read progress and evidence

```sh
feature-flow blocks progress export
feature-flow brainstorm-page export --out /tmp/export.html
```

Progress prints the recorded plan revision, check ID, ticket when applicable, reason, result, evidence and next action as JSON. Open **Flow** in the page's **Build** tab to read the same record. A recorded check includes its checked revision, exit status and saved output. A repair records the previous and accepted plan revisions with the reason and the added checks.

`available` means a block record could be read. Read the individual check results to tell whether each check is pending, running, passed, failed or interrupted. `unavailable` means no block record has been saved for this feature, including older runs. `unknown` means the saved record could not be read or did not match the last runner manifest. The CLI and page also show the active conductor phase, role, ticket and next action when recorded, including waits for a reviewer or a user answer.

The Git revision and command and output digests identify an attempt. The readout checks the run state's exact bytes against the local runner manifest and reports whether they match. Legacy state without a manifest is marked `unverified`. Both readouts operate on saved progress.

See [consultations, replay and MCP](block-integrations.md) for the installed stdio adapter, advisory handoffs and read-only evidence replay.
