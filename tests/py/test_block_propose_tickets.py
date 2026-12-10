"""`blocks propose` with `tickets`: a new ticket is a scope change that waits for the user's yes."""

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, Repo, ticket_text

sys.path.insert(0, str(ROOT))

from feature_flow.infra.block_evidence import read_progress
from feature_flow.plan.block_modes import mode_flow

FLOW = "plans/f/flow.json"
NEW = "03-add-rate-limit.md"
NEW_PATH = "plans/f/tasks/" + NEW
CHECK = "\n```check\n$ true\nprints OK\n```\n"


def ticket(title, blocked, extra=""):
    """A new ticket's text: a header with a Level line, a Done when section and a check block."""
    return ("# %s\n\nType: task\nStatus: open\nBlocked by: %s\nTest first: no\nLevel: 2\n%s\n\nbody\n\n"
            "## Done when\n\n- x\n%s\n## Answer\n" % (title, blocked, extra, CHECK))


@unittest.skipUnless(importlib.util.find_spec("jsonschema"), "requires the optional blocks extra")
class BlockProposeTickets(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(tickets=(("01-a", "A", "—"), ("02-b", "B", "01")))
        self.addCleanup(self.repo.close)
        self.token = None
        self.trust = "new"
        self.environment = {}
        self.homes = {}
        for name in ("CLAUDE_HOME", "AGENTS_HOME", "FEATURE_FLOW_HOME", "PROPOSALS"):
            directory = tempfile.TemporaryDirectory()
            self.addCleanup(directory.cleanup)
            self.homes[name] = directory.name
        self.proposals = Path(self.homes.pop("PROPOSALS"))
        shutil.copy(ROOT / "scripts" / "flow-trust.py", self.repo.path("scripts"))
        self.repo.path("plans/f/commands.md").write_text("# Commands\n\nMode: fix\nTest: `true`\n", encoding="utf-8")
        for name, title, blocked in (("01-a", "A", "—"), ("02-b", "B", "01")):
            text = ticket_text(title, "open", blocked).replace("## Answer", CHECK + "\n## Answer")
            self.repo.path("plans/f/tasks/%s.md" % name).write_text(text, encoding="utf-8")
        self.repo.commit("approve the commands and the checks")

    def env(self):
        env = {key: value for key, value in os.environ.items() if not key.startswith("FLOW_")}
        env.update(self.homes, FLOW_TRUST=self.trust)
        env.update(self.environment)
        if self.token:
            env["FLOW_SESSION"] = self.token
        return env

    def run_flow(self, *args, want=0):
        result = subprocess.run(
            [sys.executable, "-I", "scripts/flow-trust.py", "f", *args], cwd=self.repo.dir, env=self.env(),
            text=True, capture_output=True, timeout=90)
        self.assertEqual(result.returncode, want, (result.stdout, result.stderr))
        lines = result.stdout.splitlines()
        if lines and lines[0].startswith("TRUST "):
            self.trust = lines.pop(0).split()[1]
        return "\n".join(lines)

    def blocks_cli(self, *args):
        env = self.env()
        env.update(PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1")
        result = subprocess.run([sys.executable, "-m", "feature_flow", "blocks", *args], cwd=self.repo.dir,
                                env=env, text=True, capture_output=True, timeout=90)
        for line in result.stdout.splitlines():
            found = re.search(r"\bTRUST ([0-9a-f]{16}\.[0-9a-f]{16})$", line)
            if found:
                self.trust = found[1]
        return result

    def start(self, auto=False):
        flow = mode_flow("fix")
        flow["version"] = 2
        self.repo.path(FLOW).write_text(json.dumps(flow, indent=2) + "\n", encoding="utf-8")
        self.repo.commit("plan(f): approve flow")
        if auto:
            self.environment["FLOW_AUTO"] = "1"
        output = self.run_flow("start")
        self.assertTrue(output.startswith("OK "), output)
        self.token = output.split()[1]
        self.initial = self.repo.head()

    def propose(self, tickets, want=0, flow=None, reason="The run needs one more ticket."):
        path = self.proposals / "proposal.json"
        flow = flow if flow is not None else json.loads(self.repo.path(FLOW).read_text(encoding="utf-8"))
        path.write_text(json.dumps({"reason": reason, "flow": flow, "tickets": tickets}), encoding="utf-8")
        return self.run_flow("propose", str(path), want=want)

    def progress(self):
        return read_progress(self.repo.state())

    def waiting(self, **kwargs):
        self.start(**kwargs)
        out = self.propose({NEW: ticket("Add a rate limit", "02")})
        found = re.search(r"(?m)^CHANGE scope ([0-9a-f]{64})$", out)
        self.assertIsNotNone(found, out)
        self.assertRegex(out, r"(?m)^APPROVAL %s$" % found[1])
        return found[1]

    def pass_reviews(self, out):
        with tempfile.TemporaryDirectory() as tmp:
            reply = Path(tmp) / "reply.md"
            reply.write_text("REVIEW: PASS\n", encoding="utf-8")
            while out.startswith("REVIEW"):
                self.run_flow("verdict", str(reply))
                out = self.run_flow("next")
        return out

    def test_a_new_ticket_waits_and_next_stops_even_under_auto(self):
        for auto in (False, True):
            with self.subTest(auto=auto):
                self.setUp()
                digest = self.waiting(auto=auto)
                self.assertEqual(self.repo.head(), self.initial)
                self.assertEqual(self.repo.porcelain(), "?? " + NEW_PATH)
                stop = self.run_flow("next", want=1)
                self.assertTrue(stop.startswith("STOP a Block Flow change %s (scope) waits for the user's yes" % digest[:12]),
                                stop)
                change, = self.progress()["changes"]
                self.assertEqual((change["class"], change["outcome"]), ("scope", "pending"))
                self.assertIn("BLOCK-CHANGE-SCOPE %s pending" % digest[:12], self.repo.log())

    def test_approving_commits_both_files_and_the_run_builds_the_new_ticket(self):
        self.start()
        out = self.propose({NEW: ticket("Add a rate limit", "02")})
        digest = re.search(r"(?m)^APPROVAL ([0-9a-f]{64})$", out)[1]
        approve = self.blocks_cli("propose", "f", "--approve", digest)
        self.assertEqual(approve.returncode, 0, approve.stdout + approve.stderr)
        self.assertIn("COMMITTED Block Flow change %s" % digest, approve.stdout)
        head = self.repo.head()
        self.assertEqual(self.repo.porcelain(), "")
        self.assertEqual(self.repo.git("diff", "--name-only", self.initial, head), NEW_PATH)
        self.assertEqual(self.repo.git("log", "-1", "--format=%s"), "plan(f): adopt Block Flow change " + digest[:12])
        change, = self.progress()["changes"]
        self.assertEqual((change["class"], change["outcome"], change["by"], change["new_revision"]),
                         ("scope", "approved", "user", head))
        self.assertIn("BLOCK-CHANGE-SCOPE %s approved" % digest[:12], self.repo.log())
        for number in ("01", "02"):
            self.assertTrue(self.run_flow("next").startswith("BUILD "))
            self.repo.resolve("plans/f/tasks/%s-%s.md" % (number, "a" if number == "01" else "b"))
            self.pass_reviews(self.run_flow("next"))
        out = self.run_flow("next")
        self.assertTrue(out.startswith("BUILD "), out)
        self.assertIn(NEW, out)

    def test_discard_leaves_no_file_behind(self):
        digest = self.waiting()
        out = self.blocks_cli("propose", "f", "--discard", digest)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("DISCARDED Block Flow change %s" % digest, out.stdout)
        self.assertEqual(self.repo.porcelain(), "")
        self.assertFalse(self.repo.path(NEW_PATH).exists())
        self.assertEqual(self.repo.head(), self.initial)
        self.assertEqual(self.progress()["changes"][0]["outcome"], "discarded")
        self.assertTrue(self.run_flow("next").startswith("BUILD "))

    def test_a_draft_ticket_edited_after_review_is_not_approved(self):
        digest = self.waiting()
        path = self.repo.path(NEW_PATH)
        path.write_text(path.read_text(encoding="utf-8") + "\nmore\n", encoding="utf-8")
        out = self.run_flow("propose", "approval=" + digest, want=1)
        self.assertTrue(out.startswith("STOP"), out)
        self.assertEqual(self.repo.head(), self.initial)

    def refused(self, tickets, reason):
        out = self.propose(tickets, want=1)
        found = re.search(r"(?m)^REFUSED forbidden ([0-9a-f]{64}): (.+)$", out)
        self.assertIsNotNone(found, out)
        self.assertIn(reason, found[2])
        self.assertEqual(self.repo.head(), self.initial)
        self.assertEqual(self.repo.porcelain(), "")
        self.assertIn("BLOCK-CHANGE-FORBIDDEN %s refused" % found[1][:12], self.repo.log())
        self.assertEqual(self.progress()["changes"][-1]["outcome"], "refused")
        self.assertTrue(self.run_flow("next").startswith("BUILD "))

    def test_a_taken_number_is_refused(self):
        self.start()
        self.refused({"02-other.md": ticket("Other", "01")}, "02")

    def test_a_number_that_skips_the_next_free_one_is_refused(self):
        self.start()
        self.refused({"05-far.md": ticket("Far", "02")}, "03")

    def test_a_floor_line_is_refused(self):
        self.start()
        self.refused({NEW: ticket("Add a rate limit", "02", "Floor: allow skip\n")}, "Floor")

    def test_a_missing_level_line_is_refused(self):
        self.start()
        self.refused({NEW: ticket("Add a rate limit", "02").replace("Level: 2\n", "")}, "Level")

    def test_an_edit_of_an_existing_ticket_is_refused(self):
        self.start()
        self.refused({"01-a.md": ticket("A again", "—")}, "01-a.md")

    def test_a_blocker_cycle_is_refused(self):
        self.start()
        self.refused({NEW: ticket("Three", "04"), "04-four.md": ticket("Four", "03")}, "cycle")

    def test_an_unknown_blocker_and_a_missing_check_block_are_refused(self):
        self.start()
        self.refused({NEW: ticket("Three", "09")}, "09")
        self.refused({NEW: ticket("Three", "02").replace(CHECK, "\n")}, "check block")

    def test_a_bad_file_name_or_a_non_text_ticket_is_refused_or_stops(self):
        self.start()
        self.refused({"../03-x.md": ticket("X", "02")}, "../03-x.md")
        out = self.propose({NEW: 3}, want=1)
        self.assertTrue(out.startswith("STOP"), out)
        self.assertTrue(all(row["outcome"] == "refused" for row in self.progress()["changes"]))


if __name__ == "__main__":
    unittest.main()
