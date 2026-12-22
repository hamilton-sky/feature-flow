# Running skywrights in CI

[← Docs](README.md)

Use `skywrights run --ci` for an approved plan or a task routed through the [entry router](routing.md). CI receives structured decisions when work needs approval, recovery or clarification.

For a planned delivery require process exit 0, `status == "completed"`, `outcome.delivery_accepted == true` and an `outcome.revision` matching the commit sent to project CI. A Quick edit reports `outcome.scoped_success` for its verified revision. Retrospective export has its own exit status.

A CI runner needs no install step. The lean engine wheel (`python tools/build_engine.py`, see [Profiles](install.md#profiles)) runs `run --ci`, `retro`, `doctor` and `publish` (verify only) with the `subagent` or `fake:` launcher, and lays out its pinned runner on first use. `claude` and `codex` launchers, `publish --draft` and `retro --eval` need the full install and exit 2 on the engine. The [integration contract](integration-contract.md) lists every command, exit code and JSON field a controller may rely on.

## Planned delivery

1. Commit a plan, or request a draft through `run`. Review the scope, test and acceptance commands, mode, verification requirements, launcher, model settings, decision authority and limits from the preview.
2. Supply the reviewed digest from a protected job. Save the returned delivery ID, attempt number, initial baseline and exit code outside the workspace. Each subsequent job restores that delivery's private checkpoint.
3. Use `run --ci --resume` to continue. A missing or incompatible checkpoint stops execution. Restore the delivery record, driver result, event log, layout, session and any pending assignments together. The recovery check rejects rolled-back attempt numbers and changed assignment metadata before launching a worker. Keep the same authority and verification settings for every attempt.
4. Verify the saved decision against independently supplied inputs with `publish`. Require independent project CI and human review before merge.

`run` is the only way to run a plan, in CI and on a desk. `--ci` changes who answers a stop and nothing else: the same loop, delivery record, checkpoint, result file and exit codes. Without `--ci` the run is interactive, keeps the same bookkeeping and also prints friendly text on a terminal. A saved run keeps its mode: resume it in the mode it started in. There is no separate `drive` command and no legacy session path: use a fresh approved plan.

## Who answers a stop

Every stop has one kind and one answerer. The table is the same in both modes except for who is asked.

| Stop | Interactive | `--ci` |
|---|---|---|
| Question for the user (`ask-user`, exit 10) | The person | `SKYWRIGHTS_ON_ASK_USER=stop\|po` (default `stop`) |
| Plan gap that needs a repair | The person (on a terminal, or `--resume <feature> --repair`) | `SKYWRIGHTS_ON_REPAIR=stop\|allow` (default `stop`; at most 3 repairs, no check relaxed); `--resume <feature> --repair` is the person's yes in either mode |
| Re-plan (exit 11) | The person | Always stops with exit 11 |
| Plan approval, and approval of added tickets | The person, then the digest | `--approve <digest>` only |
| Engineering approval (exit 10) | The person | Stops with exit 10 |
| Limit, time or handoff (exit 13, 14, 15) | Tell the person, who resumes | Stops with 13, 14 or 15; resume in the next job |
| Spawn (`subagent` launcher, exit 17) | The skill spawns the named roles | Stops with 17; the controller dispatches |

"The person" is asked on the terminal when stdin and stderr are a terminal. Otherwise the run ends with the same result JSON and exit code a `--ci` run gives, and the caller (a skill, a script, a human) relays the question and calls `run` again. An interactive run never answers for the person, and `SKYWRIGHTS_ON_ASK_USER` and `SKYWRIGHTS_ON_REPAIR` are read only with `--ci`. A resume cannot switch modes.

To answer and continue, call `run` again with the feature:

```sh
skywrights run --resume <feature> [--answer TEXT]            # answer a question, or continue after a limit, time or handoff stop
skywrights run --resume <feature> --repair                   # the person's yes to the one plan repair the last run stopped on
skywrights run --resume <feature> --amend --approve <digest> # approve the added tickets that `--resume <feature> --amend --dry-run` previewed
skywrights run --plan plans/<feature> --approve <digest>     # approve a plan once, from the digest its `--dry-run` printed
skywrights run --resume <feature> --replan-prompt            # print the planner's re-plan prompt after exit 11: read-only, no token, exit 0
```

`--answer TEXT` appends the text under `## Consulted (user)` in the ticket that asked, commits that one file and carries on. It needs `--resume` and a run that stopped on a question. `--repair` is the person's explicit yes to the one plan repair the run stopped on (a ticket still unresolved after its attempts, or a plan that needs fixing). It needs `--resume` and a stop that said so, the same way `--answer` needs a question. The planner repairs the plan once, `repair-check` must pass, no check may be relaxed, and the rebuild still runs the gate and the reviews. At most 3 repairs a run and one per ticket, as with `SKYWRIGHTS_ON_REPAIR=allow`; a refused repair leaves the plan as it was and the stop stands. A repair that changes approved inputs (such as a ticket's `Touches:`) is not applied: it is saved as `.skywrights/state/repair-<feature>.patch`, the plan stays as approved, and the run stops with exit 10 and an approval request. A plain `--resume` still runs the approved plan. To accept the repair, `git apply` the patch, commit it, then preview and approve it with `--resume <feature> --amend --dry-run` and `--amend --approve <digest>`. It works in both modes: it is the person's yes, not a setting. After a spawn stop, the controller saves the reply files and runs `--resume <feature>`. After a re-plan stop, change the plan (a skill's planner does it, from the prompt `--replan-prompt` prints), then approve the added tickets with `--resume <feature> --amend`.

