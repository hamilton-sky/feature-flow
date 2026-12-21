# Run retrospectives

[CI guide](ci.md) · [Docs index](README.md)

From the repository root, read the most recent snapshot for a feature.

`run` saves its decision and attempt history to the private `.skywrights/state/delivery-<feature>.json` record. When the snapshot matches the current revision and event log, the JSON export includes the delivery ID, attempt number and saved outcome. A completed Quick snapshot becomes stale when its verified commit or clean worktree changes. Keep the delivery record with the matching private checkpoint.

```sh
skywrights retro customer-export
skywrights retro customer-export --format markdown
skywrights retro customer-export --format json
```

`retro` is part of the lean engine as well as the full install; its `--eval` view is not (it needs the full install). `--report`, `--usage` and `--models` print what a run did, the tokens it recorded and the role assignments, and take no `--format` or `--strict`. Omit the feature to select the newest report, drive result, or conductor log by file modification time. Always name the feature in CI, especially when multiple jobs share a checkout.

Each `run` outcome and `drive` handoff can write a snapshot to `.skywrights/state/reports/<feature>.json`. The top-level metrics reflect current evidence when read through `skywrights retro`. Each saved driver result records the event cutoff, event digest and available commit revision at the handoff. The ordered `attempts` list preserves prior planning decisions, failures, pauses and resumes. The report command can also read a previous release's `result-<feature>.json` with its matching log. It never launches an agent or changes verification requirements.

## Per-attempt reports

After a saved decision, `run` attempts to export `outcome.json`, `retro.json` and `retro.md` in `.skywrights/state/exports/<delivery-id>/<attempt>/`. A driver handoff also exports `status.json` and `report.txt` when available. The inventory distinguishes approved, ready, pending, missing and unapproved tickets. Its `outstanding` list identifies unfinished checks, acceptance, inventory and reviews. A failed export produces a warning and the other reports can still be written. Check the `reports` path and any warnings in the result. Keep these files private.

A reporting failure cannot change the saved decision. A managed delivery with missing evidence cannot regain acceptance from a log line. Use [publish](ci.md#verify-and-optionally-open-a-draft) for the final CI check. A successful Retro command means its summary is readable, including when the delivery is paused or blocked.

## Which JSON should a controller use?

| File or stream | What it answers |
| --- | --- |
| Original `run --ci` stdout and process exit | What did this attempt decide? Preserve both unchanged for `publish --result` and `--run-exit`. |
| Private delivery record and driver result | Can the engine reconcile the latest attempt, pending work and saved decision? Restore the entire checkpoint. |
| `outcome.json` | What outcome was exported for this attempt? |
| `retro.json` and `retro.md` | What happened over time, which attempts paused or failed and what is still open? |
| `status.json` and `report.txt` | What was the ticket inventory and driver report when available? |

Record the exit of each export separately. Keep the raw state private even if you share an inspected summary. The [publication check](ci.md#verify-and-optionally-open-a-draft) compares the producer result to the saved delivery and independent job inputs.

## CI summary

In a private GitHub Actions job, export only the sanitized summary if the audience may see the feature name and metrics. Keep the files outside the checkout so the publication check sees a clean worktree.

```yaml
- name: Summarize the run
  if: always()
  continue-on-error: true
  run: skywrights retro customer-export --format markdown >> "$GITHUB_STEP_SUMMARY"
- name: Export metrics
  if: always()
  continue-on-error: true
  run: skywrights retro customer-export --strict --format json > "$RUNNER_TEMP/retro.json"
- uses: actions/upload-artifact@v4
  if: always()
  continue-on-error: true
  with:
    name: customer-export-retrospective
    path: ${{ runner.temp }}/retro.json
```

Use the execution exit code for job status. By default, the report command preserves its historical exit status of 0 for unavailable data, writes a diagnostic to stderr and emits `null` in JSON mode. Add `--strict` to exit 2 when the current outcome is missing, incomplete or stale. A readable blocked or waiting outcome still counts as a successful export. The unattended driver exits 18 for `WAKE waiting` when it finds an active worker. In a reused workspace a job interrupted before writing its result can leave a previous report in place. Use a clean checkout or a matching saved run. Upload only the exported report. The surrounding state directory can contain session credentials.

## Reading the metrics

JSON schema 1 includes the feature identifier, status, recommendations and available measurements. The report excludes agent replies, ticket titles, commands, wake text and session secrets. Keep feature names suitable for the intended audience.

- Direct runs can supply a requested and selected route, agent calls, repair attempts and verification outcome counts. `direct_attempt_totals` aggregates available gate failures, agent calls and repairs from non-driver attempts. Each attempt's `agent_calls` counts launched agent processes, including direct calls from the run wrapper and launches from the driver. `run_agent_calls_total` sums known calls across attempts. `direct_agent_calls_total` and `driver_agent_calls_total` sum the available breakdowns. Older reports can lack driver call counts. Build and review events count workflow actions independently of launcher activity.
- In a driver outcome, `feature_accepted` records whether the run reached its successful terminal state. A newer manual stop updates the outcome from the conductor log. When newer activity or a revision change leaves the outcome unverified, the status is `stale` and `feature_accepted` is `null`. Use `skywrights retro <feature> --format json` for the current CI view. `resolved` counts ticket states, so all tickets may be resolved while feature acceptance is still blocked. A known review-limit stop includes `review_round_limit` when available and a numeric `affected_ticket` when the driver names one or a final review identifies one known ticket. Use `skywrights doctor <feature>` to locate retained local review evidence and inspect engineering blockers.
- `terminal_reason` is a stable category and `next_action` gives an action and evidence location. For rejected drafts, read the reviewer reply in the local `.skywrights/state/plan-review-<feature>.json` file. Keep this file local because reviewer text may contain project details.
- Duration spans the first and last substantive dated events. Repeated polling, resume observations, duplicate terminal observations and external prompt retrieval do not extend the span. Time between substantive events includes waiting. Driver metrics are cumulative across wake snapshots for the same log. Use the top-level retrospective for current totals. Gate seconds sum reported command times, which can overlap in parallel runs. Plan repairs count unattended plan repairs. Catches use the same events as `skywrights retro --eval`.
- Consultations are grouped by role. Planned runs count recorded consultant answers, including referrals to the user. Direct runs count requested consultations.
- A native `DONE` can be reported without a driver snapshot when its recorded revision matches the clean checkout. A native `WAIT` reports `waiting` and names the next action. `review_failures` counts negative verdicts separately from gate failures, and `gate_passes` counts recorded green gate events. An exhausted story review includes the affected story, the failed verdict count and the repair limit.
- Where native build, review, test, consultation or scout prompts were delivered to an external conductor session, the `external_assignments`, `external_returns`, `external_retries` and `external_rejections` metrics count observed jobs by identity. `external_scout_assignments` and `external_scout_returns` are the scout subset of those totals. These metrics measure prompt handoffs and recorded dispositions. External assignments do not contribute to `agent_calls`.
- Missing fields mean the measurement was unavailable. A completed run can have earlier failures. The recommendations flag repeated gate failures or repairs, escalations, questions referred to a person and at least five minutes of measured gate work.

For an inconclusive tester run, check the private logs in `.skywrights/state/acceptance-attempts/`. They may contain project output. Keep them out of public CI artifacts.

Reports are informational. They do not change project settings or serve as approval evidence.
