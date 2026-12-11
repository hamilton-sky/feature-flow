"""Story 8: the catalog and the book list the new blocks.

The existing drift test (`guides/flow-book.md` matches the generated book) passes today and is not repeated. The MCP
tools are checked through `blocks_page`, whose one argument the project already names; the argument that selects
version 3 on the other tools is not named in the spec.
"""

import asyncio
import json
import os
import sys
import tempfile
import unittest

from ffsupport import ROOT, blocks_json, deep, drop_step, mode_flow_v3, scaffold, step, validate

NEW = ("brainstorm", "tester", "acceptance_run", "fix_tickets", "scout", "consult", "plan_repair", "handoff")
CLASSES = ("stricter", "scope", "looser", "forbidden")


def place(test, name):
    """A careful flow with the scaffold of block `name` where a planner would put it."""
    flow = mode_flow_v3(test, "careful")
    new = scaffold(test, name)
    test.assertEqual(new["type"], name)
    if name in ("consult", "scout"):
        new["id"] = "placed-" + name
        names = step(flow, "tickets")["inputs"]["steps"]
        new["needs"] = [names[names.index("ticket-review") - 1]]
        names.insert(names.index("ticket-review"), new["id"])
        step(flow, "ticket-review")["needs"] = [new["id"]]
        flow["steps"].append(new)
    else:
        if name in ("tester", "acceptance_run"):  # at most one per flow: this one stands in for the template's
            flow = drop_step(flow, step_of_type(flow, name)["id"])
        new["id"] = "placed-" + name
        if name in ("acceptance_run", "fix_tickets"):
            new["needs"] = ["tickets"] if name == "acceptance_run" else ["acceptance-run"]
        flow["steps"].append(new)
        if name == "acceptance_run":  # the template's fix tickets follow this one
            step(flow, "acceptance-fixes")["needs"] = [new["id"]]
        if name in ("tester", "acceptance_run", "fix_tickets"):  # run-level steps are owned by build-approved
            step(flow, "build-approved")["inputs"]["then"].append(new["id"])
    return flow


def step_of_type(flow, name):
    return next(s for s in flow["steps"] if s["type"] == name)


def page_of(test, name):
    chapters = blocks_json(test, "book", "--version", "3")["chapters"]
    ids = [p["id"] for chapter in chapters for p in chapter["pages"]]
    found = [i for i in ids if i.replace("-", "_") == name]
    test.assertTrue(found, "the book has no page for %s: %s" % (name, ids))
    return found[0], blocks_json(test, "book", found[0], "--version", "3")


class Catalog(unittest.TestCase):
    # - [ ] `feature-flow blocks list --version 3` names `brainstorm`, `tester`, `acceptance_run`, `fix_tickets`,
    #       `scout`, `consult`, `plan_repair` and `handoff` ...
    def test_list_version_3_names_the_eight_new_blocks(self):
        listed = {block["type"] for block in blocks_json(self, "list", "--version", "3")["blocks"]}
        self.assertFalse(set(NEW) - listed, "missing: %s" % sorted(set(NEW) - listed))
        self.assertIn("run_check", listed)  # the version 2 catalog is still there

    # - [ ] ... `blocks get <name> --version 3` gives a scaffold that validates once placed in a flow.
    def test_get_version_3_gives_a_scaffold_that_validates_once_placed_in_a_flow(self):
        for name in NEW:
            with self.subTest(block=name):
                got = blocks_json(self, "get", name, "--version", "3")
                self.assertTrue(got["input_schema"])
                rc, result = validate(self, place(self, name))
                self.assertEqual((rc, result["valid"], result["issues"]), (0, True, []))


class Book(unittest.TestCase):
    # - [ ] `blocks book` has a page for each of them, with its parameters, a valid example and its ratchet class ...
    def test_the_book_has_a_page_for_each_new_block(self):
        for name in NEW:
            with self.subTest(block=name):
                page = page_of(self, name)[1]
                self.assertTrue(page["parameters"], page)
                for parameter in page["parameters"]:
                    self.assertTrue(parameter["name"])
                rc, result = validate(self, page["example"])
                self.assertEqual((rc, result["valid"]), (0, True), result)
                self.assertTrue(any(word in json.dumps(page).lower() for word in CLASSES),
                                "the page names no ratchet class: %s" % page)

    # - [ ] ... the MCP tools `blocks_list`, `blocks_get`, `blocks_book` and `blocks_page` serve the same.
    def test_the_mcp_page_tool_serves_the_same_page_as_the_cli(self):
        found = {name: page_of(self, name) for name in NEW}
        got = asyncio.run(self.mcp_pages({name: ident for name, (ident, _) in found.items()}))
        self.assertEqual(got, {name: page for name, (_, page) in found.items()})

    async def mcp_pages(self, ids):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        with tempfile.TemporaryDirectory() as cwd, tempfile.TemporaryFile(mode="w+") as errlog:
            params = StdioServerParameters(
                command=sys.executable, args=["-m", "feature_flow", "blocks", "mcp"], cwd=cwd,
                env={"PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1", "FLOW_DIR": "plans"})
            pages = {}
            async with stdio_client(params, errlog=errlog) as (read, write):
                async with ClientSession(read, write) as client:
                    await client.initialize()
                    for name in NEW:
                        result = await client.call_tool("blocks_page", {"page": ids[name]})
                        self.assertFalse(result.isError, result.content)
                        pages[name] = result.structuredContent
            return pages


if __name__ == "__main__":
    unittest.main()
