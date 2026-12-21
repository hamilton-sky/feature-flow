# Integration contract

[← Docs](README.md) · [CI guide](ci.md) · [Managed delivery](managed-delivery.md) · [Retro](retro.md)

This is the public surface an external controller (a CI/CD connector, a scheduler, a script) may depend on. A
controller starts the CLI as a subprocess, reads **one JSON object from stdout**, reads the **process exit code**
and, later, reads files under `.skywrights/state/`. It never imports the engine and the engine never learns
which controller called it. Nothing here is specific to GitHub Actions or any other provider.

The contract is checked by [`tests/contract/run_contract.py`](../tests/contract/run_contract.py), a standalone
runner that uses only subprocess calls against `--cli PATH`. It builds isolated temporary Git repositories and a
temporary `HOME`, uses the synthetic [examples/contract](../examples/contract) worker (no model, no network, no
credentials) and exits nonzero on any failure.

```sh
python tests/contract/run_contract.py --cli /path/to/skywrights            # every scenario (about 10 min)
python tests/contract/run_contract.py --cli "python -m skywrights" --env PYTHONPATH=. --quick   # no driver
python tests/contract/run_contract.py --cli /path/to/skywrights --list
```

Everything below was observed against **Feature Flow 0.75.11** (`feature-flow-cli`) and carried over to **Skywrights 0.76.0** (`skywrights`) by renaming the names it uses (see [the rename](rename-skywrights.md)). Where the real CLI differs
from the shared compatibility table the real CLI wins; see [Differences](#differences-from-the-shared-table).

## Version identification

| Question | Answer |
|---|---|
| Which engine is this? | `skywrights --version` (or `python -m skywrights --version`) prints `skywrights 0.76.0` on one stdout line, exit 0, empty stderr. Parse `<name> <major.minor.patch>`. |
| Which JSON shape? | `run` stdout carries `"schema_version": 1`. `retro --format json` carries `"schema": 1`. `publish` carries neither. The result JSON has **no engine version field**. |
| Supported? | The controller keeps an allow-list of versions (or a `>=`/`<` range) and stops with a configuration error when `--version` is outside it or the shape check below fails. |
| Executable name | Configurable. The runner takes the whole command through `--cli`, so a renamed executable needs no code change. |

Shape check for a `run` result (all supported statuses): stdout parses as exactly one JSON object,
`schema_version == 1`, `exit_code` equals the process exit, `status` is a string. Ignore unknown fields. A missing
required field (below) is a safe stop, never a guess.

## Operations

`$CLI` is the executable. `$LAUNCHER` is `claude`, `codex`, `subagent` or `fake:<script>` (the offline runner uses
`fake:examples/contract/worker.py`). Capture stdout and stderr to **separate files outside the checkout** and record
the exit code; a result file inside the repository dirties the checkout and the next `run` answers
`approval_required` with `reason: "checkout changed during approval"` (exit 10), and `publish` refuses a dirty tree.

### 1. Preflight

| | |
|---|---|
| Commands | `$CLI --version`; `git` on `PATH`; for a driver-backed planned run on the full install, `$CLI install --user` once per runner (the lean engine needs no install step, see the lean column). |
| stdout | `--version`: one text line. `install`: human text, not JSON. |
| stderr | empty on success. |
| Exits | 0 ok. 2 for an unknown command or a usage error. |
| Files | `install --user` writes `$HOME/.skywrights/{scripts,guides,agents,skywrights}`, `$HOME/.claude/{skills,agents}`. Planned runs read the runner scripts from `$HOME/.skywrights/scripts/flow-trust.py`. |
| Without install | Quick runs, previews, approval requests, `publish` and `retro` work. A driver-backed planned run exits **2** with `status: "blocked"`, `reason: "driver did not produce a result, check launcher and project setup"` and stderr `skywrights drive: flow-trust.py is not installed: ...`. |

### 2. Plan (preview and request)

```sh
$CLI run --ci --plan plans/NAME --launcher $LAUNCHER --dry-run       # preview a committed plan
$CLI run --ci --plan plans/NAME --launcher $LAUNCHER                 # request: stops for approval
$CLI run --ci --task "$TASK" --feature NAME --route auto --launcher $LAUNCHER   # task (one argv element)
```

* The task is a single argv element. It never appears in the result JSON.
* `--dry-run` never starts a worker and writes no state. A `--task` preview needs facts: an explicit `--route`
  plus `--scope FILE` (Quick) or `--assessment FILE`. `--route auto` without them exits 12, `planning_required`.
* A planless `--task` with a launcher drafts a plan under `.skywrights/state/draft/NAME/` (planner, scouts and
  independent plan review run; no builder) and stops with exit 10, `approval_required`, `plan` pointing at the
  draft. Repeat the identical request with `--approve DIGEST`.

Fields by result, taken from the key sets of the installed-wheel run (every key listed was present in every
result of that class; extra keys appear on drafts and resumes, so ignore unknown ones). **Common to every `run`
result:** `schema_version`, `status`, `exit_code`, `feature`, `operation` (`"run"`), `reason`, `execution_mode`
(`"ci"`), `requested_route`, `agent_calls`, `direct_agent_calls`, `driver_agent_calls`, `consultations`,
`duration_seconds`.

| Result (exit) | Fields beyond the common set |
|---|---|
| `preview` (0), planned plan | `approval_digest`, `approved_scope`, `coverage`, `execution_policy`, `model_policy`, `obligations`, `plan`, `reviewed_revision`, `selected_route`, `source`, `strategy` (no `delivery_id`/`attempt`: nothing is saved) |
| `preview` (0), Quick | `base`, `routing_reason`, `scope`, `selected_route`, `source`, `strategy` |
| `planning_required` (12), dry-run | nothing more |
| `planning_required` (12), not a dry-run | `attempt`, `delivery_id`, `next_action`, `outcome`, `reports` |
| `approval_required` (10) | the planned-plan preview fields plus `attempt`, `delivery_id`, `feature_accepted: false`, `next_action`, `outcome`, `reports`. A drafted plan also has `planning_scouts`, `steps`, `routing_reason`, `scope` |
| `clarification_required` (10), Quick | `attempt`, `base`, `delivery_id`, `model_policy`, `model_usage`, `next_action`, `outcome`, `preflight`, `repair_attempts`, `reports`, `routing_reason`, `scope`, `selected_route`, `source`, `strategy`; **no** `approval_digest`; the question is `reason` |
| `completed` (0), Quick | `attempt`, `base`, `delivery_id`, `gate_seconds`, `head`, `model_policy`, `model_usage`, `outcome`, `preflight`, `repair_attempts`, `reports`, `revision`, `routing_reason`, `scope`, `selected_route`, `source`, `strategy`, `verification {checks,passed,failed}` |
| `completed` (0), planned | `approval_digest`, `approved_scope`, `attempt`, `delivery_base`, `delivery_id`, `dispatch_digest`, `driver`, `driver_result`, `eval`, `event_cutoff`, `event_digest`, `evidence {tickets,review_base,reviewed,verified,revision,acceptance}`, `execution_policy`, `feature_accepted`, `gate_failures`, `gate_passes`, `model_policy`, `model_usage`, `obligations`, `outcome`, `preflight`, `reports`, `resolved`, `review_failures`, `reviewed_revision`, `reviews`, `revision`, `selected_route`, `source`, `stops`, `strategy` |
| `paused` (13, 15, 17) planned | the completed-planned set minus `eval` and `evidence`, plus `coverage`, `plan`, `next_action`, `terminal_reason` |
| `blocked` (12), Quick | the Quick-completed set plus `next_action` (`outcome.verification` is `inconclusive` or `incomplete`) |
| `blocked` (12), planned | the paused set (`terminal_reason: "blocked"`) |
| `blocked` (12, 16) before any work | `next_action`; usually `attempt`, `delivery_id`, `outcome`, `reports` and `preflight`; **absent** for `--resume` of an unknown feature (`reason: "could not save delivery result..."`) |
| `escalation_required` (11) | `attempt`, `delivery_id`, `feature_accepted`, `model_policy`, `next_action`, `outcome`, `preflight`, `reports`, `routing_reason`, `scope`, `selected_route: "careful"`, `source`, `strategy` (a dry-run escalation has no `next_action` or `outcome`) |

`outcome` is always the same eleven keys: `status`, `reason`, `exit_code`, `phase`, `revision`, `verification`,
`review`, `acceptance`, `execution_completed`, `delivery_accepted`, `scoped_success`. `next_action` is
`{action, evidence, owner}`.

Digest sensitivity: `approval_digest` covers the plan, project commands, launcher, model policy and the run's
limits (they are echoed in `execution_policy.limits`, whose keys are lower case: `gate_timeout`, `tickets_per_session`, `scouts`, `reviewers`, `drive_minutes` and the other tuning values; the flags `--plan-revisions`, `--plan-checklist`, `--plan-docs-fix` and `--claude-structured` appear as `plan_revisions`, `plan_checklist`, `plan_docs_fix` and `claude_structured`). Run the preview, the approving request and every resume with
the **same environment**; a different `--tickets-per-session` changes the digest.

### 3. Capture

`run --ci` writes exactly one JSON object (single line, newline-terminated, sorted keys) to stdout. Diagnostics go
to stderr; every success path observed has an empty stderr. The process exit equals `exit_code` inside the JSON.
Keep stdout bytes unchanged: `publish --result` compares them with the saved delivery.

### 4. Approve and clarify

| Situation | Exit | `status` | How to tell |
|---|---|---|---|
| A person must approve a plan | 10 | `approval_required` | has `approval_digest`; `next_action.action` mentions `--approve` |
| A person must answer a question | 10 | `clarification_required` | no digest; the question is `reason` and `next_action.action` |
| Wrong or stale `--approve` | 10 | `approval_required` | carries the **fresh** `approval_digest`; no worker started; no commit |

The reviewed scope is `approved_scope` (ticket numbers), `reviewed_revision` (the baseline), `approval_digest`,
`execution_policy` (launcher, `limits`, unattended policy), `obligations` (`checks` by name, gates, reviewers,
retries, `tickets_per_session`, `whole_delivery_review`, parked tickets) and `model_policy`. Command text, task text
and ticket titles are not in the JSON; review them from the repository and the plan. Approve by repeating the
**same request** with `--approve DIGEST`. Each saved decision, including an approval request, advances `attempt`.

### 5. Resume

```sh
$CLI doctor NAME --portable                                  # exit 0 = a fresh runner can continue; text on stdout
$CLI run --ci --launcher $LAUNCHER --resume NAME             # same delivery_id, attempt + 1
```

Exits 14 (time) and 15 (ticket) are both `status: "paused"`, `terminal_reason: "paused"`; only the exit code tells
them apart. A resume of a completed delivery returns 0 with `agent_calls: 0`. A **blocked** delivery (12) is not
retried: `--resume` returns 12 again, `agent_calls: 0`, `attempt` advanced. Restore the whole
`.skywrights/state/` folder and the exact commit before resuming; `doctor --portable` exits 1 when it cannot
continue.

### 6. Reports

`run` exports, after every saved decision, `.skywrights/state/exports/<delivery_id>/<attempt>/` (the path is the
`reports` field): `outcome.json`, `retro.json`, `retro.md`; a driver handoff or driver outcome adds `status.json`
and `report.txt`. `outcome.json` is `{attempt, base, delivery_id, feature, outcome, scope, strategy,
verification}`. `retro.json` equals `retro NAME --format json` at that moment.

An export is optional and never changes the decision. A file that cannot be written is left out, named in `export_failures` (and `warnings`), and `status`, `exit_code` and `outcome` stay as saved.

```sh
$CLI retro NAME --strict --format json        # exit 0 readable (including blocked/paused), 2 missing/incomplete/stale
$CLI retro NAME --format markdown             # '### Skywrights retrospective — NAME' then a metric table, exit 0
$CLI retro NAME                               # terminal text
```

Non-strict `retro` on an unknown feature: exit 0, stdout `null`, diagnostic on stderr. Strict: exit 2, stdout `null`.
A stale run (HEAD moved after verification) prints `status: "stale"` with exit 2 under `--strict`.
Removing the `exports/` folder changes nothing for `publish` or `retro`; the delivery record
(`delivery-NAME.json`) is the authority.

### 7. Verify

```sh
$CLI publish NAME --delivery-id ID --attempt N --revision SHA --baseline BASE \
     --approval DIGEST --ticket 01 --ticket 02 ... --result FILE --run-exit CODE      # planned
$CLI publish NAME --delivery-id ID --attempt N --revision SHA --baseline BASE \
     --quick-file notes/greeting.txt ... --result FILE --run-exit CODE                 # Quick
```

* Supply one `--ticket` per approved ticket **including parked ones**, or one `--quick-file` per allowed file.
  The inputs must come from the controller, not from the result being checked.
* Planned baseline = `delivery_base` (constant for the delivery). Quick baseline = the `base` of **that attempt**.
* `--result` and `--run-exit` are a pair: each alone is refused. `--run-exit` must be an integer (else exit 2).
  **They are optional for the CLI**: `publish` with neither exits 0 with `verified: true`. The producer-stdout and
  exit cross-check is therefore opt-in, and a controller must always supply both. The runner pins this for Quick and
  planned deliveries.
* Success: exit 0, stdout `{"delivery_id", "attempt", "revision", "strategy", "verified": true}`, empty stderr.
  Repeating the request returns the same JSON (idempotent).
* Refusal: exit **12**, stdout **empty**, one explanatory line on stderr. `verified: false` is never printed;
  require both exit 0 and `verified === true`.
* Refused: producer exit not 0; `--result` not one JSON object (garbage, empty, two objects, array); stdout that
  differs from the saved receipt (other delivery, attempt, status, scope, revision, `exit_code`, missing
  `outcome`); wrong delivery id, attempt, revision, baseline, approval digest, ticket list or Quick file list;
  dirty checkout; a revision other than the verified one (stale receipt); a superseded attempt; an unknown or
  deleted delivery record.
* Verify-only needs no credentials and no network. `--draft --repo --head --base` needs an authenticated `gh` and
  is outside this offline contract.

## Exit codes

| Code | `status` observed | Exercised by the runner |
|---|---|---|
| 0 | `completed`, `preview` | yes |
| 10 | `approval_required`, `clarification_required` | yes |
| 11 | `escalation_required` (protected path, risk) | yes (`exit-codes-11-13-17`) |
| 12 | `blocked`, `planning_required`; `publish` refusals | yes |
| 13 | `paused` (usage limit, driver path only) | yes |
| 14 | `paused` (`SKYWRIGHTS_DRIVE_MINUTES` elapsed) | **no** (needs a wall-clock minute) |
| 15 | `paused` (`--tickets-per-session`) | yes |
| 16 | `blocked` (launcher unavailable) | yes |
| 17 | `paused`, `terminal_reason: "dispatch_required"` | yes (`--launcher subagent`) |
| 18 | `WAKE waiting` of the unattended driver | **no** (needs an active worker) |
| 2 | usage error, unknown command, missing runner scripts | yes |

Any exit that is not in this list, any stdout that is not one JSON object where JSON is promised, any
`exit_code` mismatch and any contradictory fields (for example `completed` with `feature_accepted: false`) is a
**safe stop**: do not publish, preserve the checkpoint, show stderr to a person. Only exit 0 with the
acceptance fields below may continue to publication: planned `status == "completed"`,
`feature_accepted == true`, `outcome.delivery_accepted == true`, `outcome.revision == HEAD`; Quick
`outcome.scoped_success == true`.

## Files written

| Where | What |
|---|---|
| `.skywrights/state/` (self-ignoring) | `delivery-NAME.json` (private receipt), `reports/NAME.json`, `exports/<id>/<attempt>/...`, `routing-NAME.json`, `gate-NAME.log`, `gate-attempts/` |
| driver runs add | `flow-NAME.{state,log,trust,lock,supervisor-lock}`, `session-NAME` (**credentials**), `result-NAME.json` (driver result, private), `handoff-NAME.md`, `layout-NAME.json`, `progress-NAME.log`, `prompt-NAME-*.md`, `scout-NAME-*.txt`, `review-history/`, `eval/NAME/` |
| draft requests add | `draft/NAME/`, `reviewed-NAME.json`, `plan-review-NAME.txt` |
| the repository | the worker's commits; nothing is pushed, merged or deployed |
| `$HOME` | only `install --user` |

Never publish `session-NAME`, prompts or replies. The exported `outcome.json`, `retro.json`, `retro.md` carry no
agent text.

## Profiles

"core" means the contract depends on it. "removed" means the lean engine does not ship it (the command answers
"needs the full Skywrights install", exit 2); the contract does not depend on it. The lean engine is the
engine-only wheel `tools/build_engine.py` builds (see [Profiles in install.md](install.md#profiles)).

| Capability | Full (0.75.11) | Lean |
|---|---|---|
| `--version`, `run --ci` (preview, approval, resume, Quick, planned), `publish` verify-only, `retro`, `doctor --portable` | present | **core** |
| Launchers `subagent`, `fake:` | present | core (`fake:` needed for offline proof) |
| Launchers `claude`, `codex` | present | removed (provider clients stay in the full install) |
| `install --user` as a prerequisite of driver-backed planned runs | required | **none**: the engine lays out the runner scripts it ships on first use, under `$SKYWRIGHTS_HOME/engine/<version>-<hash>/` (default `~/.skywrights/engine/...`), so the contract needs no install step (`run_contract.py --no-install`) |
| `install`, `uninstall` | present | removed |
| `import`, `eval`, `report` | present | removed |
| `blocks` authoring | present | removed |
| `publish --draft` | present | removed; verify-only stays in core |
| `status`, `config`, `models`, `usage`, `mode-fit`, `reset`, `resume` (non-`run`), `drive` | present | not part of the contract; keep only what `run` needs |

`status NAME --json` reads the ticket graph (and the approved plan's progress). A direct (Quick) delivery has no ticket graph, so it exits **2** with a message saying so; read a Quick delivery's decision from the `run` JSON, `retro NAME` or its exports.

## Differences from the shared table

1. **Install profile.** There is no command that reports an install profile. Planned runs need `install --user`
   (or a repo-level install) first; without it `run` exits **2**, not a 1x code. Quick, previews, approval
   requests, `publish` and `retro` do not need it.
2. **Exit 2 exists.** Usage errors, unknown commands and the missing-runner case exit 2. The shared table lists
   only 0 and 10-18. Exit 2 from `run` may still print a JSON body (`status: "blocked"`, `exit_code: 2`).
3. **Task preview.** `run --task --route auto --dry-run` exits 12 `planning_required`; a task preview needs
   `--route` plus `--scope` or an `--assessment`. A planless task is drafted by a real (non-dry) request that ends at
   `approval_required`.
4. **Approval JSON.** `approval_digest` is the digest, `reviewed_revision` the baseline, `approved_scope` the
   tickets, `execution_policy.limits` and `obligations` the limits. The task text and command text are not in the
   JSON, only command names (`obligations.checks`).
5. **Stale digest.** A wrong or stale `--approve` is **exit 10** `approval_required` with the fresh digest, not an
   error exit. Nothing runs. The digest changes with the run's flags and `SKYWRIGHTS_*` environment.
6. **Attempts.** `attempt` advances on every saved decision: approval requests, wrong-digest repeats and no-op
   resumes. Publish the attempt printed by the final stdout.
7. **Baseline.** Planned deliveries keep one baseline (`delivery_base`); a Quick delivery's baseline (`base`) is
   per attempt.
8. **Handoff codes.** 13, 14, 15 and 17 are all `status: "paused"`; use the exit code (and `terminal_reason` for
   17 `dispatch_required`). 14 and 18 were not exercised.
9. **Launcher failures.** An unknown launcher name is exit 12; a missing `fake:` script or failed Quick agent is 16.
   Usage-limit exit 13 comes only from the driver path; a Quick call that fails the same way reports 16.
10. **`publish` output.** Success prints only `{delivery_id, attempt, revision, strategy, verified}`. Failure is
    exit 12 with empty stdout and text on stderr; there is no `verified: false` and no JSON error body.
11. **`retro` output.** It uses `schema`, not `schema_version`, and prints indented JSON. Non-strict `retro` exits 0
    for unavailable data (stdout `null`); a readable blocked or paused run exits 0 even with `--strict`.
12. **No engine version in results.** Version detection is `--version` only.
13. **`doctor --portable`** prints text and applies to planned deliveries only; for a Quick delivery it exits 1
    (no flow state files).
14. **Producer inputs are optional.** `publish` verifies without `--result` and `--run-exit` (see Verify). The
    cross-check that the producer stdout and exit match the saved receipt only happens when both are given.
15. **A blocked Quick run poisons the worktree.** Later runs in the same worktree exit 12, `blocked`, reason
    "another run has unverified work in this worktree", until the work is committed or discarded.
16. **Result files must live outside the checkout.** Writing stdout inside the repository changes the worktree
    and turns the next approving request into exit 10 `checkout changed during approval`.

Every deviation above stops safely when the controller follows the rules in this document, and no unparseable
stdout was found. Difference 14 is the one place the baseline is opt-in rather than enforced: a controller that
omits `--result`/`--run-exit` gets a verification without the stdout cross-check. That is how 0.75.11 works
(`tests/py/test_publish.py` does the same) and is reported for a decision, not treated as a bug.

## Not verified by the runner

Taken from [ci.md](ci.md), not observed here: exit 14 and its JSON shape, exit 18, `--amend` and a fresh digest after
added tickets, parked tickets in `--ticket`, that the digest also covers the launcher and model policy (only
`--tickets-per-session` was seen to change it), `publish --draft`, `SKYWRIGHTS_UNATTENDED` exit-code mode and the
real launchers. The superseded-attempt rule is pinned for Quick only; the planned scenario refuses a superseded
paused attempt but never a completed one. The only one-ticket plan that completes in the runner is the drafted one.
The engine probes optional `codeintel` and `pyrepnix` executables on `PATH`; the runner strips `PATH` to git, the
interpreter and the system folders so they never run.

## Scenario map

| Scenario (`--list`) | Covers |
|---|---|
| `preflight` | version line, help flags, `git` |
| `preview-dry-run` | planned and Quick previews, no state, no worker; auto-route preview exit 12 |
| `approval-required` | exit 10 shape, reviewed fields, no worker, clean checkout, reports |
| `stale-digest` | wrong digest, changed plan needs a fresh digest |
| `clarification-vs-approval` | exit 10 told apart by status and digest |
| `quick-success-publish` | clean Quick success, reports, publish, repeated publication, retro json/markdown |
| `publish-refusals` | bad JSON, exit mismatch, wrong inputs, dirty tree (25 refusals) |
| `stale-receipt` | HEAD moved after verification, `retro --strict` exit 2 |
| `superseded-attempt` | attempt 1 refused after attempt 2 |
| `missing-reports` | exports removed, delivery record removed, retro on unknown feature |
| `quick-blocked-verification` | exit 12, publish refuses both producer exits |
| `unknown-or-malformed` | usage errors, bad launcher, missing script, missing plan, unknown resume |
| `planned-two-story-handoff-resume` | multi-story plan, exit 15, doctor, resume, retro, planned publish matrix |
| `planned-blocked-not-retried` | blocked 12, resume stays blocked with no worker call, publish refused |
| `task-draft-approve-complete` | task draft, approval, stale digest, approved completion, verify |
| `exit-codes-11-13-17` | escalation, usage limit, external assignment |
