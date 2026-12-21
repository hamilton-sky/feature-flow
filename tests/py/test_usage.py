"""Token use the run records itself (drive's agents, `retro --usage`), and eval reading it when no Claude Code
transcript can be found."""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import helpers

sys.path.insert(0, str(helpers.ROOT))
from skywrights.commands import evaluate, launch
from skywrights.commands import log_summary
from skywrights.infra import state, usage

LOG = """2026-10-23T10:00:00Z,-,START
2026-10-23T10:00:10Z,01,BUILD
2026-10-23T10:04:00Z,01,VERDICT-PASS
2026-10-23T10:05:00Z,02,BUILD
2026-10-23T10:09:00Z,-,HANDOFF
"""


class Counts(unittest.TestCase):
    def test_claude_usage_becomes_our_counts_with_a_total(self):
        got = usage.counts({"input_tokens": 3, "output_tokens": 4, "cache_read_input_tokens": 100,
                            "cache_creation_input_tokens": 10})
        self.assertEqual(got, {"input": 3, "output": 4, "cache_read": 100, "cache_write": 10, "total": 117})
        self.assertEqual(usage.counts({"total_tokens": 50}), {"total": 50})
        self.assertEqual(usage.counts({"input_tokens": "x", "output_tokens": -1}), {"total": 0})

    def test_the_claude_launcher_reads_usage_from_its_json_result(self):
        out = json.dumps({"result": "done", "usage": {"input_tokens": 5, "output_tokens": 6},
                          "modelUsage": {"claude-sonnet": {}}})
        done = subprocess.CompletedProcess([], 0, out, "")
        self.assertEqual(launch.Claude().usage(done), ("claude-sonnet", {"input": 5, "output": 6, "total": 11}))
        self.assertIsNone(launch.Claude().usage(subprocess.CompletedProcess([], 0, "plain text", "")))
        self.assertIsNone(launch.Fake("x").usage(done))


class Records(unittest.TestCase):
    def setUp(self):
        self.top = Path(tempfile.mkdtemp())

    def test_record_read_and_skip_empty(self):
        usage.record(self.top, "f", "builder", "sonnet", {"input": 1, "total": 1}, "drive")
        usage.record(self.top, "f", "reviewer", "", {"total": 0}, "drive")  # nothing used: not written
        items = usage.read(self.top, "f")
        self.assertEqual([(i["role"], i["model"], i["total"], i["source"]) for i in items],
                         [("builder", "sonnet", 1, "drive")])
        self.assertTrue((self.top / ".skywrights" / "state" / ".gitignore").is_file())
        self.assertEqual(usage.read(self.top, "other"), [])

    def test_the_usage_command(self):
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(usage.main(["f", "builder", "12345", "sonnet"], self.top), 0)
        self.assertEqual(out.getvalue().strip(), "OK f builder 12345")
        self.assertEqual(usage.read(self.top, "f")[0]["source"], "usage")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(usage.main(["f", "builder", "many"], self.top), 2)
            self.assertEqual(usage.main(["-f", "builder", "1"], self.top), 2)

    def test_the_usage_command_reads_it_back(self):
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(usage.main(["f"], self.top), 0)
        self.assertIn("no recorded usage for f yet", out.getvalue())
        usage.record(self.top, "f", "ticket-builder", "sonnet", {"output": 9, "total": 300}, "drive", ticket="01")
        usage.record(self.top, "f", "ticket-reviewer", "sonnet", {"total": 100}, "drive", ticket="-")
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(usage.main(["f"], self.top), 0)
        text = out.getvalue()
        self.assertIn("usage for f: 2 agent(s), 400 tokens", text)
        self.assertIn("  role ticket-builder: 300 tokens, 9 output", text)
        self.assertIn("  model sonnet: 400 tokens", text)
        self.assertIn("  ticket 01: 300 tokens", text)
        self.assertNotIn("ticket", usage.read(self.top, "f")[1])

    def test_a_named_ticket_wins_over_the_time_split(self):
        rows = log_summary.timed(LOG)
        items = [{"time": "2026-10-23T10:06:00Z", "role": "builder", "model": "sonnet", "total": 5, "ticket": "01"}]
        self.assertEqual(usage.summary(items, rows, evaluate.parse_iso)["by_ticket"], {"01": {"total": 5}})

    def test_the_summary_splits_by_model_role_and_ticket(self):
        rows = log_summary.timed(LOG)
        items = [{"time": "2026-10-23T10:01:00Z", "role": "builder", "model": "sonnet", "total": 100, "output": 7},
                 {"time": "2026-10-23T10:06:00Z", "role": "reviewer", "model": "sonnet", "total": 40},
                 {"time": "2026-10-23T10:07:00Z", "role": "builder", "model": "opus", "total": 10}]
        got = usage.summary(items, rows, evaluate.parse_iso)
        self.assertEqual(got["total"], {"total": 150, "output": 7})
        self.assertEqual(got["agents"], 3)
        self.assertEqual(got["by_role"]["builder"]["total"], 110)
        self.assertEqual(got["by_model"]["sonnet"]["total"], 140)
        self.assertEqual({k: v["total"] for k, v in got["by_ticket"].items()}, {"01": 100, "02": 50})
        self.assertIsNone(usage.summary([], rows, evaluate.parse_iso))


