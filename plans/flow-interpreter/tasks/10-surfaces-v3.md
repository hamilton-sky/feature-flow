# Serve version 3 in the CLI, the book and the MCP tools

Type: task
Status: open
Blocked by: 03
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Builder: backend
Acceptance: python3 -m unittest discover -s plans/flow-interpreter/acceptance -p "test_story_[68]_*.py"
Touches: feature_flow/plan/block_book.py, feature_flow/plan/block_data/v3/book.json (new), feature_flow/commands/block_api.py, feature_flow/commands/blocks.py, feature_flow/commands/block_mcp.py, feature_flow/commands/block_mcp_schemas.py, guides/flow-book.md, tests/py/test_block_book.py, tests/py/test_blocks_cli.py, tests/py/test_blocks_mcp.py, tests/py/test_blocks_v3_surface.py (new)

The planner and an MCP client author version 3 documents through the surfaces the catalog already has (spec.md, Story 8).

- **CLI** (`blocks.py`, `block_api.py`): `blocks list` and `blocks get TYPE` take `--version 1|2|3` (default as today); `blocks mode MODE --version 3` prints `mode_flow_v3(MODE)` (`block_api.get_mode`); `blocks validate`, `diff` and `explain` already read the flow's own `version`, so they work on version 3 after tickets 01 and 03: keep their output and exit codes and add a test.
- **Book**: `block_data/v3/book.json` (new) has one page per new block (`brainstorm`, `scout`, `tester`, `acceptance_run`, `fix_tickets`, `consult`, `plan_repair`, `handoff`) in the same shape as the version 2 pages (purpose, parameters from the schema, a valid example that is the mode's template plus the appended steps, and the ratchet class computed by the classifier), a chapter "Program steps" for them, and recipes for the three cases of the bar (tester after ticket 1, consult before review, the acceptance run as an explicit block). `block_book.py` merges it with the version 2 book; `guides/flow-book.md` is regenerated (`blocks book --markdown`) and the drift test in `tests/py/test_block_book.py` passes.
- **MCP** (`block_mcp.py`, `block_mcp_schemas.py`): `blocks_list`, `blocks_get`, `blocks_mode`, `blocks_book` and `blocks_page` accept an optional `version` argument (1, 2 or 3) and the output schemas allow the new fields; a call without it answers as before.

Tests: `tests/py/test_blocks_v3_surface.py` (new) covers the CLI flags, the pages (each of the eight pages' example validates and its ratchet class is one of the five), the MCP calls over stdio as `tests/py/test_blocks_mcp.py` makes them; the existing CLI, MCP and book tests pass unchanged (edit them only to add cases).

The only skip allowed in this ticket is the optional-extra guard, `unittest.skipUnless(find_spec("jsonschema"), ...)` or the same for `mcp`; any other skip, or a skip of another kind, is a floor failure.

## Not in this ticket

- The prose docs and the release notes: ticket 12.
- `--write` tools: unchanged.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_blocks_v3_surface.py"` prints `OK`.
- `python3 -m feature_flow blocks list --version 3` names `tester` (the check below prints it).
- The book drift test, the CLI and MCP tests pass (the checks below print `OK`).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_blocks_v3_surface.py"
prints OK
$ python3 -m feature_flow blocks list --version 3
prints tester
$ python3 -m unittest discover -s tests/py -p "test_block_book.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_blocks_cli.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_blocks_mcp.py"
prints OK
```

## Reference

- spec.md, Story 8, Interfaces (CLI and MCP)
- `feature_flow/plan/block_book.py` (`_book`, `page`, `render_markdown`), `feature_flow/plan/block_data/v2/book.json`, `feature_flow/commands/block_api.py` (`get_block`, `get_mode`, `book`), `feature_flow/commands/blocks.py`, `feature_flow/commands/block_mcp.py`

## Answer

