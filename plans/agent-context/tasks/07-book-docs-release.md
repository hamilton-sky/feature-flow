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
