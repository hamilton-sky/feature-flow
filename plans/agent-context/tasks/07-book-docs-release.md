# Document the context input and release 0.52.0

Type: task
Status: resolved
Blocked by: 04, 05, 06
Test first: no
Level: 3
Floor: allow flow-edit, skip
Builder: docs
Touches: feature_flow/plan/block_data/v3/book.json, guides/flow-book.md, docs/block-flow.md, docs/limits.md, docs/releases.md, README.md, feature_flow/__init__.py, .claude-plugin/plugin.json, tests/run.sh, tests/py/test_block_book.py

Docs follow the code as it now is: check each claim against it (spec.md is the contract). Level 3 because `feature_flow/__init__.py` is on the `Sensitive:` line; the change there is the version string only.

- Book: one new page `context` in `v3/book.json` (chapter `program-steps`; `block`, `version` and `flow_version` as the neighbouring pages do): what the field is, the limit, which steps take it, that it goes in the prompt under the heading and the guide wins, that every change is `looser`, evidence (it shows in the prompt file and in `blocks explain`), and a whole example flow (a `mode_flow_v3` template with `context` set on `build`) that passes `blocks validate`. Regenerate `guides/flow-book.md` with `feature-flow blocks book --markdown --version 3` as the earlier release did (its header says it is generated; never hand edit it). Update any count of pages in `tests/py/test_block_book.py` that the new page changes, and nothing else.
- `docs/block-flow.md`, section "Version 3: the flow is the program": a bullet "Context for an agent step" (the field, the limit, the heading, the ratchet class, where the user sees it) that points to the book for the parameters. `docs/limits.md`: the 2000 character limit and that a context cannot change an agent's role, model, access or tools. `README.md`: one sentence beside the Block Flow paragraph.
- `docs/releases.md`: a `## 0.52.0` entry at the top in the existing style: what a user can now do (a note on an agent step), that every change is looser and shown before the yes, and that a plan without a context, and version 1 and 2 flows, run as in 0.51.0.
- Version 0.52.0 in `feature_flow/__init__.py` and `.claude-plugin/plugin.json` (`tests/py/test_plugin.py` checks they match), and the pinned `feature-flow 0.51.0` in `tests/run.sh` (the `--version prints the version` line) changed to `feature-flow 0.52.0`.

`docs/research/` and `plans/` stay as written (dated records).

The only skip allowed in this ticket is the optional-extra guard, `@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")` (or the same for `mcp`); any other skip is a finding.

## Not in this ticket

- Any behaviour change: tickets 01 to 06.
- Running the whole suite and the acceptance tests: ticket 08.

## Done when

- `feature-flow --version` prints `feature-flow 0.52.0` and the two version files agree (the first check below prints `0.52.0`; `test_plugin.py` prints `OK`).
- `feature-flow blocks book context --version 3` prints the new page, and its example validates (the book tests print `OK`).
- `python3 -m feature_flow blocks book --markdown --version 3` equals `guides/flow-book.md` (the check below prints `book in sync True`).
- `docs/releases.md` has a `## 0.52.0` entry above `## 0.51.0` (the last check prints `0.52.0`).

```check
# The conductor runs this block before review.
$ python3 -c "import feature_flow; print(feature_flow.__version__)"
prints 0.52.0
$ python3 -m unittest discover -s tests/py -p "test_plugin.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_block_book.py"
prints OK
$ python3 -c "import subprocess,sys,pathlib; out=subprocess.run([sys.executable,'-m','feature_flow','blocks','book','--markdown','--version','3'],capture_output=True,text=True).stdout; print('book in sync', out == pathlib.Path('guides/flow-book.md').read_text(encoding='utf-8'))"
prints book in sync True
$ python3 -c "import re,pathlib; print(re.findall(r'^## (0\.5[12]\.0)', pathlib.Path('docs/releases.md').read_text(encoding='utf-8'), re.M)[0])"
prints 0.52.0
```

## Reference

- spec.md § Scope, Interfaces
- `plans/flow-interpreter/tasks/12-docs-release.md` (the last release ticket; read-only)

## Answer

