"""Story 6: plans without a context run as before; the catalog, the book and the MCP tools show the field."""

import asyncio
import importlib.util
import os
import sys
import tempfile
import unittest
from contextlib import asynccontextmanager
from datetime import timedelta

import ctx_support as c

TAKE = ("agent", "review", "scout", "tester", "consult")
TAKE_NONE = ("gate", "run_check", "command", "when", "acceptance_run")
requires_mcp = unittest.skipUnless(importlib.util.find_spec("mcp"), "install the mcp extra")


def context_property(test, got):
    properties = got["input_schema"]["properties"]
    test.assertIn("context", properties, sorted(properties))
    return properties["context"]


class CatalogBookAndMcpShowTheField(unittest.TestCase):
    # - [ ] The catalog, the book and the MCP tools show the field, with its limit, for the blocks that take it.
    def test_the_catalog_shows_the_field_with_its_limit_for_the_blocks_that_take_it(self):
        for name in TAKE:
            with self.subTest(block=name):
                prop = context_property(self, c.blocks_json(self, "get", name, "--version", "3"))
                self.assertEqual(prop["type"], "string", prop)
                self.assertEqual(prop["maxLength"], c.LIMIT, prop)
                self.assertTrue(prop.get("description"), prop)

    def test_the_catalog_shows_no_field_for_the_blocks_that_take_none(self):
        context_property(self, c.blocks_json(self, "get", "agent", "--version", "3"))
        for name in TAKE_NONE:
            with self.subTest(block=name):
                got = c.blocks_json(self, "get", name, "--version", "3")
                self.assertNotIn("context", got["input_schema"].get("properties", {}))

    def test_the_book_pages_list_the_field_with_its_limit(self):
        for name in TAKE:
            with self.subTest(page=name):
                page = c.blocks_json(self, "book", name)
                params = {item["name"]: item for item in page["parameters"]}
                self.assertIn("context", params, sorted(params))
                self.assertFalse(params["context"]["required"], params["context"])
                self.assertIn(str(c.LIMIT), str(params["context"]), params["context"])

    def test_a_scaffold_stays_valid_without_the_optional_field(self):
        got = c.blocks_json(self, "get", "agent", "--version", "3")
        context_property(self, got)
        self.assertNotIn("context", got["scaffold"].get("inputs", {}))

    @requires_mcp
    def test_the_mcp_tools_show_the_field_with_its_limit(self):
        async def run():
            from mcp import ClientSession, StdioServerParameters
            from mcp.client.stdio import stdio_client

            env = {"PYTHONPATH": str(c.ROOT), "PYTHONDONTWRITEBYTECODE": "1", "FLOW_DIR": "plans"}
            if "PATH" in os.environ:
                env["PATH"] = os.environ["PATH"]
            with tempfile.TemporaryDirectory() as cwd, tempfile.TemporaryFile(mode="w+") as errlog:
                params = StdioServerParameters(command=sys.executable, args=["-m", "feature_flow", "blocks", "mcp"],
                                               env=env, cwd=cwd)
                async with stdio_client(params, errlog=errlog) as (read, write):
                    async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=120)) as client:
                        await client.initialize()
                        got = await client.call_tool("blocks_get", {"type": "agent", "version": 3})
                        page = await client.call_tool("blocks_page", {"page": "scout"})
                        return got.structuredContent, page.structuredContent

        got, page = asyncio.run(run())
        self.assertEqual(context_property(self, got)["maxLength"], c.LIMIT)
        self.assertIn("context", {item["name"] for item in page["parameters"]})


if __name__ == "__main__":
    unittest.main()