After `skywrights reset <feature>` the old delivery's records move to `.skywrights/state/reset-<feature>-<time>/` and `run --resume` no longer applies. Start again with `run --plan plans/<feature> --dry-run`, then `--approve <digest>`: committed tickets stay done and only the open ones are built.

`run` builds the tickets of a plan one at a time. It refuses a `lanes` setting other than `1` and ignores a plan's `Lanes:` line.

## Starting from a task

Use a trusted working branch, full history and a private directory outside the checkout. Run these examples in **separate jobs**. In the first job, capture the producer exit even when it pauses.

```sh
umask 077
run_exit=0
skywrights run --ci --task "$TASK" --feature "$FEATURE" --route auto --launcher claude \
  > "$PRIVATE/result.json" 2> "$PRIVATE/producer.err" || run_exit=$?
printf '%s\n' "$run_exit" > "$PRIVATE/producer.exit"
exit "$run_exit"
```

Use an always-run step to preserve evidence. If the JSON reports `approval_required` with a plan digest, review the actual draft, checks and policy. Keep the task and Git revision unchanged. After a human approves that exact digest, restore the draft checkpoint and repeat the request with the protected input.

```sh
skywrights run --ci --task "$TASK" --feature "$FEATURE" --route auto --launcher claude \
  --approve "$APPROVED_DIGEST"
```

Capture output and exit for every job as above using a fresh directory. A controller may recognize an expected approval or handoff as a successful **job** while retaining the nonzero **producer** exit. Never convert that pause into a successful delivery. The [17 phases](managed-delivery.md) show where the operator, controller and engine act.