- **Built**: `feature_flow/plan/block_data/v3/book.json` (new `context` page in `program-steps`, `block: null`, example is the careful template with a context set on `build`), `guides/flow-book.md` (regenerated), `docs/block-flow.md`, `docs/limits.md`, `docs/releases.md` (0.52.0), `README.md`, version 0.52.0 in `feature_flow/__init__.py`, `.claude-plugin/plugin.json`, `tests/run.sh`.
- **Proof**: version prints `0.52.0` and `feature-flow --version` prints `feature-flow 0.52.0`; `test_plugin.py`, `test_block_book.py` and `test_blocks_v3_surface.py` print OK; `blocks validate` on the page's example returns `"valid": true`; `book in sync True`; first `docs/releases.md` match is `0.52.0`. The whole suite is left to the conductor's gate.
- **Decisions**: `block: null` and `version: null` like the recipe pages, so the one-page-per-block-type test is unaffected and no ratchet class is computed. `test_block_book.py` needed no change (it has no page count).
Extra file: tests/py/test_blocks_v3_surface.py - line 101 pinned the exact page list of program-steps; it now expects the eight block pages plus `context`.
- **Shortcuts taken**: none.
- **For later tickets**: ticket 08 runs the full suite and acceptance tests.

## Review findings (round 1, pair review)

QUALITY

I re-ran the five Done when checks. They pass: version 0.52.0, `test_plugin.py` OK, `test_block_book.py` OK, book in sync True, and the newest release entry is 0.52.0. I also ran `test_blocks_v3_surface.py` and it passes. I did not run the full suite, as instructed.

Later commits: none. END equals HEAD (`bf5819b`). I never read `## Answer`.

1. major `feature_flow/plan/block_data/v3/book.json` (and `feature_flow/plan/block_data/v2/book.json`): the book does not show the field with its limit, so the story 6 acceptance test `test_the_book_pages_list_the_field_with_its_limit` fails. `blocks book agent` shows no `context` parameter, and neither does `blocks book review`.
   - **Cause:** those two pages are pinned to block versions 1 and 2, whose schemas have no `context`. The `scout`, `tester` and `consult` pages do list it.
   - **Fix:** make the `agent` and `review` book pages resolve to a block version whose schema has `context`, or add v3 pages for them. Then the book shows the field and its 2000 limit for all five steps. If the ticket's one-page scope forbids this, that is a design question for the architect.
   - (no rule)
2. major `feature_flow/plan/block_data/v3/book.json`: the new `context` page has `block: null`, so `parameters` is `[]`. `docs/block-flow.md` says "The parameters and an example flow are on the `context` page of the book", and the ticket says the page covers the field and the limit. The page's prose does give the limit, but there is no parameter row (name, type, optional, 2000). Either give the page a parameter listing, or reword the `docs/block-flow.md` sentence so it does not promise one. (no rule)
3. minor `tests/py/test_blocks_v3_surface.py`: this file is outside the ticket's Touches line. The change at line 101 is needed, because that test pins the exact `program-steps` page list and fails once the page is added. It is a one-line, minimal edit, so I raise no finding on it. Add the file to Touches next time. (no rule)
4. minor `docs/block-flow.md` and `README.md`: the links point at the section anchor `#version-3-the-flow-is-the-program`, not at the bullet itself. This is acceptable, but a reader has to scan the section for the bullet. (no rule)

Hostile-caller probes. The diff adds docs, a book page and a version string, and no code path. I checked the following inputs.
- **`context` text:** the docs say it cannot change role, model, access or tools. The code was out of scope for this diff, and I did not find the docs claiming more than the spec does.
- **`book.json` `set_inputs`:** the example validates, because `test_block_book.py` passes.
- **`guides/flow-book.md`:** it is a pure addition and matches a fresh render.
- **Version string:** it appears in three places and all agree (`__init__.py`, `plugin.json`, `tests/run.sh`).
- **Skips:** the diff adds no skips and removes no tests or checks.

No blocker-class hole turned up in the diff.

REVIEW: FAIL

