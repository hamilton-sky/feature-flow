"""Story 7: the book of blocks over the CLI and the MCP, in chapters and pages."""

import json
import tempfile
import unittest
from pathlib import Path

import dynflow_support as s
from dynflow_mcp import McpCase, requires_mcp

CHAPTERS = ["reading-a-flow", "doing-work", "proving", "scheduling", "choosing-the-path",
            "changing-a-running-flow", "recipes"]
BOOK = s.ROOT / "guides" / "flow-book.md"


def cli_json(*args):
    code, out, err = s.cli(s.ROOT, "blocks", *args)
    assert code == 0, (code, out, err)
    return json.loads(out)


def all_pages():
    return [page["id"] for chapter in cli_json("book")["chapters"] for page in chapter["pages"]]


@s.requires_blocks
class BookOnTheCli(unittest.TestCase):
    # The MCP tool `blocks_book` lists the chapters in order ... each with its title and its pages' ids and titles.
    # (`feature-flow blocks book` prints the same chapters as JSON.)
    def test_book_lists_the_chapters_in_order(self):
        book = cli_json("book")
        self.assertEqual([chapter["id"] for chapter in book["chapters"]], CHAPTERS)
        for chapter in book["chapters"]:
            self.assertTrue(chapter["title"])
            self.assertTrue(chapter["pages"], chapter)
            for page in chapter["pages"]:
                self.assertTrue(page["id"] and page["title"], page)

    # `blocks_page` with `{"page": "decide"}` returns the page: its purpose, its parameters (each with name, type,
    # whether it is required, from the block's schema: `by`, `question`, `options`, `default`, `max`), an example
    # flow, the ratchet class of adding it (`stricter`) and the evidence it leaves.
    def test_the_decide_page(self):
        page = cli_json("book", "decide")
        self.assertEqual(page["id"], "decide")
        self.assertEqual(page["block"], "decide")
        self.assertTrue(page["purpose"])
        self.assertTrue(page["evidence"])
        self.assertEqual(page["ratchet"], "stricter")
        params = {p["name"]: p for p in page["parameters"]}
        self.assertEqual(set(params), {"by", "question", "options", "default", "max"})
        for name in ("by", "question", "options", "default"):
            self.assertTrue(params[name]["required"], name)
        self.assertFalse(params["max"]["required"])
        for p in params.values():
            self.assertTrue(p["type"])
        code, result = s.validate(page["example"])
        self.assertEqual(code, 0, result)
        self.assertTrue(result["valid"], result)

    # Every block type has a page, and every page's example passes `blocks_validate` (and `feature-flow blocks
    # validate`).
    def test_every_block_type_has_a_page_and_every_example_validates(self):
        types = {block["type"] for block in cli_json("list")["blocks"]} | {"decide"}
        blocks = set()
        for page_id in all_pages():
            page = cli_json("book", page_id)
            self.assertEqual(page["id"], page_id)
            if page.get("block"):
                blocks.add(page["block"])
            code, result = s.validate(page["example"])
            self.assertEqual((code, result and result["valid"]), (0, True), (page_id, result))
        self.assertEqual(types - blocks, set())

    # `feature-flow blocks book --markdown` prints exactly the text of `guides/flow-book.md`.
    def test_markdown_is_exactly_the_guide(self):
        self.assertTrue(BOOK.is_file(), "guides/flow-book.md is missing")
        code, out, err = s.cli(s.ROOT, "blocks", "book", "--markdown")
        self.assertEqual(code, 0, err)
        self.assertEqual(out, BOOK.read_text(encoding="utf-8"))

    # A book page id that does not exist: error code `unknown_page` (CLI exit 2).
    def test_an_unknown_page_is_a_usage_error(self):
        code, out, err = s.cli(s.ROOT, "blocks", "book", "no-such-page")
        self.assertEqual(code, 2, out)
        self.assertEqual(out, "")
        self.assertEqual(json.loads(err)["error"]["code"], "unknown_page")


@requires_mcp
class BookOverMcp(McpCase):
    async def test_blocks_book_and_blocks_page(self):
        with tempfile.TemporaryDirectory() as cwd:
            async with self.client(Path(cwd)) as client:
                tools = await self.tools(client)
                self.assertIn("blocks_book", tools)
                self.assertIn("blocks_page", tools)
                book = await client.call_tool("blocks_book", {})
                self.assertFalse(book.isError, book.content)
                self.assertEqual([c["id"] for c in book.structuredContent["chapters"]], CHAPTERS)
                self.assertEqual(book.structuredContent, cli_json("book"))
                page = await client.call_tool("blocks_page", {"page": "decide"})
                self.assertFalse(page.isError, page.content)
                self.assertEqual(page.structuredContent, cli_json("book", "decide"))
                self.assertEqual(page.structuredContent["ratchet"], "stricter")
                missing = await client.call_tool("blocks_page", {"page": "no-such-page"})
                self.assertEqual(self.error_code(missing), "unknown_page")

    async def test_every_page_example_passes_blocks_validate(self):
        with tempfile.TemporaryDirectory() as cwd:
            async with self.client(Path(cwd)) as client:
                book = (await client.call_tool("blocks_book", {})).structuredContent
                ids = [page["id"] for chapter in book["chapters"] for page in chapter["pages"]]
                self.assertTrue(ids)
                for page_id in ids:
                    page = (await client.call_tool("blocks_page", {"page": page_id})).structuredContent
                    result = await client.call_tool("blocks_validate", {"flow": page["example"]})
                    self.assertFalse(result.isError, (page_id, result.content))
                    self.assertTrue(result.structuredContent["valid"], (page_id, result.structuredContent))


if __name__ == "__main__":
    unittest.main()
