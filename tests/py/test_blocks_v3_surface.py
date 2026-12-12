"""Version 3 through the CLI, the book and the MCP tools (flow-interpreter, Story 8)."""

import asyncio
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from feature_flow.plan import block_book
from feature_flow.plan.block_modes_v3 import mode_flow_v3

HAS_VALIDATOR = importlib.util.find_spec("jsonschema") is not None
HAS_MCP = importlib.util.find_spec("mcp") is not None
NEW = ("brainstorm", "scout", "tester", "acceptance_run", "fix_tickets", "consult", "plan_repair", "handoff")
RECIPES = ("recipe-tester-after-first-ticket", "recipe-consult-before-review", "recipe-acceptance-run")
CLASSES = ("none", "stricter", "scope", "looser", "forbidden")


def cli(*args, stdin=b""):
    return subprocess.run(
        [sys.executable, "-m", "feature_flow", "blocks", *args], cwd=ROOT, capture_output=True, input=stdin,
        env=dict(os.environ, PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1", FLOW_DIR="plans"), timeout=90,
    )


def out(*args, code=0):
    run = cli(*args)
    assert run.returncode == code, run.stderr
    return json.loads(run.stdout)


def error_code(*args):
    run = cli(*args)
    assert run.returncode == 2 and run.stdout == b"", (run.returncode, run.stdout, run.stderr)
    return json.loads(run.stderr)["error"]["code"]


class CliVersionTests(unittest.TestCase):
    def test_list_and_get_take_a_version(self):
        self.assertEqual(len(out("list")["blocks"]), 12)
        self.assertEqual(len(out("list", "--version", "2")["blocks"]), 13)
        listed = {block["type"]: block for block in out("list", "--version", "3")["blocks"]}
        self.assertEqual(len(listed), 21)
        self.assertEqual(set(NEW) - set(listed), set())
        self.assertEqual(listed["tester"]["version"], 3)
        got = out("get", "tester", "--version", "3")
        self.assertEqual(got["scaffold"]["type"], "tester")
        self.assertEqual(got["scaffold"]["version"], 3)
        self.assertEqual(error_code("get", "tester"), "unknown_block")
        self.assertEqual(error_code("get", "nothing", "--version", "3"), "unknown_block")
        self.assertEqual(error_code("list", "--version", "4"), "usage")

    def test_mode_version_3_prints_the_interpreter_template(self):
        for mode in ("fix", "careful", "explore"):
            flow = out("mode", mode, "--version", "3")
            self.assertEqual(flow, mode_flow_v3(mode))
            self.assertEqual(flow["version"], 3)
        self.assertEqual(out("mode", "careful")["version"], 1)
        self.assertEqual(error_code("mode", "nothing", "--version", "3"), "unknown_mode")

    @unittest.skipUnless(HAS_VALIDATOR, "install the blocks extra")
    def test_validate_diff_and_explain_read_the_flows_own_version(self):
        flow = json.dumps(mode_flow_v3("careful")).encode()
        run = cli("validate", "-", stdin=flow)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertTrue(json.loads(run.stdout)["valid"])
        run = cli("diff", "-", stdin=flow)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout)["class"], "none")
        run = cli("explain", "-", stdin=flow)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("tester", [step["id"] for step in json.loads(run.stdout)["steps"]])
        broken = mode_flow_v3("careful")
        broken["steps"] = [step for step in broken["steps"] if step["id"] != "floor-guard"]
        run = cli("validate", "-", stdin=json.dumps(broken).encode())
        self.assertEqual(run.returncode, 1)
        self.assertIn("floor-guard", run.stdout.decode())


