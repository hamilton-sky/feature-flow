# Renamed to Skywrights (0.76.0)

[← Docs index](README.md)

Feature Flow is now **Skywrights**, by Sky Studio: "From requirements to verified delivery", a lightweight SDLC orchestration engine for AI coding agents. 0.76.0 is a breaking rename with no compatibility aliases: nothing answers to the old names. Sky Brain is a sibling product and plays no part at runtime.

## Old to new

| Was (0.75.x) | Is (0.76.0) |
|---|---|
| PyPI distribution `feature-flow-cli` | `skywrights` (`feature-flow-cli` 0.76.0 is a pointer that depends on it) |
| commands `feature-flow`, `feature-flow-cli` | `skywrights` only |
| Python package `feature_flow` (`python -m feature_flow`) | `skywrights` (`python -m skywrights`) |
| Claude Code `/feature-flow`, Codex `$feature-flow` | `/skywrights`, `$skywrights`; plugin `feature-flow@feature-flow` is `skywrights@skywrights` |
| `.feature-flow/` in a repo, `~/.feature-flow` | `.skywrights/`, `~/.skywrights` |
| `FEATURE_FLOW_HOME` and every `FEATURE_FLOW_*` variable | `SKYWRIGHTS_HOME`, `SKYWRIGHTS_*` |
| `--version` prints `feature-flow 0.75.11` | prints `skywrights 0.76.0` |
| "needs the full Feature Flow install" (exit 2) | "needs the full Skywrights install" (exit 2) |
| GitHub `hamilton-sky/feature-flow` | `hamilton-sky/skywrights` (the old address redirects) |

Kept because they name the mechanism and not the product: `FLOW-VERIFICATION`, `flow-<feature>.state`, `scripts/flow.py`, `flow-trust.py`, `flow-status.py`, `flow.json`, the `flow-*` role names, `plans/<feature>/` paths and the JSON field names. `scripts/flow-trust.py` changed with the rename, so its pin changed: the old pin was `5c9ce12ee8c5cf1ec69381723728abe514c39ed1c11dd2a5178bfdccc8cd6d82`, the new one is in `skywrights/infra/runner.py` (`PIN`) and in the four skill copies. The `FLOW_*` variables were not kept: 0.76.0 reads none of them ([From 0.75 settings](commands-and-settings.md#from-075-settings)).

## Moving an existing install

There is no migrate command. Install with `skywrights install --user`, delete `~/.feature-flow` and a repo's `.feature-flow/` by hand, and start a run paused under 0.75 again from its plan. See [install.md](install.md#coming-from-feature-flow).

## Name inventory

Counts are from `git grep -I` on the tree before the rename (fe57bf8), excluding `plans/` and `docs/releases.md`.

| Category | Before | After |
|---|---|---|
| Display text (`Feature Flow`, `feature-flow <command>` in messages and docs) | about 2,100 `feature-flow` and 66 `Feature Flow`, in 495 files | renamed to `Skywrights` / `skywrights` |
| Compatibility interfaces (the `feature_flow` package, `.feature-flow/`, `FEATURE_FLOW_*`, `feature-flow-cli`, the skill, the plugin) | 1,827 `feature_flow`, 895 `.feature-flow`, 61 `FEATURE_FLOW`, 47 `feature-flow-cli` | renamed everywhere in tracked files; nothing answers to the old names |
| Historical records | `docs/releases.md` entries 0.1.0 to 0.75.11, 67 files under `plans/` that executed the old names (acceptance scripts, `commands.md`) were updated; the rest of `plans/` is prose history | kept as written (about 3,000 hits) |

Remaining old-name hits after the rename are the pointer package (`packaging/feature-flow-cli-pointer/`), this page, the release workflow's pointer job, the `formerly Feature Flow` line in the README and `docs/releases.md` and `plans/` history.

## Rolling back

Install `feature-flow-cli==0.75.11` from PyPI; your old `~/.feature-flow` and `.feature-flow/` are untouched unless you deleted them.

## Owner decisions not done in code

- PyPI: register the `skywrights` project (check the slug is free and yours), add a trusted publisher for `release.yml` and environment `pypi` on both `skywrights` and `feature-flow-cli`, then merge. The release workflow also publishes the pointer.
- Trademark: a pending application for the singular SKYWRIGHT covers software services (https://trademarks.justia.com/501/79/skywright-50179868.html). Clear it before claiming the name publicly.
