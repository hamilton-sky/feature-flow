"""The book of blocks: one source, served as chapters and pages and rendered as a guide."""

import importlib.util
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from feature_flow.plan import block_book, block_catalog  # noqa: E402

CHAPTERS = ["reading-a-flow", "doing-work", "proving", "scheduling", "choosing-the-path",
            "changing-a-running-flow", "recipes"]
HAS_VALIDATOR = importlib.util.find_spec("jsonschema") is not None
HAS_MCP = importlib.util.find_spec("mcp") is not None


def cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "feature_flow", "blocks", *args], cwd=ROOT, capture_output=True,
        env=dict(os.environ, PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1"), timeout=60,
    )


def page_ids():
    return [page["id"] for chapter in block_book.chapters()["chapters"] for page in chapter["pages"]]


class BookTests(unittest.TestCase):
    def test_the_chapters_come_in_order(self):
        book = block_book.chapters()
        self.assertEqual([c["id"] for c in book["chapters"]], CHAPTERS)
        for chapter in book["chapters"]:
            self.assertTrue(chapter["title"] and chapter["text"] and chapter["pages"], chapter["id"])
            for page in chapter["pages"]:
                self.assertEqual(set(page), {"id", "title"})

    def test_block_pages_sit_in_their_chapters(self):
        where = {"doing-work": {"agent", "command", "tool", "page"},
                 "proving": {"run_check", "gate", "review"},
                 "scheduling": {"for_each_ticket", "parallel", "use_flow"},
                 "choosing-the-path": {"when", "decide", "ask_human"}}
        for chapter, blocks in where.items():
            found = {block_book.page(page["id"])["block"] for c in block_book.chapters()["chapters"]
                     if c["id"] == chapter for page in c["pages"]}
            self.assertTrue(blocks <= found, (chapter, blocks - found))

    def test_every_block_type_has_exactly_one_page(self):
        types = {b["type"] for b in block_catalog.catalog_list(2)["blocks"]}
        self.assertEqual(len(types), 13)
        blocks = [block_book.page(i)["block"] for i in page_ids()]
        blocks = [b for b in blocks if b]
        self.assertEqual(sorted(blocks), sorted(types))

    def test_every_page_names_every_parameter_of_its_block(self):
        for page_id in page_ids():
            page = block_book.page(page_id)
            self.assertEqual(page["id"], page_id)
            self.assertTrue(page["title"] and page["purpose"] and page["evidence"], page_id)
            if not page["block"]:
                self.assertEqual(page["parameters"], [])
                self.assertIsNone(page["ratchet"])
                continue
            schema = block_catalog.catalog_get(page["block"], page["version"])["input_schema"]
            self.assertEqual([p["name"] for p in page["parameters"]], list(schema["properties"]), page_id)
            for parameter in page["parameters"]:
                self.assertEqual(parameter["required"], parameter["name"] in schema["required"])
                self.assertTrue(parameter["type"], (page_id, parameter["name"]))
                self.assertIn("description", parameter)

    @unittest.skipUnless(HAS_VALIDATOR, "install the blocks extra")
    def test_every_example_passes_validate_flow(self):
        for page_id in page_ids():
            result = block_catalog.validate_flow(block_book.page(page_id)["example"])
            self.assertTrue(result["valid"], (page_id, result["issues"]))

    def test_the_ratchet_class_is_computed(self):
        self.assertEqual(block_book.page("decide")["ratchet"], "stricter")
        self.assertEqual(block_book.page("command")["ratchet"], "forbidden")

    def test_an_unknown_page_is_a_value_error(self):
        with self.assertRaises(ValueError):
            block_book.page("no-such-page")

    def test_the_markdown_is_deterministic_and_names_every_page(self):
        text = block_book.render_markdown()
        self.assertEqual(text, block_book.render_markdown())
        for page_id in page_ids():
            self.assertIn(block_book.page(page_id)["title"], text)

    def test_the_guide_is_the_render(self):
        guide = ROOT / "guides" / "flow-book.md"
        self.assertEqual(guide.read_text(encoding="utf-8"), block_book.render_markdown())

    def test_the_cli_gives_the_same_chapters_and_pages(self):
        run = cli("book")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout), block_book.chapters())
        run = cli("book", "decide")
        self.assertEqual(json.loads(run.stdout), block_book.page("decide"))
        run = cli("book", "--markdown")
        self.assertEqual(run.stdout.decode("utf-8"), block_book.render_markdown())

    def test_the_cli_refuses_an_unknown_page(self):
        run = cli("book", "no-such-page")
        self.assertEqual(run.returncode, 2)
        self.assertEqual(run.stdout, b"")
        self.assertEqual(json.loads(run.stderr)["error"]["code"], "unknown_page")


@unittest.skipUnless(HAS_MCP, "install the mcp extra")
class BookOverMcpTests(unittest.IsolatedAsyncioTestCase):
    async def test_the_tools_give_what_the_cli_prints(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        params = StdioServerParameters(
            command=sys.executable, args=["-m", "feature_flow", "blocks", "mcp"],
            env={"PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1"}, cwd=ROOT,
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as client:
                await client.initialize()
                tools = {tool.name: tool for tool in (await client.list_tools()).tools}
                for name in ("blocks_book", "blocks_page"):
                    self.assertTrue(tools[name].annotations.readOnlyHint)
                    self.assertIsNotNone(tools[name].outputSchema)
                book = await client.call_tool("blocks_book", {})
                self.assertEqual(book.structuredContent, json.loads(cli("book").stdout))
                page = await client.call_tool("blocks_page", {"page": "decide"})
                self.assertEqual(page.structuredContent, json.loads(cli("book", "decide").stdout))
                missing = await client.call_tool("blocks_page", {"page": "no-such-page"})
                self.assertTrue(missing.isError)
                self.assertEqual(missing.structuredContent["error"]["code"], "unknown_page")


if __name__ == "__main__":
    unittest.main()