class BookVersionTests(unittest.TestCase):
    def test_version_2_and_the_default_keep_the_old_chapters(self):
        old = out("book")
        self.assertEqual(out("book", "--version", "2"), old)
        self.assertEqual(len(old["chapters"]), 7)
        self.assertNotIn("brainstorm", {p["id"] for c in old["chapters"] for p in c["pages"]})

    def test_version_3_adds_the_program_chapters(self):
        chapters = out("book", "--version", "3")["chapters"]
        self.assertEqual([c["id"] for c in chapters][:7], [c["id"] for c in out("book")["chapters"]])
        by_id = {c["id"]: c for c in chapters}
        self.assertEqual(by_id["program-steps"]["title"], "Program steps")
        self.assertEqual([p["id"] for p in by_id["program-steps"]["pages"]], list(NEW) + ["context"])
        self.assertEqual([p["id"] for p in by_id["program-recipes"]["pages"]], list(RECIPES))

    def test_a_version_3_page_is_found_with_or_without_the_version(self):
        self.assertEqual(out("book", "tester"), out("book", "tester", "--version", "3"))
        self.assertEqual(error_code("book", "tester", "--version", "2"), "unknown_page")
        self.assertEqual(out("book", "decide", "--version", "3"), out("book", "decide"))

    def test_each_new_page_has_parameters_a_valid_example_and_a_class(self):
        for ident in NEW + RECIPES:
            with self.subTest(page=ident):
                item = block_book.page(ident)
                self.assertEqual(item["chapter"], "program-steps" if ident in NEW else "program-recipes")
                self.assertTrue(item["purpose"] and item["evidence"])
                self.assertEqual(item["example"]["version"], 3)
                if ident in NEW:
                    self.assertEqual((item["block"], item["version"]), (ident, 3))
                    self.assertTrue(item["parameters"])
                    self.assertIn(item["ratchet"], CLASSES)
                else:
                    self.assertIsNone(item["block"])
                if HAS_VALIDATOR:
                    from feature_flow.plan import block_catalog

                    result = block_catalog.validate_flow(item["example"])
                    self.assertTrue(result["valid"], (ident, result["issues"]))

    def test_the_cases_of_the_bar_have_the_expected_class(self):
        recipe = block_book.page("recipe-tester-after-first-ticket")
        tester = next(step for step in recipe["example"]["steps"] if step["id"] == "tester")
        self.assertEqual(tester["inputs"], {"after_ticket": "01"})
        self.assertIsNone(recipe["ratchet"])
        self.assertEqual(block_book.page("consult")["ratchet"], "stricter")
        self.assertEqual(block_book.page("tester")["ratchet"], "none")

    def test_the_markdown_names_the_new_pages(self):
        text = block_book.render_markdown()
        for ident in NEW + RECIPES:
            self.assertIn(block_book.page(ident)["title"], text)
        self.assertIn("## Program steps", text)
        self.assertNotIn("## Program steps", block_book.render_markdown(2))


@unittest.skipUnless(HAS_MCP, "install the mcp extra")
class McpVersionTests(unittest.IsolatedAsyncioTestCase):
    @asynccontextmanager
    async def client(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        with tempfile.TemporaryDirectory(prefix="flow-v3-mcp-") as cwd, tempfile.TemporaryFile(mode="w+") as err:
            params = StdioServerParameters(
                command=sys.executable, args=["-m", "feature_flow", "blocks", "mcp"], cwd=cwd,
                env={"PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1", "FLOW_DIR": "plans"})
            async with stdio_client(params, errlog=err) as (read, write):
                async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=120)) as client:
                    await client.initialize()
                    yield client

    async def test_the_tools_take_a_version_and_answer_as_the_cli_does(self):
        async def call(client, name, arguments, *cli_args):
            result = await client.call_tool("blocks_" + name, arguments)
            self.assertFalse(result.isError, result.content)
            expected = await asyncio.to_thread(out, *cli_args)
            self.assertEqual(result.structuredContent, expected)

        async with self.client() as client:
            await call(client, "list", {"version": 3}, "list", "--version", "3")
            await call(client, "list", {}, "list")
            await call(client, "get", {"type": "tester", "version": 3}, "get", "tester", "--version", "3")
            await call(client, "mode", {"mode": "careful", "version": 3}, "mode", "careful", "--version", "3")
            await call(client, "mode", {"mode": "careful"}, "mode", "careful")
            await call(client, "book", {"version": 3}, "book", "--version", "3")
            await call(client, "book", {}, "book")
            await call(client, "page", {"page": "handoff", "version": 3}, "book", "handoff", "--version", "3")
            bad = await client.call_tool("blocks_list", {"version": 4})
            self.assertTrue(bad.isError)
            self.assertEqual(bad.structuredContent["error"]["code"], "usage")


if __name__ == "__main__":
    unittest.main()
