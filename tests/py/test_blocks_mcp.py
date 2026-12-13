"""Use the MCP SDK client to exercise the public block server over stdio."""

import asyncio
import hashlib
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
            "list": [], "profiles": ["feature"], "get": ["type"], "mode": ["mode"],
            "validate": ["flow"], "explain": ["flow"],
            "progress": ["feature"], "replay": ["feature"], "consultations": ["feature"],
            "book": [], "page": ["page"],
        }
        bare = {"drive_status": ["feature"]}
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
            self.assertEqual(set(tools), {f"blocks_{name}" for name in fields} | set(bare))
            for name, arguments in {**fields, **bare}.items():
                tool = tools[name if name in bare else f"blocks_{name}"]
                schema = tool.inputSchema
                Draft202012Validator.check_schema(schema)
                self.assertEqual(schema["type"], "object")
                self.assertFalse(schema["additionalProperties"])
                versioned = ["version"] if name in ("list", "get", "mode", "book", "page") else []
                self.assertEqual(list(schema["properties"]), arguments + versioned)
                self.assertEqual(schema["required"], [] if name == "profiles" else arguments)
                if name in bare:
                    self.assertEqual(list(schema["properties"]), ["feature"])
                output_schema = tool.outputSchema
                self.assertIsNotNone(output_schema)
                Draft202012Validator.check_schema(output_schema)
                self.assertEqual(output_schema["type"], "object")
                self.assertFalse(Draft202012Validator(output_schema).is_valid({}))
                self.assertTrue(tool.annotations.readOnlyHint)
                self.assertFalse(tool.annotations.openWorldHint)
            await self.assert_tool(client, "profiles", {}, await self.cli_result("profiles"))
            await self.assert_tool(client, "list", {}, await self.cli_result("list"))
            await self.assert_tool(client, "get", {"type": "run_check"}, await self.cli_result("get", "run_check"))
            await self.assert_tool(client, "mode", {"mode": "fix"}, template)
            for operation, flow in (("validate", template), ("explain", command_flow)):
                await self.assert_tool(client, operation, {"flow": flow}, await self.cli_result(
                    operation, "-", stdin=json.dumps(flow).encode(),
                ))
        self.assertEqual(list(self.cwd.iterdir()), [])

    async def test_drive_status_over_stdio_matches_the_direct_call(self):
        from feature_flow.commands import block_api

        subprocess.run(["git", "init", "-q", str(self.cwd)], check=True, capture_output=True, timeout=10)
        state = self.cwd / ".feature-flow" / "state"
        state.mkdir(parents=True)
        (state / "progress-f.log").write_text("2026-12-13T10:00:00Z WAKE done: x\n", encoding="utf-8")
        expected = block_api.drive_status(self.cwd.resolve(), "f")
        for options in ((), ("--write",)):
            async with self.client(*options) as client:
                result = await client.call_tool("drive_status", {"feature": "f"})
                self.assertFalse(result.isError, result.content)
                self.assertEqual(result.structuredContent, expected)
                self.assertEqual(json.loads(result.content[0].text), expected)
                bad = await client.call_tool("drive_status", {"feature": "../x"})
                self.assertTrue(bad.isError)
                self.assertEqual(bad.structuredContent["error"]["code"], "invalid_feature")

    async def test_write_flag_adds_the_diff_pending_and_write_tools(self):
        from jsonschema import Draft202012Validator

        added = {
            "diff": ["flow"], "pending": ["feature"], "save_draft": ["feature", "flow"],
            "propose": ["feature", "proposal", "session", "trust"],
            "decide": ["feature", "step", "role", "pick", "reason", "session", "trust", "lane"],
        }
        async with self.client() as client:
            plain = {tool.name for tool in (await client.list_tools()).tools}
        async with self.client("--write") as client:
            tools = {tool.name: tool for tool in (await client.list_tools()).tools}
        self.assertEqual(set(tools) - plain, {f"blocks_{name}" for name in added})
        self.assertIn("drive_status", plain)
        self.assertIn("drive_status", tools)
        self.assertTrue(tools["drive_status"].annotations.readOnlyHint)
        for name, arguments in added.items():
            tool = tools[f"blocks_{name}"]
            Draft202012Validator.check_schema(tool.inputSchema)
            Draft202012Validator.check_schema(tool.outputSchema)
            self.assertEqual(list(tool.inputSchema["properties"]), arguments)
            self.assertEqual(tool.inputSchema["required"], [a for a in arguments if a != "lane"])
            self.assertFalse(tool.inputSchema["additionalProperties"])
            self.assertEqual(tool.annotations.readOnlyHint, name in ("diff", "pending"))
            self.assertFalse(tool.annotations.openWorldHint)

    async def test_structured_errors_match_cli(self):
        from jsonschema import Draft202012Validator

        async with self.client() as client:
            tools = {tool.name: tool for tool in (await client.list_tools()).tools}
            for operation, key in (("get", "type"), ("mode", "mode")):
                expected = await self.cli_result(operation, "unknown", return_code=2)
                output_schema = tools[f"blocks_{operation}"].outputSchema
                self.assertFalse(Draft202012Validator(output_schema).is_valid(expected))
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


            # Add a verified state with an attempt, an approved repair, and a consultation.
            # The same running server must validate the populated result shapes.
            def digest(data):
                return hashlib.sha256(data).hexdigest()

            initial, repaired = "a" * 40, "b" * 40
            checkout = {
                "head": repaired, "checkout": str(repo), "command_digest": digest(b"check compat"),
            }
            proof = {
                **checkout, "exit_code": 0, "timed_out": False, "output": "ok",
                "output_truncated": False, "worktree_changed": False, "output_digest": digest(b"ok"),
            }
            attempt = {
                **checkout, "sequence": 2, "plan_revision": repaired, "status": "passed", "evidence": proof,
            }
            check = {
                "id": "compat", "check_id": "compat", "reason": "Existing readers still work.", "boundary": "ticket",
                "ticket": "01", "added_in": repaired, "status": "passed", "evidence": proof, "attempts": [attempt],
            }
            repair = {
                "sequence": 1, "old_revision": initial, "new_revision": repaired,
                "reason": "Add compatibility verification.", "added": ["compat"],
            }
            progress = {
                "version": 1, "mode": "fix", "path": "plans/sample", "initial_revision": initial,
                "plan_revision": repaired, "flow_digest": digest(b"flow"), "commands_digest": digest(b"commands"),
                "spec_digest": None, "checks": [check], "revisions": [repair], "next_action": "Continue.",
            }
            consultation = {
                "id": 1, "ticket": "01", "lane": 0, "from": "build", "role": "architect",
                "question": "Keep the old format?", "status": "advised", "checkout": str(repo),
                "answer": "Keep the old format.", "why": "Existing readers use it.",
            }
            state = f"block_run={json.dumps(progress)}\nconsultations={json.dumps([consultation])}\n".encode()
            path = repo / ".feature-flow" / "state" / "flow-sample.state"
            path.parent.mkdir(parents=True)
            path.write_bytes(state)
            path.with_suffix(".trust").write_text(
                json.dumps({path.relative_to(repo).as_posix(): digest(state)}), encoding="utf-8",
            )
            for operation, result_key in (("progress", "checks"), ("replay", "events"), ("consultations", "entries")):
                with self.subTest(operation=operation, status="available"):
                    expected = await self.cli_result(operation, "sample", cwd=subdir)
                    self.assertEqual(expected["status"], "available", expected)
                    self.assertTrue(expected[result_key])
                    await self.assert_tool(client, operation, {"feature": "sample"}, expected)
