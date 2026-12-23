# What the check looks at

`skywrights check` runs on your computer in a second or two. It compares your files, also the ones you haven't committed,
with the main branch. The job on GitHub uses the same rules, and always takes them from the main branch.

## Needs you

| What | How to settle it |
|---|---|
| more than 3 files changed and no commit names a plan | write a plan |
| a file isn't in the plan | add it to the plan |
| a protected file changed, and the plan doesn't name it | name it in the plan |
| a file that steers the tests changed, such as `conftest.py`, or a test file was deleted | name it in the plan |
| the plan isn't in the main branch, or was already used by a merged change | merge it, or change it and merge it again |

Change the plan in its own pull request, merge it, then update your branch from the main branch.

Protected files are the ones in `skywrights/commands.md`, and always: `.github/`, `skywrights/`, and in every folder
`AGENTS.md`, `CLAUDE.md`, `.mcp.json`, `.claude/`, `.codex/` and `.agents/`. A whole folder in the plan doesn't approve the
protected files in it, unless the folder itself is protected.

## Fix it

The change adds a line that skips a test, silences a warning, swallows an error, or a test that can't fail. If one of these
is right, the plan can allow it for one file. Use the word `skip`, `silence`, `swallow` or `empty`:

```markdown
**Files:**
- `tests/test_mac.py`: allow skip, it needs a Mac
```

## Questions for the reviewer

These don't stop a change. The reviewer has to answer each one, and a bad answer means fix it.

- An old test was changed.
- The code acts on whether a test is running.
- The main branch's tests fail on the new code.
- The new tests also pass without the new code.

The last two come from `skywrights check --tests`. It runs your test command up to three times. It swaps files in your folder
while it runs and puts them back, so it asks you to commit first.

## Always passes

- A pull request with only plans. Merging it is the yes, so only you should merge it.
- A clean undo: `git revert` of one earlier commit or merge, and nothing else. Your tests still have to pass.

## The reviewer

It is a new `claude` or `codex`, started in an empty folder. It gets the plan, the change as text and the changed repo as plain
files. It gets no Git, no settings from the repo, and no tool that changes files. An answer that is missing or incomplete is
never a pass.
