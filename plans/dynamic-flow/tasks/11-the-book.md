# Write the book of blocks once and serve it as a guide, from the CLI and over the MCP

Type: task
Status: resolved
Blocked by: 01, 02, 03, 08
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Acceptance: python3 -m unittest discover -s plans/dynamic-flow/acceptance -p "test_story_7_*.py" -v
Touches: feature_flow/plan/block_book.py, feature_flow/plan/block_data/v2/book.json, guides/flow-book.md, feature_flow/commands/block_api.py, feature_flow/commands/blocks.py, feature_flow/commands/block_mcp.py, feature_flow/commands/block_mcp_schemas.py, tests/py/test_trust_runner.py, tests/py/test_blocks_mcp.py, tests/py/test_block_book.py

The book teaches an agent to compose a flow, Storybook style: chapters of pages (spec.md § Stories, Story 7; § Design, The book; § Decisions, The book's single source, Where the rendered book sits).

- **The source.** `feature_flow/plan/block_data/v2/book.json` (new) holds the chapters in order, `reading-a-flow`, `doing-work`, `proving`, `scheduling`, `choosing-the-path`, `changing-a-running-flow`, `recipes`, each with a title, a short text and its page ids; and the pages, each with a title, its chapter, the block and version it is about (or none), its purpose, the evidence it leaves, and its example as the mode it extends plus the steps it appends (and where they are listed). Every one of the thirteen block types has a page in the chapter it belongs to (`agent`, `command`, `tool` and `page` in doing-work; `run_check`, `gate` and `review` in proving; `for_each_ticket`, `parallel` and `use_flow` in scheduling; `when`, `decide` and `ask_human` in choosing-the-path); reading-a-flow covers the flow document, `needs`, `at` and the boundaries; changing-a-running-flow covers the ratchet classes, `adopt`, `unsafe` and `blocks propose`; recipes hold whole examples (a security review on a touched path, an architect after two failures, a question before a risky ticket, a check at the end). The text follows spec.md § Design and § Interfaces.
- **The code.** `feature_flow/plan/block_book.py` (new): `chapters()` → `{"chapters": [{"id", "title", "text", "pages": [{"id", "title"}]}]}`; `page(page_id)`, which fills `parameters` from the block's schema (`catalog_get(type, version)`: each property's name, its type or allowed values, whether it is required, its description), builds `example` as the mode template plus the page's steps (a whole flow that passes `validate_flow`), and computes `ratchet` as `block_ratchet.classify(template, example)["class"]` (a block that may not be appended gets `forbidden`; a page not about one block gets `null`); `render_markdown()`, the whole book as Markdown, deterministic. Unknown page id: `ValueError`.
- **The guide.** `guides/flow-book.md` (new) is exactly `render_markdown()`'s text. In `tests/py/test_trust_runner.py`'s `test_it_names_every_guide_and_template_feature_flow_ships`, name `flow-book.md` as the one generated guide the trusted runner does not hash (its source is hashed with the package under `feature_flow/`), and change nothing else in that test. `scripts/flow-trust.py` does not change.
- **The CLI.** `feature-flow blocks book [ID] [--markdown]` in `blocks.py` through `block_api`: no ID prints `{"chapters": [...]}`; a page id prints the page; `--markdown` prints the guide's text; an unknown id is the error `unknown_page` (exit 2, JSON on stderr).
- **The MCP.** Two read tools, always listed, `readOnlyHint` true, with output schemas: `blocks_book {}` and `blocks_page {page}`, returning what the CLI prints. Update `tests/py/test_blocks_mcp.py`'s pinned tool set and argument lists for them (and nothing else in it).

Add `tests/py/test_block_book.py` (new): the chapter ids in order; every block type has exactly one page; every page's `parameters` names every property of its block's schema, with the schema's required ones marked; every page's example passes `validate_flow` (skip that part without jsonschema); `decide`'s page has the ratchet class `stricter` and `command`'s `forbidden`; `guides/flow-book.md` equals `render_markdown()` (the drift test: regenerate the file with `feature-flow blocks book --markdown > guides/flow-book.md`); the CLI and the MCP tools give the same chapters and pages.

## Not in this ticket

