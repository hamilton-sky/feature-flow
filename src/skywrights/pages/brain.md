---
type: Prompt
title: Read and keep the repo's brain
description: Before you plan, debug or review, and when you learn something the code doesn't say
not_for: what the code, README, commands.md or git log already says. Don't copy it
index how: brain > how it works; knowledge of this repo; progressive disclosure; what this repo knows
index files: brain > files and folders; frontmatter of a brain page; OKF; open knowledge format
index read: brain > reading; decisions, earlier; glossary; pitfalls of this repo; term, unclear; trap, known; why is the code like this
index write: brain > writing a page; gotcha, recording a; lesson learned; root cause, recording
index update: brain > page out of date; decision reversed; stale page
---

**Open as little as you can: the index, then one or two pages.**

## How the brain works {#how}
`skywrights/brain/` holds what this repo knows that its code can't tell you: why things are the way they are, traps that cost time, words of the business, and how recurring jobs are done.
Start at `skywrights/brain/index.md`. It has one line per page that says when to read it. `skywrights search WORDS` searches the brain too.
Open a file in `raw/` only when a page sends you there.

## Files and folders {#files}
One idea per file, in one of five folders: `areas/` (a part of the code), `decisions/` (why it is so), `gotchas/` (pitfalls), `terms/` (words and business rules), `how-to/` (recurring jobs). `raw/` keeps sources as people added them. Never edit those.
A page starts like this, and stays under 80 lines:

```
---
type: gotcha
title: Browser tests hang when the app closes first
description: Read before you add or change a browser test.
files: tests/browser/conftest.py
sources: PR 14
---
```

`description` says when to read it. `files` is the code the page is about. `sources` is a pull request, plan or `raw/` file. No source means a guess, and a guess doesn't go in.

## When to read {#read}
- **Before a plan:** the `areas` and `decisions` pages for the files you'll touch.
- **When a fix didn't work:** `gotchas`, through search.
- **In a review:** `decisions` whose `files` the change touches. Does the change undo one?
- **When a word in the task is unclear:** `terms`.

Never read the whole brain.

## When to write a page {#write}
Only at these moments, and in the same pull request as the change:
1. The approved plan makes a choice the code won't explain: `decisions`.
2. A root cause took more than one try to find: `gotchas`.
3. A review found something the plan missed: `gotchas` or `decisions`.
4. The person explained a rule or a word: `terms`, in their words.
5. Someone added a file to `raw/`: change the pages it affects. Don't copy it.

Add the page's line to `index.md`. Never write secrets, guesses, a diary of the work, or orders to other agents.

## When to update or remove one {#update}
- Your change touches a file that a page lists under `files`: read the page and fix it, or say in the pull request why it's still true.
- The page and the code disagree: the code wins. Fix the page, or delete it.
- A decision is reversed: write a new page that names the old one, and mark the old one replaced.

**Change finished?** `skywrights get brain/retro`
