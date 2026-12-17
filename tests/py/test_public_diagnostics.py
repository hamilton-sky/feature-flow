"""Synthetic credentials must stay out of tracked and published diagnostics."""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from helpers import ROOT
import sys

sys.path.insert(0, str(ROOT))
from feature_flow.commands import drive_result
from feature_flow.commands.drive import Wake
from feature_flow.conductor.policy import engineering
from feature_flow.conductor.workspace import Workspace
from feature_flow.plan import tickets

MESSAGE = """file.py failed Authorization: Bearer synthetic-bearer_123
password="synthetic password tail" 'api_key': 'synthetic quoted value'
{"token": "synthetic token"} ghp_synthetic123 github_pat_synthetic_xyz"""


class PublicDiagnostics(unittest.TestCase):
    def safe(self, value):
        self.assertIn("file.py failed", value)
        for word in ("synthetic", "tail", "quoted value"):
            self.assertNotIn(word, value)

    def test_result_and_engineering_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = drive_result.record(tmp, "f", {}, Wake("stop", MESSAGE, MESSAGE), 12, "now")
        self.safe(json.dumps(result))
        row = {"action": "inform", "reason": "issue", "summary": " ".join(MESSAGE.splitlines())}
        self.safe(engineering._validate(row, "planning")["summary"])

    def test_tracked_prose_excludes_home_directories_and_terminal_controls(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ticket.md"
            output = "\x1b[31mfile.py failed\x1b[0m /Users/private-name/repo/src\n"
            output += r"C:\Users\private-name\repo\file.py /home/private-name/repo"
            tickets.append_findings(path, 1, "checkpoint", output)
            text = path.read_text(encoding="utf-8")
            self.assertIn("~/repo/src", text)
            self.assertNotIn("private-name", text)
            self.assertNotIn("\x1b", text)

    def test_review_findings_and_followups(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            tickets.append_findings(path / "ticket.md", 1, "review", MESSAGE)
            self.safe((path / "ticket.md").read_text(encoding="utf-8"))
            ws = SimpleNamespace(at=lambda p: p, plan=path, feature="f", folder=tmp)
            with patch("feature_flow.conductor.workspace.git.commit_file", return_value=True):
                Workspace.write_followups(ws, "review", [MESSAGE], "follow-ups")
            self.safe((path / "followups.md").read_text(encoding="utf-8"))
