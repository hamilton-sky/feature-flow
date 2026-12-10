"""An MCP stdio client for the acceptance tests of the book and the write tools (as tests/py/test_blocks_mcp.py)."""

import importlib.util
import os
import sys
import tempfile
import unittest
from contextlib import asynccontextmanager
from datetime import timedelta

from dynflow_support import ROOT

HAS_MCP = importlib.util.find_spec("mcp") is not None
requires_mcp = unittest.skipUnless(HAS_MCP, "install the mcp extra")

READ_TOOLS = {"blocks_%s" % name for name in (
    "list", "profiles", "get", "mode", "validate", "explain", "progress", "replay", "consultations")}
BOOK_TOOLS = {"blocks_book", "blocks_page"}
WRITE_READ_ONLY = {"blocks_diff", "blocks_pending"}
WRITE_TOOLS = {"blocks_save_draft", "blocks_propose", "blocks_decide"}


class McpCase(unittest.IsolatedAsyncioTestCase):
    @asynccontextmanager
    async def client(self, cwd, *options, env=None):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        server_env = {"PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1", "FLOW_DIR": "plans"}
        server_env.update(env or {})
        if "PATH" in os.environ:
            server_env.setdefault("PATH", os.environ["PATH"])
        params = StdioServerParameters(command=sys.executable,
                                       args=["-m", "feature_flow", "blocks", "mcp", *options],
                                       env=server_env, cwd=str(cwd))
        with tempfile.TemporaryFile(mode="w+") as stderr:
            async with stdio_client(params, errlog=stderr) as (read, write):
                async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=120)) as client:
                    await client.initialize()
                    yield client

    async def tools(self, client):
        return {tool.name: tool for tool in (await client.list_tools()).tools}

    def error_code(self, result):
        self.assertTrue(result.isError, result.content)
        return (result.structuredContent or {}).get("error", {}).get("code")
