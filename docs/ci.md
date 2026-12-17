# Running feature-flow in CI

[← Docs](README.md)

A CI job has nobody to answer a question, and its machine is thrown away when the job ends. This page shows how to build a feature in GitHub Actions with `drive`, carry the run across jobs, and read what happened. Every setting here is opt-in: an interactive run behaves as before.

For task or ticket input, use [the entry router](routing.md) with `feature-flow run --ticket request.md --launcher codex --ci`. Require exit code 0 and JSON status `completed` before reporting success. For a job summary and shareable metrics see [retrospectives](retro.md). The following guide covers the lower-level driver and its saved state.

## The shape of a run

1. **Plan** in a Claude Code session as usual (`/feature-flow <feature> <mode> agent`) and end it once the plan is committed. (That session can also build the whole feature itself; the steps below are for building from a plain shell, which needs no session to stay alive.)
2. **Build** with `feature-flow drive <feature> --start` in the first job. drive takes the feature (`FLOW_TRUST=new`, `FLOW_DRIVER=agent`), runs each builder, tester and reviewer with the Claude launcher, and stops with one `WAKE` line.
3. **Carry on** in a later job with `feature-flow drive <feature> --from-state`, after restoring `.feature-flow/state/` and checking out the pushed branch.
4. **Read the result** from `.feature-flow/state/result-<feature>.json` and the exit code, and open or update a draft PR.

## Settings for a job nobody watches

| Setting | Use |
|---|---|
| `FLOW_UNATTENDED=1` | exit codes on, the session file kept after every call, automatic evaluation under `.feature-flow/state/eval/<feature>/`, with the path in the result’s `eval` field |
| `FLOW_DRIVE_MINUTES=<n>` | hand back with `WAKE time` between steps after n minutes. Set it below the job's `timeout-minutes`, leaving room for one gate run (often 15 to 20 minutes), so the job never kills a conductor call halfway |
| `FLOW_ON_ASK_USER=po` | the product owner answers a ticket's question; the answer is logged as an assumption |
| `FLOW_ON_REPAIR=allow` | a plan gap gets a plan repair that may not relax any check (`FLOW_REPAIR_MAX`, default 3) |
| `FLOW_ON_REPLAN` | always `stop`: a re-plan waits for a person |

Leave the last three at `stop` until you have read a few runs' assumptions and repairs.

