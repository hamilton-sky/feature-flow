# Changes

## 1.1.0

After `uv tool upgrade skywrights`, run `skywrights init` in each repo: it adds the brain's empty start.

**The repo's brain**

- `skywrights init` adds `skywrights/brain/`: an empty `index.md` and `raw/README.md`. It never writes over a page.
- A new book page, `brain`, says how the brain is built and when to read, write and update a page. `plan`, `debug` and
  `review` point to it.
- `skywrights search` also searches the pages of the repo's brain.
- `check` reads changed brain pages: a header with `type`, `description` and `sources`, at most 80 lines, a line in
  `index.md`, and links and `files` that exist. Brain pages need no plan; the reviewer is asked about each one, and about
  pages whose code changed while they didn't.
- A deeper page, `brain/retro`, for when a change is finished: three questions, where each lesson goes (a brain page, or an
  issue that proposes a change to the book), and one eval file per change in `skywrights/evals/`. `check` asks that an
  eval file is JSON with `task` and `date`; eval files need no plan.
- A new page, `tools`: codeintel, pyrepnix and repnix, with pinned versions, links, and when to use each.

**The book**

- Two new pages. `agents`: when to start a second agent (one writer; helpers only read; search helpers, cause helpers,
  a second reviewer from another model). `agents/flows`: five flows of agents, each with when, the order of agents with
  links to the pages, and when to leave it: quick fix, unclear change, large feature (planner with po, designer and
  architect consultants), stuck bug, risky change.
- `plan` asks five questions every plan answers as "Done when" lines: an old page still open, two at the same time, what
  counts as one event, editing what was created, and a test for every grouping or sort key. A large feature points to
  the consultants' flow.

**The check**

- When the reviewer didn't run, the comment says **Review: not done** and the status ends in `NOT REVIEWED`.
- `skywrights check --review` starts a fresh reviewer on your own computer, on what is committed. For repos where the job on
  GitHub has no key.
- `Test file:` in `commands.md` runs each new test file alone on the main branch's code, so one weak file can't hide behind
  one that can't load.
- A test run that takes longer than `Test minutes:` (default 30) is stopped with everything it started, and the reviewer
  is asked whether a test can wait forever.

## 1.0.1

What two real tasks showed. After `uv tool upgrade skywrights`, run `skywrights init` in each repo to bring it up to date.

- In a plan's list of files, `` `a.py` (protected) and `b.py`: why `` approves both files. Before, the second one was dropped
  without a word. In a plan's pull request, the check also names files that look approved but aren't.
- The message about a missing reviewer's key names both keys that work for Claude.
- `check` doesn't ask you to run the tests when only a plan changed.
- The book says more about old pages that are still open, tests that hang now and then, private links, and what to do when
  nobody can answer.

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
