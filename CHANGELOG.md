# Changes

## 1.0.0

Skywrights starts again, much smaller. The engine that ran agents step by step is gone. What stays is what helped: good
instructions, and an outside check.

**New**
- The book: nine pages for agents, with contents, sections and a search. `book`, `get`, `search`.
- The check: files and plan, two test comparisons, and a fresh reviewer. `check`.
- A job on GitHub that starts after your own tests and never runs the change.
- `init` sets up a repo for Claude Code and Codex at once.

**Gone**
- Modes, tickets, stories, roles, builders, and running or resuming an agent from the command line.
- The Claude Code plugin and the Codex adapter. `AGENTS.md` does that job now.
- `.skywrights/` in your repo, and every `SKYWRIGHTS_*` setting. `init` names what the old version left behind.
- Python 3.9 and 3.10, and Windows.

**Stay on the old version** if you need `run --ci`: `uv tool install skywrights==0.78.0`. Its code is under the tag `v0.78.0`.

`feature-flow-cli` on PyPI was only a pointer to this package. It isn't updated any more, so install `skywrights`.
