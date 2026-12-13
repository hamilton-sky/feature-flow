"""Shared fixtures of the agent-contract acceptance tests: a throwaway repo (the project's own tests/py/helpers.Repo)
with fixture roles and guides, driven through scripts/flow.py the way a conductor session is. Not a test module."""

import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tests" / "py"))
sys.path.insert(0, str(ROOT))

from helpers import Repo  # noqa: E402  (the project's own test helper)

PYTHON = '"%s"' % sys.executable
CHECK = "```check\n$ %s -c \"print('fine')\"\nprints fine\n```\n\n" % PYTHON
HEADING = "## Do and don't"
ROLES = ("ticket-builder", "ticket-reviewer", "flow-scout", "flow-web", "flow-architect", "flow-designer", "flow-po",
         "flow-tester", "feature-planner", "plan-reviewer", "flow-skeptic", "flow-lens", "flow-advisor")
GUIDES = ("build", "review", "review-quality", "review-single", "review-feature", "test", "debug", "plan",
          "plan-review", "replan")
T1, T2, T3 = "plans/f/tasks/01-a.md", "plans/f/tasks/02-b.md", "plans/f/tasks/03-c.md"
PASS = "fine\nREVIEW: PASS\n"
FAIL = "SPEC\n\n1. blocker work-01-a.txt: the work is wrong - write it again\n\nREVIEW: FAIL\n"
ACCEPT = "plans/f/acceptance/check.py"
PASSES_WHEN_BUILT = ("import sys\ntry:\n    text = open('feature.txt').read().strip()\nexcept OSError:\n"
                     "    text = ''\nsys.exit(0 if text == 'done' else 1)\n")
SPEC = "# Spec\n\n## Stories\n\n- [ ] feature.txt says done\n"


def role_text(name):
    return ("---\nname: %s\ndescription: fixture role\n---\n\nYou are the %s (fixture role).\n"
            "Status: `python3 scripts/flow-status.py <feature>`.\n" % (name, name))


def guide_text(name):
    return ("# Guide %s (fixture)\n\nFeature <feature>, ticket <NN> at <ticket>, sha <sha>, base <base>, "
            "base commit <base-commit>, start <start-commit>, plan <plan>, tasks <tasks>, folder <folder>, "
            "acceptance <acceptance>.\nRun `python3 scripts/flow-status.py <feature> --next`.\n" % name)


def ticket(title, blocked, header, check=True):
    lines = ["# %s\n" % title, "Type: task", "Status: open", "Blocked by: %s" % blocked, "Test first: no"] + header
    return "\n".join(lines) + "\n\nbody\n\n## Done when\n\n- x\n\n" + (CHECK if check else "") + "## Answer\n"


