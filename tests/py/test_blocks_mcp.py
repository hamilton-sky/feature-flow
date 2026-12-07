"""Use the MCP SDK client to exercise the public block server over stdio."""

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
HAS_MCP = importlib.util.find_spec("mcp") is not None


def run_cli(cwd, *args, stdin=b"", python_args=()):
    return subprocess.run(
        [sys.executable, *python_args, "-m", "feature_flow", "blocks", *args],
        cwd=cwd,
        env=dict(os.environ, PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1", FLOW_DIR="plans"),
        input=stdin,
        capture_output=True,
        timeout=90,
    )


class BlocksMcpOptionalTests(unittest.TestCase):
    def test_missing_mcp_extra_keeps_transport_stdout_clear(self):
        with tempfile.TemporaryDirectory() as cwd:
            run = run_cli(cwd, "mcp", python_args=("-S",))
        self.assertEqual(run.returncode, 2, run.stderr)
        self.assertEqual(run.stdout, b"")
        error = json.loads(run.stderr)["error"]
        self.assertEqual(error["code"], "mcp_unavailable")
        self.assertIn("feature-flow-cli[mcp]", error["message"])
        self.assertIn("Python 3.10", error["message"])


@unittest.skipUnless(HAS_MCP, "install the mcp extra")
class BlocksMcpTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="flow-blocks-mcp-")
        self.addCleanup(scratch.cleanup)
        self.cwd = Path(scratch.name)

    @asynccontextmanager
    async def client(self, *options):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "feature_flow", "blocks", "mcp", *options],
            env={"PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1", "FLOW_DIR": "plans"},
            cwd=self.cwd,
        )
        with tempfile.TemporaryFile(mode="w+") as stderr:
            try:
                async with stdio_client(params, errlog=stderr) as (read, write):
                    async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=120)) as client:
                        initialized = await client.initialize()
                        self.assertEqual(initialized.serverInfo.name, "feature-flow-blocks")
                        self.assertIsNotNone(initialized.capabilities.tools)
                        yield client
            except Exception:
                stderr.seek(0)
                sys.stderr.write(stderr.read())
                raise
            stderr.seek(0)
            self.assertNotIn("Traceback", stderr.read())

    async def cli_result(self, *args, cwd=None, stdin=b"", return_code=0):
        run = await asyncio.to_thread(run_cli, cwd or self.cwd, *args, stdin=stdin)
        self.assertEqual(run.returncode, return_code, run.stderr)
        if return_code == 2:
            self.assertEqual(run.stdout, b"")
            return json.loads(run.stderr)
        self.assertEqual(run.stderr, b"")
        return json.loads(run.stdout)

    async def assert_tool(self, client, name, arguments, expected, *, error=False):
        result = await client.call_tool(f"blocks_{name}", arguments)
        self.assertEqual(result.isError, error, result.content)
        self.assertEqual(result.structuredContent, expected)
        self.assertEqual(json.loads(result.content[0].text), expected)

    async def test_discovery_and_catalog_flow_parity(self):
        from jsonschema import Draft202012Validator

        fields = {
            "list": [], "get": ["type"], "mode": ["mode"],
            "validate": ["flow"], "explain": ["flow"],
            "progress": ["feature"], "replay": ["feature"], "consultations": ["feature"],
        }
        template = await self.cli_result("mode", "fix")
        command_flow = {
            "flow": "inspect-command", "version": 1,
            "steps": [{
                "id": "check", "type": "command", "version": 1,
                "inputs": {"shell": "echo ran > executed", "timeout_seconds": 1},
                "reason": "Preview a command step.",
            }],
        }
        async with self.client() as client:
            tools = {tool.name: tool for tool in (await client.list_tools()).tools}
            self.assertEqual(set(tools), {f"blocks_{name}" for name in fields})
            for name, arguments in fields.items():
                tool = tools[f"blocks_{name}"]
                schema = tool.inputSchema
                Draft202012Validator.check_schema(schema)
                self.assertEqual(schema["type"], "object")
                self.assertFalse(schema["additionalProperties"])
                self.assertEqual(list(schema["properties"]), arguments)
                self.assertEqual(schema["required"], arguments)
                self.assertTrue(tool.annotations.readOnlyHint)
                self.assertFalse(tool.annotations.openWorldHint)
            await self.assert_tool(client, "list", {}, await self.cli_result("list"))
            await self.assert_tool(client, "get", {"type": "run_check"}, await self.cli_result("get", "run_check"))
            await self.assert_tool(client, "mode", {"mode": "fix"}, template)
            for operation, flow in (("validate", template), ("explain", command_flow)):
                await self.assert_tool(client, operation, {"flow": flow}, await self.cli_result(
                    operation, "-", stdin=json.dumps(flow).encode(),
                ))
        self.assertEqual(list(self.cwd.iterdir()), [])

    async def test_structured_errors_match_cli(self):
        async with self.client() as client:
            for operation, key in (("get", "type"), ("mode", "mode")):
                expected = await self.cli_result(operation, "unknown", return_code=2)
                await self.assert_tool(client, operation, {key: "unknown"}, expected, error=True)
            for operation, bad_flow in (("validate", {}), ("explain", []), ("validate", None)):
                expected = await self.cli_result(operation, "-", stdin=json.dumps(bad_flow).encode(), return_code=1)
                await self.assert_tool(client, operation, {"flow": bad_flow}, expected)
            for name, arguments in (
                ("blocks_get", {"type": 1}),
                ("blocks_explain", {"filename": "flow.json"}),
                ("blocks_progress", {"feature": "sample", "repo": "elsewhere"}),
            ):
                call = await client.call_tool(name, arguments)
                self.assertTrue(call.isError)
                self.assertEqual(call.structuredContent["error"]["code"], "usage")
            call = await client.call_tool("blocks_execute", {})
            self.assertTrue(call.isError)
            self.assertEqual(call.structuredContent["error"]["code"], "unknown_tool")

    async def test_evidence_reads_are_scoped_to_startup_repository(self):
        repo = self.cwd / "repo"
        subprocess.run(["git", "init", "-q", str(repo)], check=True, capture_output=True, timeout=10)
        subdir = repo / "nested"
        subdir.mkdir()
        plan = repo / "plans" / "sample" / "flow.json"
        plan.parent.mkdir(parents=True)
        plan.write_text("{}", encoding="utf-8")
        async with self.client("--repo", str(subdir)) as client:
            for operation in ("progress", "replay", "consultations"):
                with self.subTest(operation=operation):
                    expected = await self.cli_result(operation, "sample", cwd=subdir)
                    if operation == "progress":
                        self.assertIn("flow definition exists", expected["reason"])
                    await self.assert_tool(client, operation, {"feature": "sample"}, expected)
                    expected = await self.cli_result(operation, "../sample", cwd=subdir, return_code=2)
                    await self.assert_tool(client, operation, {"feature": "../sample"}, expected, error=True)
