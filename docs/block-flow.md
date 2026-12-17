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

### Route a run

A version 2 flow (`"version": 2`) can route a run at the conductor's five boundaries. Each appended root step names its boundary with `at`: `before_build` (before each build is handed out), `after_build` (after the build checks pass, before review), `after_review` (after the reviews pass, before the ticket resolves), `on_fail` (when a failed check or review sends the ticket back) and `after_tickets` (once, when every ticket is resolved; only `when` and `run_check` hang there). A flow without `at` steps runs as before.

A `when` step routes by facts the script measured: the ticket's `level`, a `touches` match against paths the ticket changed, `failures` and `attempt` counts, a `check` result, `diff_lines`, `budget_spent`, a `consult` outcome, and the version 1 conditions. Its `then` and `otherwise` lists name the targets to run in order: a `run_check` step, a ticket `review` (optionally with a `specialty`), a read-only consult `agent`, another `when`, `decide` or `ask_human`, or the route words `build` (send the ticket back with the step's reason) and `stop` (stop for the user).

A `decide` step asks a fresh read-only role to pick one of its options. `next` prints `DECIDE <role> <ticket> <step>`; the session gives the role the prompt from `decide <step> prompt` and records the reply, whose last line is `DECIDE: <option id> <reason>`, with `decide <step> <file>`. An `ask_human` step asks the user in the same way (`ASK-HUMAN <ticket> <step>`). Both need a `default` option. An `ask_human` in an unattended run (`FLOW_AUTO=1` or `FLOW_DRIVER=agent`) takes its default, and so does either step once it has asked its `max` times for a ticket. A pick outside the options stops the run. Every pick is recorded as a route with who chose it (`script`, the role, `user`, `default` or `limit`).

A validator for a version 2 flow refuses any path to done that skips the floor: a build with the floor guard, footprint and test-first checks, a review of every ticket, a gate that runs `Test` and each ticket's acceptance. A flow looser than its template needs an `unsafe` mark and may still not drop a floor item.

Each block's parameters, a valid example and its ratchet class are in the generated book, [`guides/flow-book.md`](../guides/flow-book.md), or from `feature-flow blocks book [ID]`. This guide does not repeat them.

### Version 3: the flow is the program

A version 3 flow (`"version": 3`) lists every step of a run as a block, and the conductor's interpreter walks it: run-level steps in the order of their `needs` (ties by position in the document), the steps inside `tickets` for each ticket, then the end of the run. The conductor still writes every agent's prompt from the guides. `feature-flow blocks mode MODE --version 3` prints each mode's full document (`mode_flow_v3`); a plan without `flow.json`, or with a version 1 or 2 flow, runs the interpreter over that same template, so its `next` lines are the ones it printed before.

Eight blocks join the catalog (`feature-flow blocks list --version 3`): `brainstorm`, `tester`, `acceptance_run`, `fix_tickets`, `scout`, `consult`, `plan_repair` and `handoff`. Their parameters, a valid example and their ratchet class are in [`guides/flow-book.md`](../guides/flow-book.md) or from `feature-flow blocks book [ID] --version 3`; this guide does not repeat them. Fill a scaffold from `feature-flow blocks get TYPE --version 3` and add it as a new step.

- **Where the tester goes.** A `tester` step with `after_ticket: "01"` is handed out once ticket 01 is resolved, before the next ticket's `BUILD`; without it the `TEST` line comes before the first ticket. Naming an unknown ticket stops the run at `start`.
- **A consult before review.** A `consult` step placed before `ticket-review` in the ticket's steps prints an `ASK` line for its role after the ticket's checks pass, and the review follows the recorded answer.
- **Named checks** in version 3 use the same registered commands and evidence as earlier versions. Attach them to the ticket after `build` with a ticket number, or to the feature after `tickets`. Unsupported extensions stop at admission. Use the version 2 route boundaries for conditional decisions.
- **Acceptance** runs when the plan defines `Acceptance:`. A confirmed product failure may enter `acceptance-fixes` when the workflow permits new tickets. An exact plan approval requires a revised plan before adding work. Inconclusive or infrastructure failures stop without a product ticket. See [completion and recovery](completion.md).
- **The floor.** `floor-guard`, `footprint` and `test-first` must come before the ticket's review on every path, and the base gate before the first build. `feature-flow blocks validate` refuses a version 3 flow that breaks this and names the step.
- **The ratchet.** `blocks diff` sorts a version 3 flow against its mode's template. Moving a gate or check earlier, or appending a registered check, a read-only consult or a scout, is `stricter`. Moving the tester is `scope`. Moving a template agent step or a gate later is `looser`: `--lint` and `plan-accept` print it so you see it when you approve the plan. Removing or reordering a floor step, or adding an agent step that may write, is `forbidden`, and `start` refuses it.
- **Before the plan.** The brainstorm, plan scouts, plan, plan review and their approvals run before a feature's `flow.json` exists, so they come from the mode's template: the trusted runner's `plan-steps` command prints them as `STEP <id> <type>` lines, and a feature's own flow governs from the build approval on. The progress evidence stays the version 2 record.
- **Context for an agent step.** An `agent`, `review`, `scout`, `tester` or `consult` step may carry `inputs.context`, a plain text note of at most 2000 characters. The conductor adds it to that step's prompt under the heading `## Context from the flow for this step`, after the guide; the guide's rules win, and the note cannot change the step's role, model, access or tools. Adding, changing or removing a context is always `looser`, so `blocks diff` asks for your yes. An appended `scout`, read-only `consult` or `review` that carries a context is `looser` too, not `stricter`. You see it in the plan lint (`carries a context`), at approval and in `blocks explain`. The `context` parameter and its limit are listed on the `agent`, `review`, `scout`, `tester` and `consult` pages of the [book](../guides/flow-book.md) (`blocks book agent --version 3`), and a whole example flow is on its `context` page.

