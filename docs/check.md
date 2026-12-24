# What the check looks at

`skywrights check` runs on your computer in a second or two. It compares your files, also the ones you haven't committed,
with the main branch. The job on GitHub uses the same rules, and always takes them from the main branch.

## Needs you

| What | How to settle it |
|---|---|
| more than 3 files changed and no commit names a plan | write a plan |
| a file isn't in the plan | add it to the plan |
| the plan has no list under `Done when` or `Files` | add it. Without it nobody can tell what is done or approved |
| a protected file changed, and the plan doesn't name it | name it in the plan |
| a file that steers the tests changed, such as `conftest.py`, or a test file was deleted | name it in the plan |
| the plan isn't in the main branch, or was already used by a merged change | merge it, or change it and merge it again |

Change the plan in its own pull request, merge it, then update your branch from the main branch.

A move with few changes counts as one file. In a plan, only the list directly under `Files` counts, and only its first level: a
bullet under another bullet approves nothing. A bullet starts with one name in backticks, or with more: `a.py` (new), `b.py`
(protected) and `c.py`, then a colon. In the pull request of a plan, the check names the files that the plan approves, and other
names that stand before the colon but aren't approved.

Protected files are the ones in `skywrights/commands.md`, and always: `.github/`, `skywrights/`, and in every folder
`AGENTS.md`, `CLAUDE.md`, `.mcp.json`, `.claude/`, `.codex/` and `.agents/`. A whole folder in the plan doesn't approve the
protected files in it, unless the folder itself is protected.

A name is a file or a folder from the top of the repo: `migrations/` and `/migrations` are the same. A `*` stands for any text, so
`*.sql` means every SQL file, and `**/migrations/` means that folder at every level.

## Fix it

- A test runs only itself (`it.only`), or can't fail (`assert True`).
- More than one plan is named, or the change is empty.
- Your tests failed.
- The reviewer found a blocker or a major problem, or a line of the plan that isn't met.

## Questions for the reviewer

A script can't see a good reason, so these don't stop a change. The reviewer has to answer each one. Without a good reason, the
answer is "fix it".

- An old test was changed or moved.
- The change skips a test, silences a warning or swallows an error.
- The code acts on whether a test is running.
- A lock file changed.
- A file changed that can't be shown as text, such as a program. Pictures don't count.
- The main branch's tests fail on the new code.
- The new tests also pass without the new code.

The last two come from `skywrights check --tests` in your test workflow. It runs your test command up to three times. If
that takes too long, leave the line out: then nobody asks these two questions, and everything else still works. It swaps
files, so it runs only on GitHub, where the disk is thrown away afterwards.

These two help an honest agent. They run next to the change's own code, so a change that attacks them can silence them.

## Needs no reviewer

- A pull request with only plans. Merging it is the yes, so only you should merge it.

A clean undo, which is a `git revert` of one earlier commit or merge and nothing else, needs no plan. Protected files, and
files that steer the tests, still need you, and the reviewer still looks at it, because old code can come back with an old mistake.

## The reviewer

It is a new `claude` or `codex`, started in an empty folder. It gets the plan, the change as text and the changed repo as plain
files. It gets no Git, no settings from the repo, and no way to change something. An answer that is missing or incomplete is never
a pass. It is still an AI: it can miss a problem, and a change can try to talk it round.