class Drive(unittest.TestCase):
    """A repo with a plan, fixture roles and guides, and a session started on it. Call setup_plan first."""

    def setup_plan(self, plan, commands="", spec=None, start=True, check=True, **env):
        """plan: [(slug, title, blocked, header lines)]; commands: lines added to commands.md."""
        self.repo = Repo(tickets=())
        self.addCleanup(self.repo.close)
        self.repo.dir = self.repo.dir.resolve()
        self.dir = self.repo.dir
        for name in ROLES:
            self.write("agents/%s.md" % name, role_text(name))
        for name in GUIDES:
            self.write("guides/%s.md" % name, guide_text(name))
        self.write("plans/f/commands.md", "# Commands: f\n\nSetup: `%s -c \"pass\"`\nSmoke: `%s -c \"pass\"`\n"
                   "Test: `%s -c \"pass\"`\n%s" % (PYTHON, PYTHON, PYTHON, commands))
        if spec:
            self.write("plans/f/spec.md", spec)
        for slug, title, blocked, header in plan:
            self.write("plans/f/tasks/%s.md" % slug, ticket(title, blocked, header, check))
        self.repo.commit("plan")
        self.reply = Path(str(self.dir) + "-reply.txt")
        self.addCleanup(lambda: self.reply.unlink() if self.reply.exists() else None)
        self.env = dict(env, FLOW_CODEINTEL="off")
        if start:
            self.start()

    def write(self, rel, text):
        path = self.repo.path(rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def start(self, **extra):
        self.env.pop("FLOW_SESSION", None)
        rc, out = self.repo.flow("start", **dict(self.env, **extra))
        self.assertEqual(rc, 0, out)
        self.env.update(extra)
        self.env["FLOW_SESSION"] = out.split()[1]

    def flow(self, *args, **extra):
        return self.repo.flow(*args, **dict(self.env, **extra))

    def other(self, feature, *args, **extra):
        """A conductor call for another feature (planning commands), with the session's environment."""
        full = {k: v for k, v in os.environ.items() if not k.startswith("FLOW_")}
        full.update(FLOW_TRUSTED="1", FLOW_INTERNAL="1")
        full.update(dict(self.env, **extra))
        full.pop("FLOW_SESSION", None)
        done = subprocess.run([sys.executable, "scripts/flow.py", feature] + list(args), cwd=str(self.dir),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=full,
                              encoding="utf-8")
        return done.returncode, done.stdout.strip()

    def next(self, *lane):
        rc, out = self.flow("next", *lane)
        self.assertEqual(rc, 0, out)
        return out

    def prompt(self, *lane):
        rc, out = self.flow("prompt", *lane)
        self.assertEqual(rc, 0, out)
        return out

    def build(self, rel, files=None, lane=None, status="resolved"):
        where = self.repo.path(".feature-flow/lanes/f/lane-%s" % lane) if lane else self.dir
        name = Path(rel).stem
        for path, text in (files or {"work-%s.txt" % name: "work\n"}).items():
            (where / path).parent.mkdir(parents=True, exist_ok=True)
            (where / path).write_text(text, encoding="utf-8")
        path = where / rel
        path.write_text(re.sub(r"(?m)^Status: .*$", "Status: %s" % status, path.read_text(encoding="utf-8"), count=1),
                        encoding="utf-8")
        for args in (("add", "-A"), ("commit", "-qm", "feat: %s" % name)):
            subprocess.run(["git"] + list(args), cwd=str(where), check=True, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE)

    def append(self, rel, text, lane=None):
        where = self.repo.path(".feature-flow/lanes/f/lane-%s" % lane) if lane else self.dir
        with open(str(where / rel), "a", encoding="utf-8") as handle:
            handle.write(text)
        for args in (("add", "-A"), ("commit", "-qm", "ask")):
            subprocess.run(["git"] + list(args), cwd=str(where), check=True, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE)

    def save(self, text):
        self.reply.write_text(text, encoding="utf-8")
        return str(self.reply)

    def verdict(self, text, *lane):
        return self.flow("verdict", self.save(text), *lane)

    def log(self):
        return self.repo.log()

    # ---- what a prompt must carry ----

    def sections(self, prompt):
        """The text of each `## Do and don't` section in prompt, up to the next rule, heading or task line."""
        found = []
        for match in re.finditer(r"(?m)^%s$" % re.escape(HEADING), prompt):
            rest = prompt[match.end():]
            end = re.search(r"(?m)^(---|## |Your task:|ROLE:|=== SECOND)", rest)
            found.append(rest[:end.start()] if end else rest)
        return found

    def check_section(self, prompt, parts=1, what="prompt"):
        """The prompt holds `## Do and don't` exactly `parts` times, each with a Do: and a Don't: list, the two
        rules every role gets, and the contract lines in its Do list."""
        self.assertEqual(len(re.findall(r"(?m)^%s$" % re.escape(HEADING), prompt)), parts,
                         "%s: `%s` must appear %d time(s)" % (what, HEADING, parts))
        for section in self.sections(prompt):
            self.assertRegex(section, r"(?m)^\W*Do:", what + ": no Do: list")
            self.assertRegex(section, r"(?m)^\W*Don't:", what + ": no Don't: list")
            do, dont = re.split(r"(?m)^\W*Don't:", section, maxsplit=1)
            self.assertIn("STATUS:", do, what + ": the Do list names no STATUS: line")
            self.assertIn("EVIDENCE:", do, what + ": the Do list names no EVIDENCE: line")
            self.assertIn("conductor command", dont, what + ": the Don't list has no conductor command rule")
            self.assertIn("orchestrator", dont, what + ": the conductor command rule gives no reason")
            self.assertIn("parked", dont, what + ": the Don't list has no rule about Status: parked")
            self.assertIn("wontfix", dont, what + ": the Don't list does not name wontfix")


def load_contract(test):
    """feature_flow.conductor.contract, or a failure that says the module is not written."""
    import importlib
    try:
        return importlib.import_module("feature_flow.conductor.contract")
    except ImportError as err:
        test.fail("feature_flow.conductor.contract cannot be imported: %s" % err)
