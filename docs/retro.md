# Run retrospectives

[CI guide](ci.md) · [Docs index](README.md)

From the repository root, read the most recent snapshot for a feature.

```sh
feature-flow retro customer-export
feature-flow retro customer-export --format markdown
feature-flow retro customer-export --format json
```

Omit the feature to select the newest report or drive result by file modification time. Always name the feature in CI, especially when multiple jobs share a checkout.

A direct run and each `drive` handoff, including pauses and failures, can write a local snapshot to `.feature-flow/state/reports/<feature>.json`. The next snapshot for that feature replaces it. The report command can also read a previous release's `result-<feature>.json` with its matching log. It never launches an agent or changes verification requirements.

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

- Direct runs can supply a requested and selected route, agent calls, repair attempts and verification outcome counts.
- For a planned run, duration spans the first and last dated log events including waits. Gate seconds sum reported command times, which can overlap in parallel runs. Plan repairs count unattended plan repairs. Catches use the same events as `feature-flow eval`.
- Consultations are grouped by role. Planned runs count recorded consultant answers, including referrals to the user. Direct runs count requested consultations.
- Missing fields mean the measurement was unavailable. A completed run can have earlier failures. The recommendations flag repeated gate failures or repairs, escalations, questions referred to a person and at least five minutes of measured gate work.

Reports are informational. They do not change project settings or serve as approval evidence.
