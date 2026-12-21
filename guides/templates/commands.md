# Commands: <feature>

The real commands for this project, read from its own config (package.json, Makefile,
Taskfile, CI). Approved by a human when the plan is approved. Workers read this file and
must not change it. Each command must run without asking anything and exit non zero on
failure. Delete unused lines or leave their placeholders. Give each command once.
Use a project script for multiple suites. Repeat Check lines as needed.
Quote paths containing spaces or commas in Rules, Sensitive, Shared and ticket Touches lists.

`Mode:` says what kind of work this is and sets the reviews, the gate, the lanes and the
scouts for you (docs/modes.md): `fix` (one bug), `small` (a clear change, one review at the
end), `feature` (the default: two reviewers side by side, a review of each round), `careful`
(auth, money, data, shared code: the full gate and two reviewers on every ticket) or `explore`
(a brainstorm first, then built as feature).

Mode: `feature`
Build: `<command>`
Test: `<command>`
Lint: `<command>`
Smoke: `<the quickest command that proves the base is healthy, run before every ticket>`

Optional lines (delete the ones you do not need):

Quick: `<the fast subset of Test, run after the tickets in the middle of the plan; Test runs after the last ticket and before each handoff. It may hold {changed} (the files the ticket changed) or {changed:GLOB} (those matching the glob), filled in for each ticket, e.g. python3 tests/shard.py only {changed:tests/py/test_*.py}>`
Story <name>: `<strict, light, lightest or none: the review depth of the story whose tickets carry Story: <name>. one line per story, with the reason in spec.md's Decisions>`
Typecheck: `<the type checker, such as tsc --noEmit or mypy, run after Lint>`
Security: `<a security scan, such as semgrep --config auto --error, run after Lint>`
Check <path>: `<a command for one part of the repo, run only when a ticket changes a path under it. replace <path> with it, e.g. Check web/: npm run e2e>`
Run: `<command, if the feature has something to start>`
Setup: `<what a fresh checkout needs before Build and Test run, such as npm ci. run once in each lane worktree>`
Shared: `<paths many tickets change, comma separated, such as a changelog or a version file. a ticket touching one is never built beside another>`
Sensitive: `<paths that make any ticket touching them level 3, comma separated. a folder ends with /, a * glob crosses folders. e.g. src/auth/, *token*>`
Preflight: `<optional read-only project readiness command, run from the repository root before planning>`
Requirements: `<optional committed file with Requirement lines for this plan>`
Acceptance: `<the command that runs only the tests in plans/<feature>/acceptance/, which a tester writes from spec.md before the build. never part of Test>`
Acceptance criteria: `<optional new criterion IDs for a mixed or custom suite, comma separated>`
Acceptance existing: `<optional IDs for existing behavior that passes before and after implementation>`
Acceptance missing: `<optional exact product module expected to be absent before implementation>`
Lanes: `<choose auto for independent feature or careful tickets, up to 4 or 2 respectively. Use 1 for grouped stories or a serial choice and explain why. Without a setting the default is 1>`
Gate: `<each, batch N or end: when the full gate and the review run. the mode picks without it: small end, feature batch 3, careful each. off unsafe only when the plan cannot run its commands at all>`
Gate timeout: `<whole minutes one full gate may run, default 30, 0 for no limit>`
Floor: `<allow <category>, reason: <why the bar moves for this plan>. categories: skip, suppress, empty-catch, test-delete, threshold, trivial-assert, config>`
Floorguard: `<a JSON file of this project's own floor guard patterns, added to the built-in ones, such as .skywrights/floorguard.json (docs/commands-and-settings.md)>`
Python: `<the interpreter that runs skywrights's scripts in the prompts, such as python on a Windows host without python3. python3 without the line>`
Rules: `<repo files the builder and the reviewer must read, comma separated, such as docs/standards.md, docs/architecture.md. a reviewer cites the rule behind each finding>`

Optional role specialty defaults (delete the ones you do not need). Use a registered role specialty slug.

Builder default: `<builder specialty>`
Reviewer default: `<reviewer specialty>`
Tester default: `<tester specialty>`
Architect default: `<architect specialty>`
Designer default: `<designer specialty>`
PO default: `<product-owner specialty>`
