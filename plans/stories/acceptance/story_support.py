"""Shared fixtures for the acceptance tests of the feature `stories`: a throwaway repo with a plan of `Story:`
tickets, driven through scripts/flow.py the way tests/py/test_batch_drive.py and test_checkpoint_drive.py do.
This file holds no tests."""

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tests" / "py"))

from helpers import Repo  # noqa: E402  (the project's own test fixture)

PYTHON = '"%s"' % sys.executable
PASS = "fine\nREVIEW: PASS\n"
PAIR_PASS = PASS + "\n=== SECOND REVIEWER ===\n\n" + PASS
SECOND = "=== SECOND REVIEWER ==="
QUICK_OK = "%s -c \"pass\"" % PYTHON
QUICK_BAD_FILE = ("%s -c \"import os,sys; sys.exit(1 if os.path.exists('quickbad.txt') else 0)\"" % PYTHON)
# the full Test command fails while a ticket folder holds a bad.txt (w<n>/bad.txt)
TEST_CMD = "%s -c \"import glob,sys; sys.exit(1 if glob.glob('w*/bad.txt') else 0)\"" % PYTHON
SMOKE = "%s -c \"pass\"" % PYTHON
CHECK = "```check\n$ %s -c \"print('fine')\"\nprints fine\n```\n\n" % PYTHON


def ticket_text(num, header, blocked):
    lines = ["# T%d\n" % num, "Type: task", "Status: open", "Blocked by: %s" % blocked, "Test first: no"] + header
    return "\n".join(lines) + "\n\nbody\n\n## Done when\n\n- x\n\n" + CHECK + "## Answer\n"


def commands_text(depths, quick=QUICK_OK, extra=""):
    lines = ["# Commands: f\n", "Smoke: `%s`" % SMOKE, "Test: `%s`" % TEST_CMD, "Sensitive: `src/auth/`"]
    if quick:
        lines.append("Quick: `%s`" % quick)
    for name, depth in depths:
        lines.append("Story %s: %s" % (name, depth))
    return "\n".join(lines) + "\n" + extra


def plan_tickets(spec):
    """spec: [(story or None, extra header lines)] -> [(num, story, header lines)]: numbered from 1, each blocked
    by the one before, each touching its own folder w<num>/."""
    out = []
    for num, (story, extra) in enumerate(spec, 1):
        level = [] if any(line.startswith("Level:") for line in extra) else ["Level: 2"]
        header = (["Story: %s" % story] if story else []) + level + ["Touches: w%d/" % num] + list(extra)
        out.append((num, story, header))
    return out


def story_plan(stories, depth="light", extra_first=None):
    """stories: {name: n tickets} in order -> a plan spec for plan_tickets."""
    spec = []
    for name, count in stories.items():
        for i in range(count):
            spec.append((name, list(extra_first.get((name, i), [])) if extra_first else []))
    return spec


def run_script(script, cwd, *args, env=None):
    full = dict(os.environ)
    for key in list(full):
        if key.startswith("FLOW_"):
            del full[key]
    full.update(env or {})
    result = subprocess.run([sys.executable, str(script)] + list(args), cwd=str(cwd), stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, universal_newlines=True, env=full)
    return result.returncode, result.stdout


class PlanDir:
    """A bare plan folder (no git, no conductor) for `flow-status.py f --lint`."""

    def __init__(self, test):
        self.tmp = tempfile.TemporaryDirectory()
        test.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        (self.dir / "plans" / "f" / "tasks").mkdir(parents=True)

    def commands(self, text):
        (self.dir / "plans" / "f" / "commands.md").write_text("# Commands: f\n\n" + text, encoding="utf-8")

    def ticket(self, num, header=(), blocked=None):
        blocked = blocked if blocked is not None else ("—" if num == 1 else "%02d" % (num - 1))
        path = self.dir / "plans" / "f" / "tasks" / ("%02d-t%d.md" % (num, num))
        path.write_text(ticket_text(num, ["Level: 2"] + list(header), blocked), encoding="utf-8")
        return path

    def lint(self):
        return run_script(ROOT / "scripts" / "flow-status.py", self.dir, "f", "--lint")