SPEC
- `feature-flow --version` prints `feature-flow 0.52.0` and the two version files agree: MET (conductor). I read the diff: `feature_flow/__init__.py`, `.claude-plugin/plugin.json` and the `tests/run.sh` pin all say 0.52.0.
- `blocks book context --version 3` prints the new page and its example validates: MET (conductor). The `context` page is in `feature_flow/plan/block_data/v3/book.json`, chapter `program-steps`, `block` null, `flow_version` 3, with a whole example flow.
- `blocks book --markdown --version 3` equals `guides/flow-book.md`: MET (conductor).
- `docs/releases.md` has `## 0.52.0` above `## 0.51.0`: MET (conductor).
- Acceptance test `plans/agent-context/acceptance/test_story_6_plans_without_a_context_run_as_before.py::test_the_book_pages_list_the_field_with_its_limit`: NOT MET. I did not run the full acceptance suite myself, because the conductor reported this failure. I did run `feature-flow blocks book agent --version 3`. It lists `role`, `model`, `guide`, `access` and `tools` and no `context` parameter. The acceptance test expects every page for `agent`, `review`, `scout`, `tester` and `consult` to list `context`.
  - Cause: `block_book._parameters(block, item["version"])` builds parameters from the schema of each page's own version (1 or 2). It never sees the version 3 `context` property.
  - This ticket's Touches line has no code file, and spec line 137 only asks for "one page that explains it". So the ticket as written could not deliver this. Ticket 08 only confirms the run, so no later ticket delivers it either.
  - The feature still has this gap. Either `block_book.py` (plus its tests) needs a change, or the acceptance test is wrong about the book. That is a decision for the architect or conductor, not the reviewer.
- scope: OK. The one file outside the Touches line is `tests/py/test_blocks_v3_surface.py`, and the ticket did need it: line 101 pins the exact `program-steps` page list, so adding the page breaks it. The one-line edit is minimal and correct. The changes to `plans/agent-context/learnings.md` and `plans/agent-context/map.md` are the author's standing notes.
- test first: n/a (`Test first: no`).

Findings
- No book page lists the `context` parameter with its 2000-character limit, which the acceptance bar requires (no rule).
- `docs/block-flow.md` says "The parameters and an example flow are on the `context` page of the book". The page has a purpose, evidence and an example, but no parameters list, because `block` is null (no rule).

I formed the verdict from the ticket as it stood at the base commit and from the diff with the ticket folder excluded. I did not read the `## Answer`. A grep for acceptance references showed one line of the Answer (ticket 07 line 61, "ticket 08 runs the full suite and acceptance tests"). It did not affect the verdict. The range ended at `bf5819b`, which is also HEAD, so there are no later commits I skipped.

LEVEL: 3
REVIEW: FAIL

## Answer (round 2)

- **Built**: `feature_flow/plan/block_data/v3/book.json` gained v3 pages `agent` and `review` (block version 3, `flow_version` 3, same ids and chapters as the v2 pages, the careful template with a `context` set as the example); `guides/flow-book.md` regenerated; `docs/block-flow.md` bullet reworded.
- **Proof**: `blocks book agent --version 3` and `review --version 3` list `context`; `agent --version 2` has no `context` (v2 book file untouched); `chapters(2)` 25 ids/25 unique, `chapters(3)` 37/37; `test_block_book.py`, `test_blocks_v3_surface.py`, `test_plugin.py` print OK; `book in sync True`. The story 6 book acceptance test no longer fails. The acceptance run still has 3 failures, all in story 4 `test_an_appended_step_with_a_context_is_looser_where_it_would_be_stricter` (scout, consult, review); that is ratchet behaviour, not the book, and not in this ticket's Touches.
- **Review fixes**: 1 fixed by v3 pages (a v3 page replaces the v2 entry in the version 3 lookup by id; the chapter lists stay in the v2 chapters, so no duplicate ids). 2 fixed by rewording the `docs/block-flow.md` sentence to say where the parameter is listed (the five step pages) and that the `context` page has the whole example. 3 and 4 need no change.
- **Shortcuts taken**: none.
- **For later tickets**: story 4 acceptance failure for scout, consult and review needs a look in ticket 08 or a ratchet ticket.
