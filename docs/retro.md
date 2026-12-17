# Run retrospectives

[CI guide](ci.md) · [Docs index](README.md)

From the repository root, read the most recent snapshot for a feature.

```sh
feature-flow retro customer-export
feature-flow retro customer-export --format markdown
feature-flow retro customer-export --format json
```

Omit the feature to select the newest report or drive result by file modification time. Always name the feature in CI, especially when multiple jobs share a checkout.

Each `run` outcome and `drive` handoff can write a snapshot to `.feature-flow/state/reports/<feature>.json`. The top-level metrics reflect current evidence when read through `feature-flow retro`. Each saved driver result records the event cutoff, event digest and available commit revision at the handoff. The ordered `attempts` list preserves prior planning decisions, failures, pauses and resumes. The report command can also read a previous release's `result-<feature>.json` with its matching log. It never launches an agent or changes verification requirements.

## CI summary

After the execution step, add these steps to a GitHub Actions job.

```yaml
- name: Summarize the run
  if: always()
  continue-on-error: true
  run: feature-flow retro customer-export --format markdown >> "$GITHUB_STEP_SUMMARY"
- name: Export metrics
  if: always()
  continue-on-error: true
  run: feature-flow retro customer-export --format json > retro.json
- uses: actions/upload-artifact@v4
  if: always()
  continue-on-error: true
  with:
    name: customer-export-retrospective
    path: retro.json
```

Use the execution exit code for job status. The report command returns success for unavailable data, writes a diagnostic to stderr and emits `null` in JSON mode. In a reused workspace a job interrupted before writing its result can leave a previous report in place. Use a clean checkout or a matching saved run. Upload only the exported report. The surrounding state directory can contain session credentials.

## Reading the metrics

JSON schema 1 includes the feature identifier, status, recommendations and available measurements. The report excludes agent replies, ticket titles, commands, wake text and session secrets. Keep feature names suitable for the intended audience.

- Direct runs can supply a requested and selected route, agent calls, repair attempts and verification outcome counts. `direct_attempt_totals` aggregates available gate failures, agent calls and repairs from non-driver attempts. `run_agent_calls_total` includes known pre-drive agent calls from the run wrapper. Driver activity is measured separately using its build and review events.
- In a driver outcome, `feature_accepted` records whether the run reached its successful terminal state. A newer manual stop updates the outcome from the conductor log. When newer activity or a revision change leaves the outcome unverified, the status is `stale` and `feature_accepted` is `null`. Use `feature-flow retro <feature> --format json` for the current CI view. `resolved` counts ticket states, so all tickets may be resolved while feature acceptance is still blocked. A known review-limit stop includes `review_round_limit` when available and a numeric `affected_ticket` when the driver names one or a final review identifies one known ticket. Use `feature-flow doctor <feature>` to locate retained local review evidence and inspect engineering blockers.
- `terminal_reason` is a stable category and `next_action` gives an action and evidence location. For rejected drafts, read the reviewer reply in the local `.feature-flow/state/plan-review-<feature>.json` file. Keep this file local because reviewer text may contain project details.
- For a planned run, duration spans the first and last dated log events including waits. Driver metrics are cumulative across wake snapshots for the same log. Use the top-level retrospective for current totals. Gate seconds sum reported command times, which can overlap in parallel runs. Plan repairs count unattended plan repairs. Catches use the same events as `feature-flow eval`.
- Consultations are grouped by role. Planned runs count recorded consultant answers, including referrals to the user. Direct runs count requested consultations.
- Missing fields mean the measurement was unavailable. A completed run can have earlier failures. The recommendations flag repeated gate failures or repairs, escalations, questions referred to a person and at least five minutes of measured gate work.

For an inconclusive tester run, check the private logs in `.feature-flow/state/acceptance-attempts/`. They may contain project output. Keep them out of public CI artifacts.

Reports are informational. They do not change project settings or serve as approval evidence.