- Teaching the planner and the plan reviewer to use the book: the guides' ticket.
- Version 2 `blocks list` and `blocks get`: the pages give the same parameters.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_block_book.py" -v` prints `OK`.
- `tests/py/test_trust_runner.py` and `tests/py/test_blocks_mcp.py` pass (each check below prints `OK`).
- `guides/flow-book.md` (new) is the render (the check below prints `same True`), and the book lists its seven chapters (the check below prints them).
- `bash tests/run.sh` passes (the gate runs it).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_block_book.py" -v
prints OK
$ python3 -m unittest discover -s tests/py -p "test_trust_runner.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_blocks_mcp.py"
prints OK
$ python3 -c "import pathlib; from feature_flow.plan.block_book import render_markdown; print('same', render_markdown() == pathlib.Path('guides/flow-book.md').read_text(encoding='utf-8'))"
prints same True
$ python3 -c "from feature_flow.plan.block_book import chapters; print([c['id'] for c in chapters()['chapters']])"
prints ['reading-a-flow', 'doing-work', 'proving', 'scheduling', 'choosing-the-path', 'changing-a-running-flow', 'recipes']
```

## Reference

- spec.md § Stories (Story 7), § Design (The book, Route targets, Facts, The ratchet, The floor layer), § Interfaces (MCP tools, `feature-flow blocks` CLI), § Decisions
- `feature_flow/plan/block_catalog.py` (`catalog_get`), `feature_flow/plan/block_modes.py` (`mode_flow`), `docs/block-flow.md` (today's block docs, read for tone), `scripts/flow-trust.py` (read-only: its `GUIDES` and `SKILL_GUIDES`)

## Answer

**Built**: `feature_flow/plan/block_book.py` (`chapters()`, `page()`, `render_markdown()`), `feature_flow/plan/block_data/v2/book.json` (7 chapters, 26 pages), `guides/flow-book.md` (generated), `block_api.book/book_markdown`, `blocks book [ID] [--markdown]`, MCP tools `blocks_book` and `blocks_page` with output schemas, `tests/py/test_block_book.py`, and the pinned sets in `tests/py/test_trust_runner.py` and `tests/py/test_blocks_mcp.py`.

**Proof**:
- `python3 -m unittest discover -s tests/py -p "test_block_book.py" -v`: 12 tests, OK.
- `test_trust_runner.py`: 77 tests, OK. `test_blocks_mcp.py`: 4 tests, OK. Also run: `test_blocks_cli.py`, `test_block_catalog.py`, `test_layout.py`, `test_install.py`: OK.
- The `same` check printed `same True`; the chapters check printed `['reading-a-flow', 'doing-work', 'proving', 'scheduling', 'choosing-the-path', 'changing-a-running-flow', 'recipes']`.
- Acceptance `test_story_7_*.py`: 7 tests, OK. Smoke command: ok.
- `bash tests/run.sh`: left to the conductor's gate.

**Decisions**:
- Test-first commit e79e7dd holds all three test files, including the one-line expected-set changes in the trust and MCP tests.
- `flow-book.md` is named in `test_trust_runner.py`'s expected set (`| {"flow-book.md"}`); `flow-trust.py` is unchanged.
- A page's example in `book.json` is `{mode, steps, listed, adopt?, unsafe?}`; `listed` maps `tickets` or `build-approved` to the ids appended to that step's list. Route-only steps are owned by the `when` that names them and are not listed (a step listed and routed is "multiply owned").
- Pages not about one block have `block`/`version`/`ratchet` null and `parameters` `[]`. `chapters()` entries also carry `text`.
- `--markdown` prints the raw text (the CLI writes strings as they are, not JSON); `--markdown` with a page id is a `usage` error.
- The `for_each_ticket` example has to carry a full floor (build, floor-guard, footprint, acceptance, test-first, review), since the floor layer checks any ticket loop.

**Shortcuts taken**: none. The examples are checked by `validate_flow`, not by admission (`admit`); a page example may not be admissible as a proposal.

**For later tickets**: 13 extends `block_mcp_schemas.py` and `block_mcp.py`: `OUTPUT_SCHEMAS` and `operations` now have `book` and `page` between `explain` and `progress`; the `fields` dict in `test_blocks_mcp.py` has them last. Changing `book.json` means regenerating the guide: `python3 -m feature_flow blocks book --markdown > guides/flow-book.md`. Ticket 12 (guides) can point the planner at `blocks book` and `guides/flow-book.md`.

## Review findings (round 1, floor guard)

floor guard: the diff weakens the bar instead of meeting it
suppress: tests/py/test_block_book.py: from feature_flow.plan import block_book, block_catalog  # noqa: E402
if a finding is intended, the ticket needs a line like: Floor: allow <category>

## Review fixes (round 1)

- Floor guard, `# noqa: E402` in `tests/py/test_block_book.py`: removed the comment; the import is unchanged. Re-ran `test_block_book.py` (12 tests OK), `test_trust_runner.py` (77 OK), `test_blocks_mcp.py` (4 OK); the `same` check printed `same True` and the chapters check printed the seven ids. `bash tests/run.sh`: left to the conductor's gate.