Versions 1 and 2 keep their rules: a version 1 or 2 flow must keep the built-in template byte for byte, or the run stops with `Block Flow must keep the built-in <mode> template intact`. A version 3 flow may reorder and extend the template within the ratchet. A run whose flow is version 3 logs `BLOCK-STEP <id>` for each step it acts on ([lifecycle](block-flow-lifecycle.md#block-step-in-the-log)).

### Change a running flow

The orchestrator can change the next steps of an **approved version 2 or 3 flow**. A plain plan runs the built-in template and has no editable flow. If you expect to adjust the workflow, ask for a version 3 flow before plan approval. To see the starting document, run `feature-flow blocks mode fix --version 3` for a fix or substitute the chosen mode.

**Change one block.** During a version 3 fix, for example, tell the agent “Have the reviewer check blank and Unicode labels together.” The orchestrator can save this proposal outside the tracked plan, in `.feature-flow/state/review-focus.json`.

```json
{
  "reason": "The importer normalizes labels after trimming.",
  "edit": {
    "id": "ticket-review",
    "inputs": {"context": "Check blank and Unicode labels together."}
  }
}
```

Run `feature-flow blocks propose export .feature-flow/state/review-focus.json` with the active session and trust digest. The runner updates just the supplied input fields on the pinned step and shows the diff. The id must exist in the approved ticket or run steps. For example, `fix` and `careful` have `ticket-review`. Use `feature-review` for the closing review in `feature` and `small`. The runner validates the entire resulting flow and applies the same approval rules as for a full proposal. A context change requires your yes. It affects subsequent prompts, leaving dispatched work and recorded results intact.

**Choose a safe moment.** Propose between dispatches, with a clean checkout and no occupied lane. The runner accepts the idle, build and consult phases. Finish any pending review, decision or repair first. Use `blocks pending` to inspect a waiting proposal. The orchestrator must carry forward the latest `TRUST` value after each command.

**Change the structure.** An agent can propose a change to the flow it runs, or a new ticket, with `blocks propose`. The proposal file is `{"reason": "<one line>", "flow": {<the whole new flow>}, "tickets": {"NN-slug.md": "<text>"}}`; `tickets` is optional. Like `blocks add-check`, it needs the run's `FLOW_SESSION` and the latest `FLOW_TRUST`.

```sh
feature-flow blocks propose export proposal.json
feature-flow blocks propose export --approve "$digest"
feature-flow blocks propose export --discard "$digest"
```

For example, a version 3 flow can add a read-only architect consultation before the review. If the plan already authorizes `"adopt": "stricter"`, the runner can adopt this stricter change automatically. A change to a reviewer's context always needs approval. The version 3 rules above govern changes to the template. The following table describes version 2.

| Class | A change that... | Who adopts it |
|---|---|---|
| stricter | appends a registered `run_check`, a `review`, a consult `agent`, a `when`, a `decide` or an `ask_human`, or removes `adopt` or `unsafe` | the script, when the approved flow says `"adopt": "stricter"` (any mode); otherwise the user's yes, and refused in an unattended run |
| scope | adds a ticket | the user's yes, in every mode |
| looser | removes or changes an appended step, or adds `adopt` | the user's yes; refused in an unattended run |
| forbidden | changes, removes or adds a template step, changes the mode, adds `unsafe`, names a check `commands.md` does not register, or fails validation | nobody; refused and recorded |

The command prints the diff, then `CHANGE <class> <digest>`, then `ADOPTED` (committed), `APPROVAL <digest>` (waiting for the user) or `REFUSED` (exit 1). The user answers a waiting change with `--approve DIGEST`, which commits it, or `--discard DIGEST`. Approval is by the digest of the exact change shown; a changed proposal needs a new review. A new ticket must pass the plan check, may not carry a `Floor:` line and may not reuse a number or edit an existing ticket.

Two read-only commands help. `feature-flow blocks diff FILE|-` classifies a flow against its mode's template without touching a run. `feature-flow blocks pending FEATURE` lists the decisions and the change waiting for an answer, with the commands to approve or discard it. `feature-flow blocks book [ID] [--markdown]` prints the chapters of the book, one page, or the whole book as the text of `guides/flow-book.md`.

### Read progress and evidence

```sh
feature-flow blocks progress export
feature-flow brainstorm-page export --out /tmp/export.html
```

Progress prints the recorded plan revision, check ID, ticket when applicable, reason, result, evidence and next action as JSON. Open **Flow** in the page's **Build** tab to read the same record. A recorded check includes its checked revision, exit status and saved output. A repair records the previous and accepted plan revisions with the reason and the added checks.

`available` means a block record could be read. Read the individual check results to tell whether each check is pending, running, passed, failed or interrupted. `unavailable` means no block record has been saved for this feature, including older runs. `unknown` means the saved record could not be read or did not match the last runner manifest. The CLI and page also show the active conductor phase, role, ticket and next action when recorded, including waits for a reviewer or a user answer.

The Git revision and command and output digests identify an attempt. The readout checks the run state's exact bytes against the local runner manifest and reports whether they match. Legacy state without a manifest is marked `unverified`. Both readouts operate on saved progress.

See [consultations, replay and MCP](block-integrations.md) for the installed stdio adapter, advisory handoffs and read-only evidence replay.
