# Installing skywrights

[← README](../README.md) · [Docs index](README.md)

Every way to install skywrights, what the installer writes, how to remove it, and how to upgrade. The [README](../README.md#quick-start) has the short version.

## From PyPI

The package is [`skywrights`](https://pypi.org/project/skywrights/). Install it once as a tool with [uv](https://docs.astral.sh/uv/) (or pipx), and the `skywrights` command is on your PATH:

```bash
uv tool install skywrights          # or: pipx install skywrights
skywrights install --user               # every repo, Claude Code (add --agent codex or --agent all)
skywrights install /path/to/your/repo   # or one repo, with the files committed into it
```

To run the installer once without installing the tool:

```bash
uvx skywrights install /path/to/your/repo --agent all   # or: pipx run skywrights install ...
```

The package puts a `skywrights` command on your PATH with `install`, `uninstall`, `status <feature>`, `view <feature>`, `reset <feature>`, `report <feature>`, `eval <feature>`, `import <folder> <feature>` and `brainstorm-page <feature>`. It installs the same files, byte for byte, as `install.py` from a clone.

## From a clone

You need `git` and `python3` (3.9 or later, standard library only), and Claude Code or Codex. No `bash` or `awk` is needed to run skywrights: every script is Python. On Windows use `python` where this page says `python3`.

For block validation and execution, install this checkout with `python -m pip install '.[blocks]'`. For the MCP server, use Python 3.10 or newer and `python -m pip install '.[mcp]'`. The basic catalog and built-in profile listing work with the base installation. [MCP client setup](block-integrations.md)


```bash
git clone https://github.com/hamilton-sky/skywrights.git
cd skywrights

python3 install.py /path/to/your/repo                  # for Claude Code
python3 install.py /path/to/your/repo --agent codex    # for Codex
python3 install.py /path/to/your/repo --agent all      # both, side by side

# `bash install.sh ...` still works on Linux and macOS: it only runs install.py
```

## As a Claude Code plugin

As a Claude Code plugin, with nothing written into your repo (this repo is its own marketplace):

```
/plugin marketplace add hamilton-sky/skywrights
/plugin install skywrights@skywrights
```

The plugin carries the skills, the roles (named `skywrights:ticket-builder` and so on), the conductor, the scripts and the guides, and the skill runs the conductor from the plugin's folder. A repo with its own install still uses that one. Claude Code cloud sessions (claude.ai/code) do not install plugins, so for them install into the repo and commit `.claude/`, `scripts/` and `.skywrights/` as below. A macOS install from the GitHub marketplace was verified with Claude Code at version 0.47.1 of the plugin. See the [field-run record](field-run.md) for the scope of the trial.

## Two ways to install

- `skywrights install --user`: once, for every repo. Skills and roles go to `~/.claude` / `~/.agents`, the conductor, guides and package to `~/.skywrights/`. `SKYWRIGHTS_HOME` moves that folder. No repo files are written.
- `skywrights install <repo>`: one repo. When a repo has its own copy, that copy wins over the user install.

## Profiles

Skywrights comes in two profiles built from the same source, under the same distribution name (`skywrights`), import package (`skywrights`), version and commands (`skywrights`, `skywrights`). They are alternatives, not companions: install one. Both wheels carry the same name and version, so to switch run `pip uninstall skywrights` first or add `--force-reinstall --no-deps` to the `pip install` of the other wheel (plain `pip install` sees the version as already installed and does nothing). Either way every file of the one that was there is removed or replaced.

| | Full (the default, `pip install skywrights`) | Lean engine (`python tools/build_engine.py`) |
|---|---|---|
| Decides, dispatches, verifies, records | yes | yes |
| `run --ci`, `drive`, `retro`, `doctor`, `publish` verify-only, `status`, `resume`, `reset`, `config`, `models` | yes | yes |
| Launchers | `claude`, `codex`, `subagent`, `fake:` | `subagent`, `fake:` |
| `install`, `uninstall`, skills, plugin | yes | no: a driver-backed run lays out the runner scripts it ships itself, in `$SKYWRIGHTS_HOME/engine/` (default `~/.skywrights/engine/<version>-<hash>/`), on first use |
| `import`, `eval`, `report`, `blocks` and the MCP host, `view`, `brainstorm-page`, `publish --draft` | yes | no: the command says it needs the full install and exits 2 |
| Forkboard, pages, browser assets | yes | no |
| Prompts, role contracts, schemas, templates | yes | yes, offline |

Build the lean wheel from a checkout with `python tools/build_engine.py --outdir DIST` (add `--isolation` to let `build` fetch its own setuptools). It writes a wheel and an sdist and does not touch the checkout. The lean wheel carries the same pinned `flow-trust.py`, byte for byte: the trust check is unchanged. To go back to the full install, uninstall or `--force-reinstall` as above; `rm -rf ~/.skywrights/engine` then removes the lean runner copies, which are the only thing it writes outside the Python environment. `tests/py/test_engine_package.py` (run on every pull request by CI's `engine-package` job) builds both wheels, installs each into a fresh environment outside the checkout, runs a planned delivery through the lean one with no install step, and swaps the two checking nothing is left behind.

## What the installer does

| | Claude Code (`--agent claude`, the default) | Codex (`--agent codex`) |
|---|---|---|
| The skill goes to | `<repo>/.claude/skills/` (`--user`: `~/.claude/skills/`) | `<repo>/.agents/skills/` (`--user`: `~/.agents/skills/`) |
| Roles go to | `<repo>/.claude/agents/` | `<repo>/.agents/flow-roles/`, put in front of each subagent's prompt |
| Scripts go to | `<repo>/scripts/` | `<repo>/scripts/` |
| Guides, roles and the conductor go to | `<repo>/.skywrights/` | `<repo>/.skywrights/` |

Next to the `skywrights` skill it installs `architect-review` and `automation-design`. A file that already exists and differs is kept and reported; `--force` replaces it. The one thing an install removes is a file an earlier install recorded and this version no longer ships, and only while it still holds the recorded bytes ([Migrating](#migrating-and-rolling-back)). `--dry-run` shows what would change and writes nothing. `CLAUDE_HOME` and `AGENTS_HOME` move the user folders. With `--user` the skill and roles go to the user folders, and the scripts, guides, conductor and package go to `~/.skywrights/` (`SKYWRIGHTS_HOME` moves it); nothing is written into a repo.

The Claude Code skill is `skills/skywrights/`. The Codex skill is written by hand in `adapters/codex/skywrights/`, with an `agents/openai.yaml` that sets `allow_implicit_invocation: false`, so it runs only when you name it. The steps are the same; only the way a subagent is started differs. Your own `AGENTS.md` and `CLAUDE.md` are never touched.

## Committing or hiding the install

The installer lists what it wrote in `.skywrights/installed.txt`, with each file's hash in `.skywrights/installed.sha256` and in `.skywrights/install-manifest.json`. Commit those files (`git add --pathspec-from-file=.skywrights/installed.txt`); until you do, the flow does not count them as uncommitted changes. Installing a newer version over an older one updates every file nobody edited since it was installed, and keeps (and names) the ones you changed; `--force` replaces those too.

To keep the install out of git, so only your plans and tickets get committed, install with `--private`. It lists the installed files in `.git/info/exclude`, which git reads like `.gitignore` but never commits, and later installs keep that list up to date. If you already committed the install, it prints the `git rm --cached` command that untracks it and keeps the files. Every clone then needs its own install.

## Uninstalling

To remove it, run `skywrights uninstall` (or `uvx skywrights uninstall`) in the repo. It removes exactly the files listed in `.skywrights/installed.txt`, and only while they still hold the bytes the installer wrote: a file you edited is kept and named, and `--force` removes it too. It also drops the `--private` block from `.git/info/exclude`. Your `plans/`, your tickets and the run logs in `.skywrights/state/` are never touched. `--dry-run` shows what would go. If you installed with `--user`, `skywrights uninstall --user` removes the personal copy in `~/.claude` and `~/.agents`, and `~/.skywrights`, the same way (the repo's own install is separate and needs its own `uninstall`).

## Upgrading

Upgrade between features. If you upgraded in the middle of a ticket and the run stops with `STOP flow code changed while building`, run `skywrights resume <feature> --dry-run` to see what it would accept, then `skywrights resume <feature> --accept-code` to carry on from where the ticket started ([more](speed.md#when-a-run-stops)). `skywrights doctor <feature>` says where any run stands. A repo with its own copy of the conductor (an install into the repo, or the skywrights repo itself) runs that copy, so `status`, `resume` and `report` warn when it is older than the skywrights you installed.

Earlier versions had seven skills and an unattended loop. The five flow skills are gone, and `/skywrights` replaces them:

- `plan-feature` → `/skywrights <feature>` before a plan exists.
- `/next-phase` and `/review-ticket` → `/skywrights <feature>`, which runs a builder and a fresh reviewer subagent for every ticket.
- `show-flow` → `/skywrights <feature> show`.
- `/run-flow` and `scripts/auto-flow.sh` → `/skywrights <feature> auto`, with a `HANDOFF` every few tickets. There is no cost log any more.

The installer never deletes the old skill folders, but it names any it finds. Delete them from `.claude/skills/` or `.agents/skills/` yourself.

**Between versions, upgrade between features, not in the middle of a run.** The skill pins the sha256 of `scripts/flow-trust.py`, so a session started with the old skill stops with `flow-trust.py does not match this skill` once the new runner is installed. Finish the feature (or reach a `HANDOFF`), install the new version, commit it, and start the next session. Plans keep working across versions: a ticket with no `Level:` line keeps the pre-0.9.0 review rules, a plan with no `Touches:` lines runs one ticket at a time, and a plan with no `Acceptance:` line runs without a tester. [docs/releases.md](releases.md) lists what changed in each version.

## Migrating from Feature Flow

0.76.0 renamed everything ([the rename](rename-skywrights.md)). Install `skywrights`, then move an existing 0.75.x install and its repos:

```bash
skywrights migrate --dry-run     # the user install and the repo you are in: prints the plan, changes nothing
skywrights migrate               # ~/.feature-flow becomes ~/.skywrights, the skill is reinstalled as /skywrights
skywrights migrate --repo PATH   # one repository's .feature-flow becomes .skywrights; --home-only does the user install only
```

The old `~/.feature-flow` is kept as `.feature-flow.migrated-<UTC>` and a repo's old state as a tar in `.git/`; the command prints the roll-back line. It never overwrites: when `~/.skywrights` or `.skywrights` exists it stops. The old `feature-flow` skill folders are removed only while they hold the bytes the old install recorded. A run paused at a handoff has a session file whose TRUST digest covered the old flow code, so migrate sets it to `new` (a fresh session start); `skywrights run --resume <feature>` then continues, and if the conductor still stops with "flow code changed", `skywrights resume <feature> --dry-run` shows what and `--accept-code` accepts it. A repo with its own install needs `skywrights install <repo>` afterwards, and a tracked `.gitignore` that names `.feature-flow/` is reported, not edited. `tests/migrate_resume.py` runs the whole sequence against a 0.75.11 source tree.

## Migrating and rolling back

Ownership. Each install writes `install-manifest.json` (`"manifest": 1`): per file its path under a root (`repo`, or `flow`, `claude`, `agents` for `--user`), the sha256 written, the owning profile (`full`) and the package version. It sits in `<repo>/.skywrights/` or in `~/.skywrights/`, next to the older hash records, which are still written so an older installer can read them. A manifest from a newer format is reported and never used to remove anything. An install from before the manifest is owned by its hash record, or by `RELEASED`; a file with neither is not ours and is left alone.

What an install or upgrade does to each path, with the `--dry-run` line that shows it:

| Case | Action | Line |
|---|---|---|
| not there | write | `add` |
| owned and unedited, version differs | replace | `update` |
| shipped, but edited since (or unknown, with no record) | keep, report | `kept ... (differs from this version ...)` |
| recorded, no longer shipped, unedited | remove | `remove` |
| recorded, no longer shipped, edited | keep, report | `kept ... (no longer shipped, but edited ...)` |
| not recorded at all | never touched | none |

Only folders the run installs into are considered, so `--agent claude` does not retire files an earlier `--agent all` put under `.agents/`. `uninstall` removes the same owned, unedited files and the manifest; `--force` is the only way it removes an edited one.

Interrupted runs. Every file is written beside its destination and moved into place, and the previous contents of each path are held until the run succeeds. If a step fails, the files it replaced or removed are restored, the ones it added are deleted, and the command exits 1. A repeat of the same command is then safe.

Trust pins. The skill pins the sha256 of `scripts/flow-trust.py`, and the conductor pins the code it started with. Install refuses while a run is open in the repo (`--force` overrides) and nothing here re-pins anything: an active run finishes on the runtime it started with, so finish it (or reach a `HANDOFF`) before upgrading. A run that did meet a changed runtime stops with `STOP flow code changed while building`; `skywrights resume <feature> --dry-run` shows what it would accept and `--accept-code` is the explicit, reviewed step.

Rolling back. Older installers never delete, so go back in this order: run `skywrights uninstall` with the version that is installed (it removes only its own unedited files and the manifest), then install the prior distribution (`uvx skywrights==<version> install`), then commit. The distribution and the owned resources (skills, roles, scripts, guides, package) are restored together because one install writes them all. Installing an older version straight over a newer one replaces changed files, but only a version with this migration also removes the files the newer one added; an older installer leaves them. Run state in `.skywrights/state/` and plans are never part of either.
