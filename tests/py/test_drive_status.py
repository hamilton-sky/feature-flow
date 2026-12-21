"""Ticket 03 of thin-orchestrator: block_api.drive_status reads the progress log and the handoff file, never the token."""

import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

import helpers

sys.path.insert(0, str(helpers.ROOT))
from skywrights.commands import block_api

assert helpers.ROOT.is_dir()
TOKEN = "tok-9f3c1d2e7a5b4c60"
PROGRESS = ["2026-12-13T10:00:00Z PROGRESS f ticket 01 build 0 min", "2026-12-13T10:03:00Z PROGRESS f ticket 01 build 3 min"]
WAKE = "2026-12-13T10:04:10Z WAKE ask-user: 01-a asks you: which way?"
HANDOFF = """# Handoff: f

Updated: 2026-12-13T10:04:10Z

## Resume

SKYWRIGHTS_INTERNAL='{"trust": "0123456789abcdef.0123456789abcdef", "session": "%s"}' skywrights drive f

## Last wake

WAKE ask-user: 01-a asks you: which way?
STOP 01-a asks you: which way?

## Flow edits

edited by hand, token %s again

## Where the run stands

01  open  READY  A
02  open  -      B

## Open follow-ups

none
""" % (TOKEN, TOKEN)


def digest(root):
    found = {}
    for base, _, files in os.walk(str(root)):
        for name in files:
            path = Path(base) / name
            found[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
    return found


class DriveStatus(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.top = Path(scratch.name)
        self.state = self.top / ".skywrights" / "state"
        self.state.mkdir(parents=True)

    def write(self):
        (self.state / "progress-f.log").write_text("\n".join(PROGRESS + [WAKE]) + "\n", encoding="utf-8")
        (self.state / "handoff-f.md").write_text(HANDOFF, encoding="utf-8")

    def test_the_latest_lines_and_the_handoff_come_back_without_the_token(self):
        self.write()
        result = block_api.drive_status(self.top, "f")
        self.assertEqual(result["feature"], "f")
        self.assertEqual(result["progress"], PROGRESS)
        self.assertEqual(result["wake"], WAKE)
        handoff = result["handoff"]
        self.assertEqual(handoff["updated"], "2026-12-13T10:04:10Z")
        self.assertIn("WAKE ask-user: 01-a asks you", handoff["last_wake"])
        self.assertEqual(handoff["flow_edits"], "edited by hand, token <session> again")
        self.assertIn("READY", handoff["stands"])
        self.assertEqual(handoff["followups"], "none")
        text = json.dumps(result)
        self.assertNotIn(TOKEN, text)
        self.assertNotIn("session=", text)
        self.assertNotIn("skywrights drive f", text)

    def test_only_the_last_five_progress_lines_come_back(self):
        lines = ["2026-12-13T10:0%d:00Z PROGRESS f ticket 01 build %d min" % (m, m) for m in range(8)]
        (self.state / "progress-f.log").write_text("\n".join(lines) + "\n", encoding="utf-8")
        result = block_api.drive_status(self.top, "f")
        self.assertEqual(result["progress"], lines[3:])
        self.assertIsNone(result["wake"])
        self.assertIsNone(result["handoff"])

    def test_a_token_in_the_log_is_masked(self):
        (self.state / "progress-f.log").write_text("x WAKE stop: session=%s leaked\n" % TOKEN, encoding="utf-8")
        (self.state / "handoff-f.md").write_text(HANDOFF, encoding="utf-8")
        self.assertNotIn(TOKEN, json.dumps(block_api.drive_status(self.top, "f")))

    def test_only_the_tail_of_a_big_log_is_read(self):
        filler = "2026-12-13T09:00:00Z PROGRESS f ticket 01 build 0 min\n" * 5000
        (self.state / "progress-f.log").write_text(filler + WAKE + "\n", encoding="utf-8")
        result = block_api.drive_status(self.top, "f")
        self.assertEqual(result["wake"], WAKE)
        self.assertEqual(len(result["progress"]), 5)

    def test_no_files_give_empty_results(self):
        self.assertEqual(block_api.drive_status(self.top, "f"),
                         {"feature": "f", "progress": [], "wake": None, "handoff": None})

    def test_a_feature_that_is_not_plain_is_invalid(self):
        for name in ("../x", "a/b", ""):
            with self.assertRaises(block_api.BlockCommandError) as caught:
                block_api.drive_status(self.top, name)
            self.assertEqual(caught.exception.code, "invalid_feature")

    def test_no_project_is_not_a_git_repo(self):
        with self.assertRaises(block_api.BlockCommandError) as caught:
            block_api.drive_status(None, "f")
        self.assertEqual(caught.exception.code, "not_git_repo")

    def test_a_symlinked_log_or_handoff_is_treated_as_missing(self):
        self.write()
        outside = self.top / "outside"
        outside.mkdir()
        for name in ("progress-f.log", "handoff-f.md"):
            real = outside / name
            (self.state / name).replace(real)
            (self.state / name).symlink_to(real)
        self.assertEqual(block_api.drive_status(self.top, "f"),
                         {"feature": "f", "progress": [], "wake": None, "handoff": None})

    def test_the_call_changes_nothing(self):
        self.write()
        before = digest(self.top)
        block_api.drive_status(self.top, "f")
        self.assertEqual(digest(self.top), before)


if __name__ == "__main__":
    unittest.main()
