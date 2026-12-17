# Choosing repository checks

Keep project checks in the repository's existing commands file. A project can use its own scripts, a tool that orchestrates existing checks, or both. Use one owner per check to avoid running the same suite twice.

```mermaid
flowchart LR
    Repo[Project commands] --> Ready[Read-only readiness probe]
    Ready --> Run[Feature Flow]
    Run --> Checks[Project build, tests and lint]
    Run --> Behavior[Named acceptance checks]
    Checks --> Review[Review and outcome]
    Behavior --> Review
    Inventory[Optional repository audit] -. reports gaps .-> Repo
```

## Python

[PyRepnix](https://github.com/hamilton-sky/pyrepnix) inventories the checks a repository has configured. Feature Flow already supports its before-and-after [health report](commands-and-settings.md#code-health) when installed. Use `pyrepnix audit --format json` to inspect configuration and `pyrepnix check lint --format json` to run a configured lint provider. A required check belongs in a gate. Avoid duplicating a gate that already runs Ruff.

## JavaScript and TypeScript

[RepNix](https://github.com/zakaihamilton/repnix) has the same general purpose. Its audit JSON and CLI options differ from PyRepnix. Pin a version in your project, use repository scripts and check what the tool actually executed. For example, a repository with existing test and typecheck scripts can add a separate npm script called `health:inventory` that runs `repnix audit --format json`. Keep its output in a separate CI step for the team to inspect. To require a particular check, keep the existing command or select a configured provider through a separate wrapper.

```text
Health: off
Preflight: npm run smoke
Test: npm test
Typecheck: npm run typecheck
Build: npm run build
Acceptance: node plans/discovery/acceptance/discovery.mjs
Acceptance criteria: city-search, data-city, approved-only, visual, economic, open-now, friday, empty-invalid
```

Here `Health: off` disables the automatic Python health check in a Node-only project. Do not point a script named `test` at an orchestrator that dispatches back to `test`. Keep an audit advisory unless the project explicitly defines blocking conditions. Do not infer test counts from the number of providers, findings or categories. Use the [verification contract](verification-contract.md) for acceptance.

## What the trial measured

On a Feature Flow snapshot at 7e4d173, PyRepnix 0.4.0 ran Ruff 0.16.9 with no findings. The inventory marked types missing and formatting partial. On the Baatra benchmark snapshot at ba4988a, RepNix 1.3.1 found the existing test and typecheck scripts and ran both successfully. It flagged gaps including lint, coverage and browser accessibility tooling. The separate [browser benchmark](benchmarks/0.69.0/baatra/report.md) still failed three cases because of a column mismatch. No automatic setup, dependency edits or fixes were applied to either project.
