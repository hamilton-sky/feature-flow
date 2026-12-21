# Inventory of the repository's `plans/`

[← Docs index](README.md)

`plans/` in this repository is feature-flow's own development history: 20 plans (364 tracked files) written and built with feature-flow itself. It is not engine code (that is `feature_flow/plan/`) and not a consumer's plans or `.feature-flow/` state. Nothing was moved or deleted. This page says what each plan is, what refers to it, and why it stays where it is.

## Why nothing moved

- Every `plans/*/` directory is a feature to the tooling: the skill lists `plans/*/` when no feature is named, `status`, `doctor` and `retro` take the directory name as the feature, and the default `FLOW_DIR` is `plans`. A `plans/archive/` folder would appear as a feature. Archiving needs a discovery rule first; that is a runtime change this step does not make.
- `pyproject.toml` excludes `plans/*/acceptance` from ruff. The same glob would not match `plans/archive/<plan>/acceptance`.
- Each plan's `commands.md` names its own acceptance path (`python3 -m unittest discover -s plans/<plan>/acceptance`), and 7 plans are linked from other plans by path (`plans/agent-context` to `plans/flow-interpreter`, `plans/interactive-flow` to `plans/interactive-flow-python`, and so on).
- `tests/run.sh` reads `plans/interactive-flow/tasks/02-probe-codex-sessions.md`.

If the owner wants an archive, the sequence is: teach discovery to skip `plans/archive/`, widen the ruff glob, then `git mv` the plans in the "candidate" column below and record old to new paths here. There are no moves yet, so the old-to-new index is empty.

## What refers to each plan

"Maintained code" means a file under `tests/`, `feature_flow/`, `scripts/`, `tools/`, `.github/` or `docs/`. All 20 plans are fully resolved except where noted.

| Plan | Subject | Tickets | Acceptance scripts | Referenced by maintained code | Decisions worth keeping | Archive candidate |
|---|---|---|---|---|---|---|
| agent-context | context note on Block Flow agent steps | 9 resolved | 8 files | none | spec, followups | yes, after the rules above |
| agent-contract | one reply ending per agent, read in one place | 8 resolved | 6 | none | `decisions.md`, `eval-verdict.md` | yes |
| conductor-rebuild | split the 2,300-line conductor | 16 resolved | 6 | none | spec (layer design now in `CONTRIBUTING.md`) | yes |
| dynamic-flow | flows that route by facts and change themselves | 16 resolved | 14 | `docs/research/dynamic-block-flows.md` | brainstorm, spec | no: a doc cites it |
| fast-accurate | scheduling, overlapping instructions, ambiguous test failures | 6 resolved | 1 | none | none | yes |
| feature-planner | a planner agent | 9 resolved | 0 | `tests/py/test_plan.py`, `test_fixture_drive.py` (names in docstrings) | none | no: tests cite it |
| flow-interpreter | run the mode documents | 14 resolved | 9 | none | `decisions.md` | yes |
| flow-quality | acceptance-test masking, code health | 6 resolved | 4 | none | none | yes |
| global-install | `install --user` | 7 resolved | 0 | none | none | yes |
| guard-hardening | builder cannot edit its judge | 10 resolved | 0 | none | none | yes |
| interactive-flow | interactive conductor | 13 resolved, 1 parked | 0 | `tests/run.sh`, `tests/py/test_fixture_drive.py`, `feature_flow/verify/checks.py` | the Codex probe ticket | no: `run.sh` reads a ticket |
| interactive-flow-python | port the bash scripts to Python | 8 resolved | 0 | `tests/py/test_fixture_drive.py`, `feature_flow/verify/checks.py` | none | no: code cites it |
| orchestrator-depth | review depth per story | 8 resolved | 8 | none | `decisions.md`, `eval-verdict.md` | yes |
| portable-live-page | live page for Codex | 2 resolved, 3 open | 2 | none | open tickets | no: not complete |
| proven-checks | checks not resting on the model's word | 9 resolved | 0 | none | none | yes |
| quick-gate | Quick gate | 5 resolved | 0 | `tests/py/test_quick_gate_drive.py` | none | no: a test cites it |
| small-tickets | small tickets | 7 resolved | 0 | `tests/py/test_small_drive.py` | none | no: a test cites it |
| stories | stories | 9 resolved | 9 | none | `decisions.md`, `eval-verdict.md` | yes |
| thin-orchestrator | `drive` loop | 7 resolved | 10 | none | `decisions.md`, `eval-verdict.md` | yes |
| trusted-checks | trusted conductor code | 8 resolved | 0 | none | none | yes |

Totals: 13 candidates after the discovery change, 7 that stay put (6 are cited by maintained code or docs, 1 is not complete). "Referenced" counts only citations by path or name outside `plans/`; most citations in tests are docstrings, so they are references for this purpose but not discovery rules.

## Acceptance scripts

`plans/<plan>/acceptance/` holds 11 plans' standalone `unittest` suites (the plans with an `acceptance` folder: agent-context, agent-contract, conductor-rebuild, dynamic-flow, fast-accurate, flow-interpreter, flow-quality, orchestrator-depth, portable-live-page, stories, thin-orchestrator). Their own `commands.md` says `tests/run.sh` never runs them and CI does not either. Result of running each once against a clean export of this commit: all 11 fail today (tests, failures+errors): agent-context 52 (14), agent-contract 81 (21), conductor-rebuild 48 (31), dynamic-flow 76 (1), fast-accurate 6 (1), flow-interpreter 56 (19), flow-quality 20 (5), orchestrator-depth 48 (32), portable-live-page 13 (11), stories 55 (27), thin-orchestrator 61 (4). The run used `git archive HEAD` in a scratch folder (no `.git`, Python 3.13), so some failures may come from that setup; the point is that nobody runs these and they have drifted from the code.

Because they fail, none is a safe archive-by-reference-only candidate and none was migrated into `tests/py`: promoting one means first deciding whether it still describes behaviour worth testing.

Decide per plan, with its `eval-verdict.md`, which (if any) to repair and move into `tests/py`; dynamic-flow (1 failure) and fast-accurate (1) are the closest to green.

## Decisions kept elsewhere

Design decisions that still govern the code are already in maintained docs: layering in `CONTRIBUTING.md`, modes in [modes.md](modes.md), the Block Flow book in [block-flow-lifecycle.md](block-flow-lifecycle.md), verification in [verification-contract.md](verification-contract.md). The plan-level `decisions.md` and `eval-verdict.md` files (agent-contract, flow-interpreter, orchestrator-depth, stories, thin-orchestrator) are the record of why; leave them with their plans.