class StoryRun:
    """A repo holding a plan with stories and the loop that builds it: one builder per BUILD line, every review
    answered from a list of replies."""

    def __init__(self, test, spec, depths, quick=QUICK_OK, extra_commands="", env=None, start=True):
        self.test = test
        self.plan = plan_tickets(spec)
        repo = Repo(tickets=())
        test.addCleanup(repo.close)
        for folder in ("agents", "guides"):
            shutil.copytree(str(ROOT / folder), str(repo.path(folder)))
        repo.path("plans/f/commands.md").write_text(commands_text(depths, quick, extra_commands), encoding="utf-8")
        self.paths = {}
        for num, story, header in self.plan:
            path = "plans/f/tasks/%02d-t%d.md" % (num, num)
            repo.path(path).write_text(ticket_text(num, header, "—" if num == 1 else "%02d" % (num - 1)),
                                       encoding="utf-8")
            self.paths[num] = path
        repo.commit("plan")
        self.repo = repo
        self.env = dict({"FLOW_TICKETS_PER_SESSION": "99", "FLOW_SCOUTS": "off"}, **(env or {}))
        self.reply = repo.dir.parent / (repo.dir.name + "-reply.txt")
        test.addCleanup(lambda: self.reply.unlink() if self.reply.exists() else None)
        self.start_out = ""
        if start:
            rc, out = repo.flow("start", **self.env)
            self.start_rc, self.start_out = rc, out
            if rc == 0:
                self.env["FLOW_SESSION"] = out.split()[1]

    def flow(self, *args):
        return self.repo.flow(*args, **self.env)

    def next(self):
        return self.flow("next")[1]

    def story_of(self, num):
        return self.plan[num - 1][1]

    def finish(self, num, hook=None):
        """The builder finishes ticket num: its file, its Status, one commit of its own."""
        folder = "w%d" % num
        self.repo.path(folder).mkdir(parents=True, exist_ok=True)
        self.repo.path("%s/x.txt" % folder).write_text("x%s\n" % self.built.get(num, 0), encoding="utf-8")
        self.built[num] = self.built.get(num, 0) + 1
        if hook:
            hook(num, self.built[num])
        self.repo.set_status(self.paths[num], "resolved")
        self.repo.commit("feat: %02d" % num)

    built = None

    def build_story(self, first, hook=None, only=None):
        """What one builder does at BUILD <first>: finish every open ticket of the story from first on, one commit
        each. A level 3 ticket and a ticket with no story are built alone."""
        if self.built is None:
            self.built = {}
        story = self.story_of(first)
        header = self.plan[first - 1][2]
        nums = [first]
        if story and "Level: 3" not in header and only is None:
            nums = [n for n, s, h in self.plan if n >= first and s == story and "Level: 3" not in h
                    and "Status: open" in self.repo.path(self.paths[n]).read_text(encoding="utf-8")]
        for num in (nums if only is None else only):
            self.finish(num, hook)

    def reply_for(self, line, text):
        if text is None:
            text = PAIR_PASS if line.endswith(" pair") else PASS
        self.reply.write_text(text, encoding="utf-8")
        return self.flow("verdict", str(self.reply))

    def drive(self, hook=None, replies=(), limit=80, until=None):
        """Run to DONE or STOP. Returns [(word, field, line)] in order. replies: the text of each review in turn
        (None for a pass). until(seen, line) returning True ends the loop early."""
        replies = list(replies)
        if self.built is None:
            self.built = {}
        seen = []
        for _ in range(limit):
            rc, line = self.repo.flow("next", **self.env)
            fields = line.split()
            word = fields[0] if fields else ""
            seen.append((word, fields[2] if len(fields) > 2 else "", line))
            if until and until(seen, line):
                return seen
            if word in ("DONE", "STOP") or rc != 0:
                return seen
            if word == "BUILD":
                self.build_story(int(fields[2]), hook)
                continue
            if word != "REVIEW":
                self.test.fail("unexpected line from next: %s" % line)
            text = replies.pop(0) if replies else None
            self.test.assertEqual(self.reply_for(line, text), (0, "OK"))
        self.test.fail("no DONE after %d calls: %s" % (limit, [s[:2] for s in seen]))

    def log_events(self):
        """[(ticket, event text)] of the run log."""
        out = []
        for line in self.repo.log().splitlines():
            parts = line.split(",", 2)
            if len(parts) == 3:
                out.append((parts[1], parts[2]))
        return out

    def count(self, event):
        """How many log lines hold exactly this event word (or start with it followed by a space)."""
        return len([1 for _, text in self.log_events() if text == event or text.startswith(event + " ")])

    def ticket_file(self, num):
        return self.repo.path(self.paths[num]).read_text(encoding="utf-8")
