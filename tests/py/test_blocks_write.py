"""`blocks diff` and `pending`: classify a flow against its template, and list what waits for an answer."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, Repo

sys.path.insert(0, str(ROOT))

from skywrights.plan.block_modes import mode_flow

FLOW = "plans/f/flow.json"
TICKET = "plans/f/tasks/01-a.md"
FAIL = "SPEC\n\n1. blocker work-01-a.txt: wrong - write it again\n\nREVIEW: FAIL\n"
TWICE_FAILED = {"id": "twice-failed", "type": "when", "version": 2, "at": "on_fail",
                "inputs": {"condition": {"failures": {"at_least": 2}}, "then": ["next-move"]},
                "reason": "Two failed rounds usually mean the plan, not the code."}
NEXT_MOVE = {"id": "next-move", "type": "decide", "version": 2,
             "inputs": {"by": "flow-architect", "question": "This ticket failed twice. What next?",
                        "options": [{"id": "rebuild", "label": "Build again with the findings", "then": ["build"]},
                                    {"id": "halt", "label": "Stop for the user", "then": ["stop"]}],
                        "default": "halt", "max": 1},
             "reason": "A fresh architect reads the findings and picks the cheapest way on."}


def flow_with(*steps):
    flow = mode_flow("careful")
    flow["version"] = 2
    for step in steps:
        if "at" in step:
            next(item for item in flow["steps"] if item["id"] == "tickets")["inputs"]["steps"].append(step["id"])
        flow["steps"].append(json.loads(json.dumps(step)))
    return flow


def cli(cwd, *args, stdin=b""):
    run = subprocess.run(
        [sys.executable, "-m", "skywrights", "blocks", *args], cwd=cwd, input=stdin, capture_output=True,
        env=dict(os.environ, PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1", FLOW_DIR="plans"), timeout=90)
    return run.returncode, run.stdout.decode(), run.stderr.decode()


class BlocksWriteTests(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(tickets=(("01-a", "Sign in", "—"),))
        self.addCleanup(self.repo.close)
        self.homes = {}
        for name in ("CLAUDE_HOME", "AGENTS_HOME", "SKYWRIGHTS_HOME"):
            holder = tempfile.TemporaryDirectory()
            self.addCleanup(holder.cleanup)
            self.homes[name] = holder.name
        self.work = tempfile.TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        for folder in ("agents", "guides"):
            shutil.copytree(ROOT / folder, self.repo.path(folder))
        shutil.copy(ROOT / "scripts" / "flow-trust.py", self.repo.path("scripts"))
        self.repo.path("plans/f/commands.md").write_text(
            "# Commands\n\nMode: careful\nBuild: `\"%s\" -c pass`\nTest: `\"%s\" -c pass`\n"
            % (sys.executable, sys.executable), encoding="utf-8")
        self.repo.commit("approve the commands")
        self.token = None
        self.trust = "new"

    # ---- the harness ----------------------------------------------------

    def runner(self, *args, token=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith("FLOW_")}
        env.update(self.homes, FLOW_TRUST=self.trust, FLOW_SCOUTS="off", FLOW_CODEINTEL="off")
        if token or self.token:
            env["FLOW_SESSION"] = token or self.token
        run = subprocess.run([sys.executable, "-I", "scripts/flow-trust.py", "f", *args], cwd=self.repo.dir,
                             env=env, capture_output=True, text=True, timeout=90)
        lines = run.stdout.strip().splitlines()
        if lines and lines[0].startswith("TRUST "):
            self.trust = lines.pop(0).split()[1]
        return run.returncode, "\n".join(lines)

    def start(self, flow):
        self.repo.path(FLOW).write_text(json.dumps(flow, indent=2) + "\n", encoding="utf-8")
        self.repo.commit("plan(f): approve flow")
        code, out = self.runner("start")
        self.assertEqual(code, 0, out)
        self.token = out.split()[1]

    def reply(self, text):
        path = Path(self.work.name) / "reply.txt"
        path.write_text(text, encoding="utf-8")
        return str(path)

    def build(self, name):
        self.repo.path(name).write_text("work\n", encoding="utf-8")
        self.repo.resolve(TICKET)

    def fail_twice(self):
        for name in ("a.txt", "b.txt"):
            self.assertEqual(self.runner("next")[1].split()[0], "BUILD")
            self.build(name)
            self.assertEqual(self.runner("next")[1].split()[0], "REVIEW")
            self.assertEqual(self.runner("verdict", self.reply(FAIL))[0], 0)
        return self.runner("next")[1]

    # ---- diff and pending -------------------------------------------------

    def test_diff_classifies_the_template_and_a_stricter_flow(self):
        template = mode_flow("careful")
        flow = flow_with(TWICE_FAILED, NEXT_MOVE)
        for given, exit_code in ((template, 0), (flow, 0)):
            code, out, err = cli(self.repo.dir, "diff", "-", stdin=json.dumps(given).encode())
            self.assertEqual((code, err), (exit_code, ""))
            expected = json.loads(out)
            self.assertEqual(expected["mode"], "careful")
        self.assertEqual(json.loads(cli(self.repo.dir, "diff", "-", stdin=json.dumps(template).encode())[1])["class"],
                         "none")
        self.assertEqual(expected["class"], "stricter")
        self.assertIn("next-move", {change["step"] for change in expected["changes"]})

    def test_diff_of_a_flow_with_no_template_or_that_is_invalid(self):
        odd = dict(mode_flow("careful"), flow="homemade")
        code, out, err = cli(self.repo.dir, "diff", "-", stdin=json.dumps(odd).encode())
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(json.loads(err)["error"]["code"], "no_template")
        code, out, err = cli(self.repo.dir, "diff", "-", stdin=b"{}")
        self.assertEqual((code, json.loads(out)["valid"]), (1, False))

    def test_pending_lists_the_decision_waiting_for_an_answer(self):
        self.start(flow_with(TWICE_FAILED, NEXT_MOVE))
        self.assertRegex(self.fail_twice(), r"^DECIDE flow-architect \S*01\S* next-move$")
        code, out, err = cli(self.repo.dir, "pending", "f")
        self.assertEqual((code, err), (0, ""))
        expected = json.loads(out)
        self.assertEqual([item["step"] for item in expected["decisions"]], ["next-move"])
        self.assertEqual(expected["decisions"][0]["by"], "flow-architect")
        self.assertIsNone(expected["change"])
        code, out, err = cli(self.repo.dir, "pending", "../f")
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(json.loads(err)["error"]["code"], "invalid_feature")

if __name__ == "__main__":
    unittest.main()