The [ai-teammate pilot](https://github.com/hamilton-sky/ai-teammate/tree/main/pilot) illustrates separate plan, approval, resume and publication dispatches. Its target, policy and reporting requirements are specific to Baatra.

## Settings for a job nobody watches

| Setting | Use |
|---|---|
| `SKYWRIGHTS_UNATTENDED=1` | exit codes on, the session file kept after every call, optional evaluation after a successful decision |
| `SKYWRIGHTS_DRIVE_MINUTES=<n>` | hand back with `WAKE time` between steps after n minutes. Set it below the job's `timeout-minutes`, leaving room for one gate run (often 15 to 20 minutes), so the job never kills a conductor call halfway |
| `SKYWRIGHTS_ON_ASK_USER=po` | the product owner answers a ticket's question; the answer is logged as an assumption |
| `SKYWRIGHTS_ON_REPAIR=allow` | a plan gap gets a plan repair that may not relax any check (at most 3 repairs a run) |
| a re-plan | always stops: it waits for a person |

Leave the last three at `stop` until you have read a few runs' assumptions and repairs.

Unattended gates rerun unless the worker declares all external inputs. See [verification reuse](verification-contract.md#reusing-a-successful-gate). A readable `skywrights retro <feature> --strict --format json` can still report a blocked or waiting run. Require a successful execution, `completed` status, a current revision and `feature_accepted: true` for a planned feature.

## Exit codes

| Code | Reason | What the job should do |
|---|---|---|
| 0 | completed or preview | check the decision, revision and scope before publication |
| 10 | clarification or approval | show the question or request to the responsible person |
| 11 | escalation | review the route or replan |
| 12 | blocked or failed | inspect the reason and preserve the checkpoint |
| 13 | usage limit | retry after reset |
| 14, 15 | time or ticket handoff | save the checkpoint and resume |
| 16 | launcher unavailable | fix the runner |
| 17 | external assignment or other stop | inspect the reason and dispatch only the assigned roles |
| 18 | waiting | wait for the active worker |

Any nonzero process exit blocks publication. Examine `status`, `reason` and `next_action` for details. The lower-level driver result is private.

The optional [engineering decisions](routing.md#engineering-decisions) in `engineering_decisions` include deferred work. A request for engineering approval wakes the driver with `ask-user` and a missing prerequisite with `stop`. Preserve the private result and worktree. Unattended repairs cannot expand the approved inputs.

The private driver result file holds `reason`, `text`, `tickets` (number, title, status, story, level), `eval`, `limit_reset`, `assumptions` and `repairs`. Session credentials are redacted. Keep agent text private and review any excerpts before publication.

`driver_agent_calls` counts agent launcher processes started during this driver invocation. In `run --ci` output, `agent_calls` is the sum of `direct_agent_calls` started by `run` and `driver_agent_calls` started by the loop. A resume counts new launches only. The counters exclude external handoffs and provider requests made within a launcher process.

## What the next job needs

- Restore the private state directory for the exact prior job and the exact commit that job saved. The directory contains the session token, assigned prompts and agent replies. Keep it in access-controlled runner storage. Keep credentials out of shared caches, exported artifacts and Git.
- Check out full history and install the same Skywrights version and launcher used by the prior job.
- Run `skywrights doctor "$FEATURE" --portable` for planned work. It checks the saved session, required commits and any pending dispatch. Then use `skywrights run --ci --resume "$FEATURE" --launcher "$LAUNCHER"`.
- When a runner dies mid-operation, inspect the recorded step, Git history and saved replies before resuming. Use `SKYWRIGHTS_DRIVE_MINUTES` to end a job between steps.

## Recover from inconclusive acceptance

If the result says `acceptance_inconclusive`, preserve the checkpoint and read the private diagnostics identified in the result. Check the runtime version, fixtures, service availability and deadlines for both the request and the response body. A harness error cannot establish a product failure.

After restoring the approved environment, rerun the acceptance command on the saved commit and resume the same delivery. Leave the saved decision intact so the conductor can run the checks again. If the command, acceptance tests or existing obligations must change, review a revised plan and its new approval before building. Adding a repair ticket alone cannot authorize a change to those checks.

## Planned CI example

Run the preview on the same baseline and with the same launcher and policy you will use in CI. Store the reviewed approval digest in the job inputs. This example assumes Skywrights and the authenticated launcher are installed.

```sh
set -eu
skywrights run --ci --plan "plans/$FEATURE" --launcher "$LAUNCHER" --dry-run
RUN_EXIT=0
skywrights run --ci --plan "plans/$FEATURE" --launcher "$LAUNCHER" \
  --approve "$APPROVED_DIGEST" > "$CI_RESULT_FILE" || RUN_EXIT=$?
[ "$RUN_EXIT" = 0 ] || exit "$RUN_EXIT"
jq -e --arg revision "$(git rev-parse HEAD)" \
  '.status == "completed" and .outcome.delivery_accepted == true and .outcome.revision == $revision' \
  "$CI_RESULT_FILE"
```

Write `CI_RESULT_FILE` to a private location outside the checkout, or under the ignored state directory. Run `skywrights retro "$FEATURE" --format markdown` in a separate summary step that runs after both success and failure. Use the run's exit code and JSON to decide whether to retry, ask for approval or open a draft PR. A maintainer checks the draft and the project's independent CI before merge.

## Approve additional tickets

At a clean ticket boundary, commit **only new open tickets and revisions of open tickets not built yet** (a re-plan revises and folds them). Preserve built tickets, checks, acceptance tests, spec and policy. Review the full inventory, `added_tickets` and `revised_tickets` before supplying a fresh approval. A plan repair the person accepted (below) is the one amendment allowed in the middle of a ticket: it revises the ticket the run stopped on.

```sh
skywrights run --ci --resume "$FEATURE" --launcher "$LAUNCHER" --amend --dry-run
skywrights run --ci --resume "$FEATURE" --launcher "$LAUNCHER" --amend --approve "$AMENDMENT_DIGEST"
```

When the final reviewer rejects an approved delivery, read the private findings named in `next_action.evidence`. Include the repair in the added ticket. Resuming alone cannot replace that verdict. The next whole-delivery review receives the earlier findings. An exhausted approved time budget stops the run without switching to lighter reviews.

Approval links the amendment to its parent. The original delivery ID, baseline and completed tickets survive. The final checks and review cover the expanded delivery. Changes to built tickets or existing obligations require a separately reviewed plan.

## Verify and optionally open a draft

Use a pinned Skywrights installation and a protected job with the private checkpoint, full history, the same plan layout and the exact checked-out commit. Require success of the producing job first. Supply the independently reviewed scope and digest, the original baseline, the expected job identity and the revision submitted to CI. Keep the private state out of source control and public artifacts. Hashes detect inconsistent records. They do not authenticate a runner or protect against a writer replacing all records.

```sh
skywrights publish "$FEATURE" --delivery-id "$DELIVERY_ID" --attempt "$ATTEMPT" \
  --revision "$CI_COMMIT_SHA" --baseline "$BASELINE" --approval "$APPROVED_DIGEST" \
  --result "$CI_RESULT_FILE" --run-exit "$RUN_EXIT" --ticket 01 --ticket 02
```

Repeat `--ticket` for **every** approved ticket including parked tickets. Use the latest approved digest after an amendment. For Quick, replace the approval and ticket arguments with repeated `--quick-file` arguments for the exact allowed files. The [sample job script](../examples/ci/verify-delivery.sh) also checks the saved stdout and producing process exit.

The sample uses `sh` and the installed CLI. The CLI requires both producer inputs when opening a draft. Pass the original stdout file, including all result fields. Capture the producing command’s exit code before running other commands. Export `RUN_EXIT`, `CI_RESULT_FILE`, `CI_COMMIT_SHA`, `BASELINE`, `FEATURE`, `DELIVERY_ID`, `ATTEMPT`, `STRATEGY` (planned or direct) and, for a plan, `APPROVED_DIGEST`. Run `sh examples/ci/verify-delivery.sh 01 02` or pass each Quick file as one quoted argument. Set `OPEN_DRAFT=1`, `REPO`, `HEAD_BRANCH` and `BASE_BRANCH` only in the authorized publication job.

Verification is local by default. To open or reuse a matching GitHub draft on an **already pushed** branch, append `--draft --repo OWNER/REPO --head BRANCH --base main`. Give only this trusted step access to the authenticated GitHub CLI. Fetch both branches with full history in the protected checkout. The CLI checks the remote head and compares the merge base with the reviewed baseline. It rejects unrelated work before the baseline, allowing a committed plan in the approved plan folder for planned deliveries. It also rejects conflicting open PRs and checks the draft again after creation. If the call times out, inspect the branch before retrying. Skywrights never pushes, marks ready, merges or deploys. Use a separate project workflow to verify the submitted commit with a clean checkout.

## Completing a truncated paired reply

When the conductor reports that one paired reply is missing its final `REVIEW: FAIL` line, have the reviewer assigned to that reply add the line to the original file. Keep both replies in their assigned files and submit the pair again through its first reply file. With the external launcher, rerun the driver using the original session.

The conductor preserves the negative findings while the verdict is incomplete. It checks the original prompts, reviewed revision and approved plan before it uses the completed pair. An engineering approval or prerequisite stop still requires the action stated by the conductor.

### Claude response validation and draft revision

Starting in 0.75.0, set `--claude-structured` for Claude Code JSON schemas on automatic routing, feature planning, plan review, ticket building and ticket review. Keep the setting unchanged across approval and resume. Named agents may return one complete JSON document in a successful result, optionally inside one JSON fence. From 0.75.1 a successful named role can also return the complete Skywrights text contract when the structured field is absent. The original footer and the converted fields must both validate. Automatic routing still requires JSON. Duplicate keys, conflicting verdicts and invalid engineering decisions stop execution. Existing role checks still apply.

From 0.75.2, structured Claude decoding makes at most one deterministic correction per response. It drops an empty routing question when no consultation is requested, or removes one last line in the JSON body exactly matching the separate valid verdict. Conflicts, further duplicates, missing evidence and unanswered consultation requests still stop execution. No additional agent or tool runs. Private diagnostic reasons are `corrected_empty_question` and `corrected_duplicate_verdict`. The plan revision budget is independent.

From 0.75.3, the same one-correction budget may instead handle an `inform` reason between 401 and 4096 printable characters. The short reason must fit at a sentence boundary. Skywrights retains the full explanation in the role reply and records `corrected_inform_reason` in private diagnostics. Requests, blockers and deferrals remain subject to the original limits.

Set `--private-diagnostics DIR` to an existing absolute private directory outside the repository to retain automatic routing responses and corrected or rejected structured responses with a reason code. Keep it encrypted and out of public logs. Treat provider output as sensitive untrusted data. Without this directory the structured transport emits only an error code. Planning stops from the text engineering parser also save the rejected text privately under the feature state.

Use [the supervised planning contract](planning-contract.md) for the optional browser checks and `--plan-checklist` for an evidence record covering every planning check.

Set `--plan-revisions` to let a new draft receive one correction for grouping, story structure, hidden Answer proof or a valid negative plan review in the same run. The engine saves the prior files and findings under private state, checks the Git baseline, requires a changed draft and repeats validation and independent review. A second failure stops. Malformed decisions and authorization requests do not trigger revision. An accepted review still needs explicit approval of the new digest. Existing failed GitHub jobs cannot be resumed by enabling these options.

## Standalone status handoff

A standalone task ends with `Status: resolved`. Only a claimed story ticket uses `Status: submitted` for conductor verification. From 0.75.4 a clean managed serial build with a retry remaining can pause at exit 15 with `ticket_status_mismatch`. Inspect the ticket, implementation, test evidence, attempt note and saved revision. If appropriate, run the portable doctor and resume the same approved delivery. The recovery builder rechecks the evidence and may commit only the standalone status change. Verification and reviews run normally afterward.

A repeated submission stops with `ticket_status_repeated`. Dirty inputs, changed checkpoints and exhausted retries cannot authorize a correction. Never restore an earlier failed attempt as a successful pause.

### Engineering records in named Claude replies

When a successful named agent returns the text contract, Skywrights 0.75.5 accepts complete, flush-left `ENGINEERING:` JSON records among the findings before `STATUS:`. The original and rendered responses must both meet the role and engineering contracts. Private diagnostics label this layout `interleaved_engineering`. Fenced records, conflicting controls, records after status and invalid JSON remain errors. A structured output field, when present, remains authoritative.

A valid `PLAN-REVIEW: FAIL` can trigger the existing single revision with `--plan-revisions`. A second rejection stops the run. Approval still applies to the exact independently reviewed plan. During review check the full file list on the test-only commit and reproduce the intended failing assertion there. Mutation checks must match once in their declared scope, fail safely on drift and leave the original checkout intact.