class EvalFallback(unittest.TestCase):
    def setUp(self):
        self.repo = helpers.Repo(local=False)
        self.cwd = os.getcwd()
        os.chdir(str(self.repo.dir))
        self.home = tempfile.TemporaryDirectory()  # no transcripts at all
        folder = state.state_dir(self.repo.dir)
        (folder / "flow-f.log").write_text(LOG, encoding="utf-8")

    def tearDown(self):
        os.chdir(self.cwd)
        self.home.cleanup()
        self.repo.close()

    def run_eval(self):
        out, err = io.StringIO(), io.StringIO()
        code = evaluate.main(["f", "--claude-home", self.home.name], out, err)
        self.assertEqual(code, 0, err.getvalue())
        return out.getvalue(), json.loads((self.repo.dir / "plans" / "f" / "eval.json").read_text(encoding="utf-8"))

    def test_no_transcript_and_no_record_says_how_to_get_one(self):
        out, record = self.run_eval()
        self.assertIsNone(record["tokens"])
        self.assertIn("skywrights retro <feature> --usage", out)

    def test_recorded_usage_fills_the_tokens(self):
        usage.record(self.repo.dir, "f", "builder", "sonnet", {"total": 900}, "usage")
        out, record = self.run_eval()
        self.assertEqual(record["tokens"]["total"]["total"], 900)
        self.assertEqual(record["tokens"]["source"], "recorded usage (usage)")
        self.assertIn("tokens: 900 in all (builder 900) from 1 agent(s)", out)

    def test_recorded_usage_wins_over_transcripts_which_hold_the_driver(self):
        usage.record(self.repo.dir, "f", "builder", "sonnet", {"total": 900}, "drive")
        seen = {"source": "claude-code transcripts", "files": 2, "by_model": {"opus": {"cache_read": 5000}},
                "total": {"input": 1, "output": 2, "cache_read": 5000, "cache_write": 3}, "by_ticket": {}}
        got = usage.flow_tokens(seen, usage.summary(usage.read(self.repo.dir, "f"), [], evaluate.parse_iso))
        self.assertEqual(got["total"]["total"], 900)
        self.assertEqual(got["with_driver"]["total"]["cache_read"], 5000)
        self.assertIs(usage.flow_tokens(seen, None), seen)
        self.assertIsNone(usage.flow_tokens(None, None))
        self.assertIn("  tokens with the driving session: 1 input, 2 output, 5000 cache read", "\n".join(usage.eval_lines(got)))


if __name__ == "__main__":
    unittest.main()