Unattended gates rerun unless the worker declares all external inputs. See [verification reuse](verification-contract.md#reusing-a-successful-gate). A readable `feature-flow retro <feature> --strict --format json` can still report a blocked or waiting run. Require a successful execution, `completed` status, a current revision and `feature_accepted: true` for a planned feature.

## Exit codes

| Code | Reason | What the job should do |
|---|---|---|
| 0 | `done` | push, open the PR, attach `eval.json` |
| 10 | `ask-user` | push, open a draft PR with the question from `text` |
| 11 | `replan` | push, ask a person for a re-plan |
| 12 | `stop` | push, show `text` to a person |
| 13 | `limit` | push, save state, run again after `limit_reset` |
| 14 | `time` | push, save state, start the next job with `--from-state` |
| 15 | `handoff` | as `time` |
| 16 | `launcher` | the agent CLI is missing or failed to start: fix the runner |
| 17 | `spawn` | dispatch the pending roles from the private assignment file and resume with their saved replies |
| 17 | other | show `text` to a person |
| 18 | `waiting` | wait for the active worker to return, then resume the session |

The optional [engineering decisions](routing.md#engineering-decisions) in `engineering_decisions` include deferred work. A request for engineering approval wakes the driver with `ask-user` and a missing prerequisite with `stop`. Preserve the private result and worktree. Unattended repairs cannot expand the approved inputs.

The result file holds `reason`, `text`, `tickets` (number, title, status, story, level), `eval`, `limit_reset`, `assumptions` and `repairs`. Session credentials are redacted. Keep agent text private and review any excerpts before publication.

`driver_agent_calls` counts agent launcher processes started during this driver invocation. In `run --ci` output, `agent_calls` is the sum of `direct_agent_calls` started by `run` and `driver_agent_calls` started by `drive`. A resume counts new launches only. The counters exclude external handoffs and provider requests made within a launcher process.

## What the next job needs

- All of `.feature-flow/state/`. It holds `session-<feature>` (mode 0600) with the token, so keep it in a cache or artifact of a private repo, never in a commit or a public artifact.
- The pushed branch with **full history**: `actions/checkout` with `fetch-depth: 0`. A shallow clone cannot find the run's commits.
- The **same feature-flow version, installed the same way** (for example `uv tool install feature-flow-cli==0.59.0` then `feature-flow install --user`). Since 0.58.0 the digest names installed files by where they are installed, not by absolute path, so the same version on a new runner matches.

`feature-flow doctor <feature> --portable` checks all of this read-only and exits 1 with one fix per failing row. Run it before `--from-state`.

A job killed in the middle of a conductor call leaves `flow-<feature>.step` behind, and only a person can say whether that step finished. `FLOW_DRIVE_MINUTES` exists so this does not happen.

## Example workflow

```yaml
name: build feature
on:
  workflow_dispatch:
    inputs:
      feature: {required: true}
      resume: {type: boolean, default: false}

jobs:
  build:
    runs-on: ubuntu-latest
    timeout-minutes: 120
    permissions:
      contents: write
      pull-requests: write
    env:
      FEATURE: ${{ inputs.feature }}
      FLOW_UNATTENDED: "1"
      FLOW_DRIVE_MINUTES: "95"
      ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
    steps:
      - uses: actions/checkout@v4
        with:
          ref: ai/${{ inputs.feature }}
          fetch-depth: 0
      - uses: astral-sh/setup-uv@v6
      - run: |
          uv tool install feature-flow-cli==0.59.0
          feature-flow install --user
          npm install -g @anthropic-ai/claude-code
      - uses: actions/cache/restore@v4
        if: inputs.resume
        with:
          path: .feature-flow/state
          key: ff-state-${{ inputs.feature }}-${{ github.run_id }}
          restore-keys: ff-state-${{ inputs.feature }}-
      - name: Check the restored run
        if: inputs.resume
        run: feature-flow doctor "$FEATURE" --portable
      - name: Drive
        id: drive
        run: |
          set +e
          if [ "${{ inputs.resume }}" = "true" ]; then
            feature-flow drive "$FEATURE" --from-state
          else
            feature-flow drive "$FEATURE" --start
          fi
          echo "code=$?" >> "$GITHUB_OUTPUT"
      - uses: actions/cache/save@v4
        if: always()
        with:
          path: .feature-flow/state
          key: ff-state-${{ inputs.feature }}-${{ github.run_id }}-${{ github.run_attempt }}
      - name: Push the branch
        if: always()
        run: git push origin HEAD
      - name: Report
        if: always()
        run: |
          jq '{reason, text, tickets, assumptions, repairs}' ".feature-flow/state/result-$FEATURE.json"
          case "${{ steps.drive.outputs.code }}" in
            0) echo "done" ;;
            13|14|15) echo "run this workflow again with resume: true" ;;
            18) echo "wait for the active worker to return, then resume: true" ;;
            *) exit 1 ;;
          esac
```

Adapt the PR step to your own setup. The draft PR should list `assumptions` and `repairs` from the result file, so the reviewer reads them first.

## Completing a truncated paired reply

When the conductor reports that one paired reply is missing its final `REVIEW: FAIL` line, have the reviewer assigned to that reply add the line to the original file. Keep both replies in their assigned files and submit the pair again through its first reply file. With the external launcher, rerun the driver using the original session.

The conductor preserves the negative findings while the verdict is incomplete. It checks the original prompts, reviewed revision and approved plan before it uses the completed pair. An engineering approval or prerequisite stop still requires the action stated by the conductor.
