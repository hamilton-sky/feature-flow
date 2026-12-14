"""A small synchronous client for `feature-flow blocks mcp`, for the drive_status tests. Not a test file."""

import asyncio
import importlib.util
import json
import os
import sys
import tempfile
from datetime import timedelta

from fixture import ROOT

HAS_MCP = importlib.util.find_spec("mcp") is not None


async def _session(cwd, options, work):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(
        command=sys.executable, args=["-m", "feature_flow", "blocks", "mcp", *options],
        env={"PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1", "FLOW_DIR": "plans"}, cwd=str(cwd))
    with tempfile.TemporaryFile(mode="w+") as stderr:
        async with stdio_client(params, errlog=stderr) as (read, write):
            async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=120)) as client:
                await client.initialize()
                return await work(client)


def with_client(cwd, work, *options):
    """Run `async work(client)` against a server started in cwd."""
    return asyncio.run(_session(cwd, options, work))


def list_tools(cwd, *options):
    async def work(client):
        return {tool.name: tool for tool in (await client.list_tools()).tools}
    return with_client(cwd, work, *options)


def call(cwd, name, arguments, *options):
    async def work(client):
        return await client.call_tool(name, arguments)
    return with_client(cwd, work, *options)


def result_text(result):
    """Everything a client could read from a result: the structured content and the text blocks."""
    parts = [json.dumps(result.structuredContent, sort_keys=True)]
    parts += [getattr(block, "text", "") or "" for block in result.content]
    return "\n".join(parts)
