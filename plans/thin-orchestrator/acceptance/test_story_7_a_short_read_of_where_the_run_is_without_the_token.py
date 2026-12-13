"""Story 7: the read-only `drive_status` tool on `feature-flow blocks mcp`."""

import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import mcp_support
from fixture import ROOT

TOKEN = "tok-9f3c1d2e7a5b4c60"
PROGRESS_LINES = [
    "2026-12-13T10:00:00Z PROGRESS f ticket 01 build 0 min",
    "2026-12-13T10:03:00Z PROGRESS f ticket 01 build 3 min",
]
WAKE_LINE = "2026-12-13T10:04:10Z WAKE ask-user: 01-a asks you: which way should the cache go?"
HANDOFF = """# Handoff: f

Updated: 2026-12-13T10:04:10Z

## Resume

FLOW_TRUST=0123456789abcdef.0123456789abcdef FLOW_SESSION=%s feature-flow drive f

## Last wake

WAKE ask-user: 01-a asks you: which way should the cache go?
STOP 01-a asks you: which way should the cache go?

## Flow edits

none

## Where the run stands

01  open      READY               A
02  open      -      after 01     B

## Open follow-ups

none
""" % TOKEN


def tree(root):
    """Every file under root with its bytes' digest: a state folder compared before and after a call."""
    found = {}
    for base, folders, files in os.walk(str(root)):
        folders[:] = [f for f in folders if f != ".git"]
        for name in files:
            path = Path(base) / name
            found[str(path.relative_to(root))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return found


@unittest.skipUnless(mcp_support.HAS_MCP, "install the mcp extra")
class DriveStatus(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="drive-status-")
        self.addCleanup(scratch.cleanup)
        self.repo = Path(scratch.name)
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True, timeout=30)
        self.state = self.repo / ".feature-flow" / "state"
        self.state.mkdir(parents=True)

    def write_run(self):
        (self.state / "progress-f.log").write_text("\n".join(PROGRESS_LINES + [WAKE_LINE]) + "\n", encoding="utf-8")
        (self.state / "handoff-f.md").write_text(HANDOFF, encoding="utf-8")

    def status(self, feature="f", *options):
        return mcp_support.call(self.repo, "drive_status", {"feature": feature}, *options)

    # - [ ] `feature-flow blocks mcp` (with or without `--write`) lists a tool named `drive_status`, with input
    #   `{"feature": <string>}` (required, no other property), an output schema, and `readOnlyHint` true.
    def test_the_tool_is_listed_with_and_without_write_as_a_read_only_tool(self):
        for options in ((), ("--write",)):
            with self.subTest(options=options):
                tools = mcp_support.list_tools(self.repo, *options)
                self.assertIn("drive_status", sorted(tools))
                tool = tools["drive_status"]
                self.assertEqual(list(tool.inputSchema["properties"]), ["feature"])
                self.assertEqual(tool.inputSchema["properties"]["feature"]["type"], "string")
                self.assertEqual(tool.inputSchema["required"], ["feature"])
                self.assertFalse(tool.inputSchema.get("additionalProperties", True))
                self.assertIsNotNone(tool.outputSchema)
                self.assertTrue(tool.annotations.readOnlyHint)

    # - [ ] For a feature whose progress log holds two `PROGRESS` lines and then a `WAKE ask-user: ...` line, and
    #   whose handoff file is in the shape of Interfaces, `drive_status` returns the last `PROGRESS` line as the
    #   last item of `progress`, that `WAKE` line as `wake`, and the handoff file's `Updated:` time and last
    #   wake under `handoff`.
    def test_the_latest_progress_line_the_wake_and_the_handoff_are_returned(self):
        self.write_run()
        result = self.status()
        self.assertFalse(result.isError, result.content)
        data = result.structuredContent
        self.assertEqual(data["feature"], "f")
        self.assertEqual(len(data["progress"]), 2)
        self.assertIn(PROGRESS_LINES[-1], json.dumps(data["progress"][-1]))
        self.assertIn(PROGRESS_LINES[0], json.dumps(data["progress"][0]))
        self.assertIn(WAKE_LINE.split(" ", 1)[1], json.dumps(data["wake"]))
        self.assertEqual(data["handoff"]["updated"], "2026-12-13T10:04:10Z")
        self.assertIn("WAKE ask-user: 01-a asks you", data["handoff"]["last_wake"])
        self.assertEqual(data["handoff"]["flow_edits"].strip(), "none")
        self.assertIn("READY", data["handoff"]["stands"])
        self.assertEqual(data["handoff"]["followups"].strip(), "none")

    def test_only_the_last_five_progress_lines_come_back_oldest_first(self):
        lines = ["2026-12-13T10:%02d:00Z PROGRESS f ticket 01 build %d min" % (m, m) for m in range(8)]
        (self.state / "progress-f.log").write_text("\n".join(lines) + "\n", encoding="utf-8")
        result = self.status()
        self.assertFalse(result.isError, result.content)
        data = result.structuredContent
        self.assertEqual(len(data["progress"]), 5)
        for item, line in zip(data["progress"], lines[3:]):
            self.assertIn(line, json.dumps(item))
        self.assertIsNone(data["wake"])

    # - [ ] The session token on the handoff file's `## Resume` line appears nowhere in the tool's result,
    #   structured or text, and neither does a `FLOW_SESSION=` assignment.
    def test_the_session_token_never_appears_in_the_result(self):
        self.write_run()
        (self.state / "handoff-f.md").write_text(
            HANDOFF.replace("none\n\n## Where", "edited by hand, token %s again\n\n## Where" % TOKEN, 1), encoding="utf-8")
        for options in ((), ("--write",)):
            result = self.status("f", *options)
            self.assertFalse(result.isError, result.content)
            self.assertIn("handoff", result.structuredContent)
            self.assertIsNotNone(result.structuredContent["handoff"])
            text = mcp_support.result_text(result)
            self.assertNotIn(TOKEN, text)
            self.assertNotIn("FLOW_SESSION=", text)
            self.assertNotIn("feature-flow drive f", text)  # the Resume section itself is never returned
            self.assertIn("<session>", text)  # the token elsewhere is masked

    # - [ ] For a feature with no progress log and no handoff file, `drive_status` returns `progress` `[]`,
    #   `wake` `null` and `handoff` `null`, not an error.
    def test_a_feature_that_never_ran_drive_returns_empty_progress_and_null_wake_and_handoff(self):
        result = self.status("never-ran")
        self.assertFalse(result.isError, result.content)
        data = result.structuredContent
        self.assertEqual(data["progress"], [])
        self.assertIsNone(data["wake"])
        self.assertIsNone(data["handoff"])

    # - [ ] A feature name that is not a plain folder name (`../x`, `a/b`) is an error result with the code
    #   `invalid_feature`; no file outside `.feature-flow/state/` is read.
    def test_a_feature_name_that_is_not_plain_is_an_invalid_feature_error(self):
        (self.repo / ".feature-flow" / "progress-x.log").write_text("2026-12-13T10:00:00Z WAKE done: x\n", encoding="utf-8")
        for name in ("../x", "a/b"):
            with self.subTest(name=name):
                result = self.status(name)
                self.assertTrue(result.isError, result.content)
                self.assertEqual(result.structuredContent["error"]["code"], "invalid_feature")

    # - [ ] Calling it writes no file and makes no conductor call: the state folder and the plan are byte for
    #   byte the same after the call.
    def test_calling_it_changes_nothing_on_disk(self):
        self.write_run()
        plan = self.repo / "plans" / "f"
        plan.mkdir(parents=True)
        (plan / "spec.md").write_text("# Spec\n", encoding="utf-8")
        before = tree(self.repo)
        result = self.status()
        self.assertFalse(result.isError, result.content)
        self.assertIsNotNone(result.structuredContent["handoff"])
        self.assertEqual(tree(self.repo), before)


if __name__ == "__main__":
    unittest.main()
