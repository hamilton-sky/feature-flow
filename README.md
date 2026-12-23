# Skywrights

A book for coding agents, and one small check on what they hand in. It works the same with Claude Code and Codex.

[![tests](https://github.com/hamilton-sky/skywrights/actions/workflows/tests.yml/badge.svg)](https://github.com/hamilton-sky/skywrights/actions/workflows/tests.yml)

- **The book** gives advice. It has nine short pages: how to plan, build, debug, review and so on. The agent sees the
  contents at the start of a session and opens a page when the work asks for it.
- **The check** holds the rules. It compares the change with the plan you approved, looks for ways a test was made easier,
  and starts a fresh reviewer.
- **In between, the agent is free.** Skywrights has no engine that tells it what to do next.

## Start

You need Git, Python 3.11 or later and [uv](https://docs.astral.sh/uv/).

```bash
uv tool install skywrights
cd your-repo
skywrights init
```

`init` writes four files and tells you what only you can do:

| File | What it is |
|---|---|
| `AGENTS.md` | gets the contents of the book, between two marked lines. The rest of the file stays yours |
| `CLAUDE.md` | gets the line `@AGENTS.md`, so Claude reads the same |
| `skywrights/commands.md` | your test command, your protected files, and who reviews |
| `.github/workflows/skywrights.yml` | the job that decides, on GitHub |

Running `init` again, for example after an upgrade, changes only what is out of date.

## The five commands

| Command | What it does |
|---|---|
| `skywrights init` | sets up a repo, or brings it up to date |
| `skywrights book` | the contents: which page to open when. `--full` adds every section |
| `skywrights get NAME` | one page, such as `plan`, or one section, such as `plan:skip` |
| `skywrights search WORDS` | where the book says something about these words |
| `skywrights check` | compares your change with the plan and the rules. `--tests` and `--decide` are for the jobs on GitHub |

## How a change goes through

1. **Plan approved.** The agent writes `skywrights/plans/NAME.md` and opens a pull request with only that. You merge it.
   That is your yes. A fix of up to 3 files can go without a plan.
2. **Tests passed.** The agent builds and names the plan in a commit message: `Plan: skywrights/plans/NAME.md`. Your own
   tests run in GitHub as before.
3. **Review passed.** The job starts after your tests. It reads the plan and the rules from the main branch, compares the
   files, and starts a reviewer that never saw the author's reasoning. The pull request gets one status and one comment.

The answer is one of three:

- **pass**
- **fix it**: something in the change has to change
- **needs you**: only you can settle it, for example a file that isn't in the plan

At first the check only reports and blocks nothing. After about ten pull requests, decide if you want it to block.
[How to set up GitHub](docs/github.md) · [What the check looks at](docs/check.md)

## What belongs where

What is true for every repo is in this package. What is only true for one repo stays in that repo, in `AGENTS.md` and
`skywrights/`.

## Limits

- The check is a filter, not a proof. Of the [17 tricks in our tests](tests/test_tricks.py) it stops 6, hands 10 to the
  reviewer as a question, and misses one.
- It can't run an agent by itself or resume a stopped one. Claude Code and Codex do that.
- It isn't tested on Windows.

[Changes](CHANGELOG.md) · [MIT license](LICENSE)
