"""Story 5: the user sees each context before the yes (explain, --lint, plan-accept, the guides)."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import ctx_support as c
from helpers import Repo

BUILD_CTX = "Use the retry helper in util/net.py. It is already imported by the http client and the cache layer."
TESTER_CTX = "Write one test per public function of util/net.py and keep each test under ten lines."
TICKET = ("# A\n\nType: task\nStatus: open\nBlocked by: —\nTest first: no\nLevel: 1\nCheck: none a fixture\n\n"
          "## Done when\n\n- x\n")
WARNING = re.compile(r'flow\.json step (\S+) carries a context \((\d+) characters\): "([^"\n]*)')


def plan_files(flow, mode="careful"):
    return (("spec.md", "# Spec\n"), ("map.md", "# Map: g\n"), ("learnings.md", "# Learnings: g\n"),
            ("commands.md", "# Commands: g\n\nMode: %s\nTest: `true`\n" % mode), ("flow.json", json.dumps(flow)))


def env():
    return {k: v for k, v in os.environ.items() if not k.startswith("FLOW_")}


def lint(test, flow, feature="g"):
    """`scripts/flow-status.py <feature> --lint` in a throwaway repo whose plan holds flow.json."""
    tmp = tempfile.TemporaryDirectory()
    test.addCleanup(tmp.cleanup)
    plan = Path(tmp.name) / "plans" / feature
    (plan / "tasks").mkdir(parents=True)
    (plan / "tasks" / "01-a.md").write_text(TICKET, encoding="utf-8")
    for name, text in plan_files(flow):
        (plan / name).write_text(text, encoding="utf-8")
    run = subprocess.run([sys.executable, str(c.ROOT / "scripts" / "flow-status.py"), feature, "--lint"],
                         cwd=tmp.name, env=env(), capture_output=True, text=True, timeout=120)
    return run.returncode, run.stdout + run.stderr


def accept(test, flow):
    repo = Repo(tickets=())
    test.addCleanup(repo.close)
    for folder in ("agents", "guides"):
        shutil.copytree(c.ROOT / folder, repo.path(folder))
    draft = repo.path(".feature-flow/state/draft/g")
    (draft / "tasks").mkdir(parents=True)
    (draft / "tasks" / "01-a.md").write_text(TICKET, encoding="utf-8")
    for name, text in plan_files(flow):
        (draft / name).write_text(text, encoding="utf-8")
    run = subprocess.run([sys.executable, "scripts/flow.py", "g", "plan-accept"], cwd=str(repo.dir), env=env(),
                         capture_output=True, text=True, timeout=120)
    return repo, run


def two_contexts():
    return c.with_contexts({"build": BUILD_CTX, "tester": TESTER_CTX})


def section(text, start, end):
    a = text.index(start)
    b = text.find(end, a + len(start))
    return text[a:b if b >= 0 else len(text)]


class UserSeesEachContext(unittest.TestCase):
    # - [ ] `feature-flow blocks explain` prints a step's `context` with the step.
    def test_blocks_explain_prints_the_context_with_its_step(self):
        flow = two_contexts()
        got = c.blocks_json(self, "explain", "-", stdin=json.dumps(flow))
        by_id = {item["id"]: item for item in got["steps"]}
        self.assertIn(BUILD_CTX, json.dumps(by_id["build"]))
        self.assertIn(TESTER_CTX, json.dumps(by_id["tester"]))
        self.assertNotIn(BUILD_CTX, json.dumps(by_id["tester"]))
        self.assertNotIn("context", json.dumps(by_id["ticket-review"]))

    # - [ ] `--lint` and `plan-accept` warn once per step that carries a context, naming the step and quoting the
    #       start of its text.
    def test_lint_warns_once_per_step_with_a_context_quoting_its_start(self):
        code, out = lint(self, two_contexts())
        self.assertEqual(code, 0, out)
        found = WARNING.findall(out)
        self.assertEqual(sorted(item[0] for item in found), ["build", "tester"], out)
        self.assertEqual(out.count("carries a context"), 2, out)
        by_step = {step: (int(n), quote) for step, n, quote in found}
        self.assertEqual(by_step["build"][0], len(BUILD_CTX))
        self.assertEqual(by_step["tester"][0], len(TESTER_CTX))
        for step, text in (("build", BUILD_CTX), ("tester", TESTER_CTX)):
            quote = by_step[step][1].rstrip(".…")
            self.assertGreaterEqual(len(quote), 20, quote)
            self.assertTrue(text.startswith(quote), (text, quote))

    def test_lint_says_nothing_about_a_step_without_a_context(self):
        c.assert_valid(self, c.with_contexts({"build": BUILD_CTX}))
        code, out = lint(self, c.with_contexts({"build": BUILD_CTX}))
        self.assertEqual(code, 0, out)
        self.assertEqual(out.count("carries a context"), 1, out)
        self.assertNotIn("step tester carries", out)
        code, out = lint(self, c.mode_flow_v3("careful"))
        self.assertEqual(code, 0, out)
        self.assertNotIn("carries a context", out)

    def test_plan_accept_warns_once_per_step_with_a_context(self):
        repo, run = accept(self, two_contexts())
        out = run.stdout + run.stderr
        self.assertEqual(run.returncode, 0, out)
        self.assertTrue(repo.path("plans/g/flow.json").is_file(), out)
        found = WARNING.findall(out)
        self.assertEqual(sorted(item[0] for item in found), ["build", "tester"], out)
        self.assertEqual(out.count("carries a context"), 2, out)

    # - [ ] The plan reviewer's guide asks it to read each context and fail the plan when one tries to change a
    #       role, model, access or tools, or says what the brief did not ask for; ...
    def test_the_plan_reviewers_guide_asks_it_to_read_each_context(self):
        text = (c.ROOT / "guides" / "plan-review.md").read_text(encoding="utf-8")
        paragraphs = [p for p in text.split("\n\n") if "each context" in p.lower()]
        self.assertTrue(paragraphs, "the plan reviewer's guide does not ask it to read each context")
        item = paragraphs[0].lower()
        for word in ("role", "model", "access", "tools", "brief", "fail"):
            self.assertIn(word, item)

    # - [ ] ... the approval-2 guide lists each context to show.
    def test_the_approval_2_guide_lists_each_context_to_show(self):
        text = (c.ROOT / "guides" / "brief.md").read_text(encoding="utf-8")
        step = section(text, "## Step 5: Approval 2", "\n## ")
        self.assertRegex(step.lower(), r"each (step's |flow )?context|every (step's )?context|context of each",
                         "approval 2 does not list each context")


if __name__ == "__main__":
    unittest.main()
