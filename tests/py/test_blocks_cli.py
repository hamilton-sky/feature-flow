"""Exercise the read-only Blocks commands through the public module entry point."""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "feature_flow" / "plan" / "block_data" / "v1" / "examples" / "export.flow.json"
requires_validator = unittest.skipUnless(importlib.util.find_spec("jsonschema"), "install the blocks extra")


class BlocksCliTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="flow-blocks-cli-")
        self.addCleanup(scratch.cleanup)
        self.cwd = Path(scratch.name)

    def run_cli(self, *args, stdin=b"", interpreter=(), pythonpath=(ROOT,)):
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, pythonpath)), PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run(
            [sys.executable, *interpreter, "-m", "feature_flow", *args],
            cwd=self.cwd, env=env, input=stdin, capture_output=True, timeout=20,
        )

    def output(self, run, code=0):
        self.assertEqual(run.returncode, code, run.stderr)
        self.assertEqual(run.stderr, b"")
        return json.loads(run.stdout)

    def error(self, run, code):
        self.assertEqual(run.returncode, 2, run.stderr)
        self.assertEqual(run.stdout, b"")
        error = json.loads(run.stderr)["error"]
        self.assertEqual(error["code"], code)
        self.assertTrue(error["message"])
        return error["message"]

    def test_base_help_and_usage_errors(self):
        help_run = self.run_cli("--help", interpreter=("-S",))
        self.assertEqual(help_run.returncode, 0, help_run.stderr)
        self.assertIn(b"feature-flow blocks list", help_run.stdout)
        help_run = self.run_cli("blocks", "--help", interpreter=("-S",))
        self.assertEqual(help_run.returncode, 0, help_run.stderr)
        for action in (b"list", b"get", b"validate", b"explain", b"mode"):
            self.assertIn(action, help_run.stdout)
        help_run = self.run_cli("blocks", "validate", "--help", interpreter=("-S",))
        self.assertEqual(help_run.returncode, 0, help_run.stderr)
        self.assertIn(b"standard input", help_run.stdout)
        self.error(self.run_cli("blocks"), "usage")
        self.error(self.run_cli("blocks", "run"), "usage")
        self.error(self.run_cli("blocks", "validate"), "usage")
        self.error(self.run_cli("blocks", "list", "extra"), "usage")

    def test_catalog_and_mode_work_without_validator(self):
        result = self.output(self.run_cli("blocks", "list", interpreter=("-S",)))
        self.assertEqual(len(result["blocks"]), 12)
        self.assertIn("run_check", {block["type"] for block in result["blocks"]})
        result = self.output(self.run_cli("blocks", "get", "run_check", interpreter=("-S",)))
        self.assertEqual(result["scaffold"]["type"], "run_check")
        self.assertEqual(set(result), {"input_schema", "result_schema", "scaffold", "description"})
        self.error(self.run_cli("blocks", "get", "unknown"), "unknown_block")
        for mode in ("fix", "small", "feature", "careful", "explore"):
            with self.subTest(mode=mode):
                flow = self.output(self.run_cli("blocks", "mode", mode, interpreter=("-S",)))
                self.assertEqual(flow["flow"], mode)
                self.assertEqual(flow["version"], 1)
                self.assertTrue(flow["steps"])
        self.error(self.run_cli("blocks", "mode", "unknown"), "unknown_mode")

    def test_bad_input_and_missing_validator_have_json_errors(self):
        self.error(self.run_cli("blocks", "validate", "missing.json"), "read_error")
        self.error(self.run_cli("blocks", "validate", "-", stdin=b"{ invalid"), "invalid_json")
        self.error(self.run_cli("blocks", "explain", "-", stdin=b"NaN"), "invalid_json")
        fixture = self.cwd / "invalid.json"
        fixture.write_bytes(b'{"flow": "\xff"}')
        self.error(self.run_cli("blocks", "explain", str(fixture)), "invalid_json")
        message = self.error(
            self.run_cli("blocks", "validate", "-", stdin=EXAMPLE.read_bytes(), interpreter=("-S",)),
            "validator_unavailable",
        )
        self.assertIn("feature-flow-cli[blocks]", message)

    @requires_validator
    def test_validate_file_and_explain_stdin(self):
        filename = self.cwd / "example flow.json"
        fixture = EXAMPLE.read_bytes()
        filename.write_bytes(fixture)
        result = self.output(self.run_cli("blocks", "validate", filename.name))
        self.assertTrue(result["valid"])
        self.assertEqual(result["issues"], [])
        result = self.output(self.run_cli("blocks", "explain", "-", stdin=fixture))
        self.assertEqual(
            next(step for step in result["steps"] if step["id"] == "verify"),
            {
                "id": "verify", "type": "run_check", "owner": "tickets", "needs": ["build"],
                "reason": "An existing consumer reads the old format.",
            },
        )

    @requires_validator
    def test_mode_output_is_composable_flow_json(self):
        mode = self.run_cli("blocks", "mode", "fix")
        self.assertEqual(mode.returncode, 0, mode.stderr)
        self.assertTrue(self.output(self.run_cli("blocks", "validate", "-", stdin=mode.stdout))["valid"])

    @requires_validator
    def test_invalid_document_returns_the_validation_envelope(self):
        for action in ("validate", "explain"):
            with self.subTest(action=action):
                result = self.output(self.run_cli("blocks", action, "-", stdin=b"{}"), code=1)
                self.assertEqual(set(result), {"valid", "issues", "checks"})
                self.assertFalse(result["valid"])
                self.assertTrue(result["issues"])
        result = self.output(self.run_cli("blocks", "validate", "-", stdin=b"[]"), code=1)
        self.assertFalse(result["valid"])

    @requires_validator
    def test_inspection_does_not_execute_commands_or_write_files(self):
        audit = self.cwd / "sitecustomize.py"
        audit.write_text(
            "import os, sys\n"
            "def check(event, args):\n"
            "    if event in ('subprocess.Popen', 'os.system', 'os.posix_spawn', 'socket.connect'):\n"
            "        raise AssertionError(event)\n"
            "    if event == 'open' and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT):\n"
            "        raise AssertionError(args)\n"
            "sys.addaudithook(check)\n",
            encoding="utf-8",
        )
        doc = {
            "flow": "audit", "version": 1,
            "steps": [{
                "id": "sample", "type": "command", "version": 1,
                "inputs": {"shell": "echo ran > executed", "timeout_seconds": 1},
                "reason": "Show a command step.",
            }],
        }
        cases = (
            ("list",), ("get", "command"), ("mode", "fix"), ("validate", "-"), ("explain", "-"),
        )
        for args in cases:
            with self.subTest(args=args):
                self.output(self.run_cli(
                    "blocks", *args, stdin=json.dumps(doc).encode(), pythonpath=(self.cwd, ROOT),
                ))
        self.assertEqual(list(self.cwd.iterdir()), [audit])


if __name__ == "__main__":
    unittest.main()
