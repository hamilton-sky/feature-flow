# Skywrights: notes for coding agents

Skywrights is a stdlib-only Python (3.9 or later) SDLC engine, shipped as a PyPI package, a Claude Code plugin (the repo root is the plugin) and a Codex adapter. Read `CONTRIBUTING.md` before a pull request.

## Commands

- Lint: `ruff check .` (rules in `pyproject.toml`: syntax errors and real mistakes, not style).
- Run one or a few test files: `python tests/shard.py only tests/py/test_skills.py tests/py/test_layout.py`. Test only the area you changed.
- Run everything: `python tests/shard.py all` (or `bash tests/run.sh`). CI runs it on Linux, macOS and Windows.
- `python` must be on `PATH` (a test builds the package with it). `test_engine_package.py` also needs `setuptools`.
- A new test file does not need an entry in `tests/py/timings.json`; refresh it with `python tests/shard.py time` when you add or slow down many.
- Tests must not skip by platform, and must not call a real model provider or run a real `claude` or `codex`: use temp homes and the fake launchers.

## Layout rule

`skywrights/` layers, top to bottom: entry (`command.py`, `cli.py`, `__main__.py`), `commands/`, `conductor/`, `verify/`, `plan/`, `infra/`. A module imports its own folder or any folder below it, never one above; `infra/` imports nothing else from `skywrights`. No new import cycles. A module outside `conductor/` stays under 700 lines. `tests/py/test_layout.py` checks all of it, so run it after you move code.

## One source per skill and role

- Edit only `skills/<name>/` and `agents/`. Everything else is generated: `.claude/`, `.agents/` and `adapters/codex/skywrights/` (except its `agents/openai.yaml`, which is the Codex source).
- After an edit run `python tools/sync_skills.py`. `tests/py/test_skill_sync.py` fails when a generated copy differs.
- The Codex wording of the skill lives in `tools/codex_rules.json`: exact `[old, new]` text pairs, each matched once. Change a source sentence and its rule together.
- The skill body stays short: put long reference text in a markdown file next to `SKILL.md`, linked from it with a line saying when to read it.

## Pins and formats that must not drift

- `scripts/flow-trust.py` is pinned by its sha256 in `skywrights/infra/runner.py` and in `skills/skywrights/SKILL.md`. Editing it means re-pinning both, then `python tools/sync_skills.py`.
- State files under `.skywrights/`, `SKYWRIGHTS_*` settings, the `run --ci` result file and the exit codes in `docs/ci.md` are an interface other tools read: change them only on purpose.
- The plugin manifests (`.claude-plugin/`) carry the package version; `tests/py/test_plugin.py` checks it.

## No user flows in the core

The core runs the five modes from fixed templates (`skywrights/plan/mode_template.py, mode_steps.py and step_program.py`, `skywrights/conductor/interpreter.py`). It has no `flow.json` runner, block catalog or `blocks` command. The one hook for extra steps is the optional `skywrights_flows` module, documented in `docs/plugins.md`; do not add another.

## Git

Commit on a branch, and never push, tag or publish: a `v*` tag triggers the PyPI release.
