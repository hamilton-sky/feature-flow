"""A fixture for the acceptance tests: a throwaway git repo with a plan of story tickets, driven through the
conductor's CLI (`scripts/flow.py`, as the project's own story tests do). It holds no test of its own."""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tests" / "py"))

from helpers import Repo  # noqa: E402  the project's own throwaway-repo helper

PYTHON = '"%s"' % sys.executable
CHECK = "```check\n$ %s -c \"print('fine')\"\nprints fine\n```\n\n" % PYTHON
PASS = "fine\nREVIEW: PASS\n"
SECOND = "=== SECOND REVIEWER ==="
FAIL_02 = "FEATURE\n1. major x.py (ticket 02): wrong - fix it\n\nREVIEW: FAIL\n"
FAIL_03 = "FEATURE\n1. major x.py (ticket 03): wrong - fix it\n\nREVIEW: FAIL\n"
# Quick gets only the files the ticket changed: it fails when one of them is named quickbad
QUICK = ("%s -c \"import sys; sys.exit(1 if any('quickbad' in a for a in sys.argv[1:]) else 0)\" {changed:w*/*.txt}"
         % PYTHON)
NOLEVEL = "NOLEVEL"  # in a ticket's header lines: write no `Level:` line, so the level is worked out


def ticket(num, header, blocked):
    lines = ["# T%d\n" % num, "Type: task", "Status: open", "Blocked by: %s" % blocked, "Test first: no"] + header
    return "\n".join(lines) + "\n\nbody\n\n## Done when\n\n- x\n\n" + CHECK + "## Answer\n"


class StoryCase(unittest.TestCase):
    def setup(self, spec, depths=(("s1", "light"), ("s2", "light")), chained=True, extra="", **env):
        """spec: [(story or None, extra header lines)], numbered from 1, each touching its own folder w<n>/."""
        repo = Repo(tickets=())
        self.addCleanup(repo.close)
        for folder in ("agents", "guides"):
            shutil.copytree(str(ROOT / folder), str(repo.path(folder)))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.counts = Path(tmp.name) / "full-runs.txt"
        self.reply = Path(tmp.name) / "reply.txt"
        test = ("%s -c \"import glob, sys; open(r'%s', 'a').write('x'); sys.exit(1 if glob.glob('w*/bad.txt') else 0)\""
                % (PYTHON, self.counts))
        lines = ["# Commands: f\n", "Smoke: `%s -c \"pass\"`" % PYTHON, "Test: `%s`" % test, "Quick: `%s`" % QUICK,
                 "Sensitive: `src/auth/`"] + ["Story %s: %s" % depth for depth in depths]
        repo.path("plans/f/commands.md").write_text("\n".join(lines) + "\n" + extra, encoding="utf-8")
        self.paths, self.spec = {}, spec
        for num, (story, more) in enumerate(spec, 1):
            nolevel = NOLEVEL in more
            more = [line for line in more if line != NOLEVEL]
            level = [] if nolevel or any(line.startswith("Level:") for line in more) else ["Level: 2"]
            touches = [] if any(line.startswith("Touches:") for line in more) else ["Touches: w%d/" % num]
            header = (["Story: %s" % story] if story else []) + level + touches + list(more)
            blocked = "%02d" % (num - 1) if chained and num > 1 else "—"
            self.paths[num] = "plans/f/tasks/%02d-t%d.md" % (num, num)
            repo.path(self.paths[num]).write_text(ticket(num, header, blocked), encoding="utf-8")
        repo.commit("plan")
        self.repo = repo
        self.env = dict({"FLOW_TICKETS_PER_SESSION": "99", "FLOW_SCOUTS": "off"}, **env)
        self.built = {}
        rc, out = repo.flow("start", **self.env)
        self.start = (rc, out)
        self.assertEqual(rc, 0, out)
        self.env["FLOW_SESSION"] = out.split()[1]
        return repo

    def flow(self, *args, **env):
        return self.repo.flow(*args, **dict(self.env, **env))

    def depth(self, *args, **env):
        """The orchestrator's `depth` call: (exit code, stdout)."""
        return self.flow("depth", *args, **env)

    def finish(self, num, name="x.txt", handoff=None, hook=None):
        """The builder finishes ticket num: a file in its folder, its Status, one commit of its own."""
        folder = self.repo.path("w%d" % num)
        folder.mkdir(parents=True, exist_ok=True)
        self.built[num] = self.built.get(num, 0) + 1
        (folder / name).write_text("x%d\n" % self.built[num], encoding="utf-8")
        if hook:
            hook(num)
        if handoff:
            path = self.repo.path(self.paths[num])
            path.write_text(path.read_text(encoding="utf-8") + "\nDone.\n\nHandoff: %s\n" % handoff, encoding="utf-8")
        self.repo.set_status(self.paths[num], "resolved")
        self.repo.commit("feat: %02d" % num)

    def open_tickets_of(self, num):
        """The numbers from num on, of num's story, that are still open."""
        story = self.spec[num - 1][0]
        return [n for n, (s, more) in enumerate(self.spec, 1) if n >= num and s == story and story
                and "Status: open" in self.repo.path(self.paths[n]).read_text("utf-8")]

    def drive(self, until=None, answer=PASS, limit=60):
        """Run to DONE or STOP, building each BUILD line like a builder of its story would (every open ticket of
        the story, level 3 included). Returns the lines."""
        seen = []
        for _ in range(limit):
            rc, line = self.flow("next")
            seen.append(line)
            word = line.split()[0] if line else ""
            if until and until(line):
                return seen
            if word in ("DONE", "STOP") or rc != 0:
                return seen
            if word == "BUILD":
                first = int(line.split()[2])
                for num in self.open_tickets_of(first) or [first]:
                    self.finish(num)
                continue
            self.assertEqual(word, "REVIEW", line)
            self.answer(answer + ("\n%s\n\n%s" % (SECOND, answer) if line.endswith(" pair") else ""))
        self.fail("no DONE after %d calls: %s" % (limit, seen))

    def to_review(self, nums=(1, 2, 3)):
        """The first story is built in one BUILD (its tickets nums, finished one commit each), and the next call
        hands out its story review: the REVIEW line."""
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("BUILD %s %02d " % (self.paths[nums[0]], nums[0])), out)
        for num in nums:
            self.finish(num)
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("REVIEW plans/f all "), out)
        return out

    def answer(self, text):
        self.reply.write_text(text, encoding="utf-8")
        self.assertEqual(self.flow("verdict", str(self.reply)), (0, "OK"))

    def events(self):
        return [line.split(",", 2)[2].split()[0] for line in self.repo.log().splitlines() if line.count(",") >= 2]

    def log_lines(self, word):
        """The log's lines of one event, without the time and ticket columns."""
        out = []
        for line in self.repo.log().splitlines():
            parts = line.split(",", 2)
            if len(parts) == 3 and parts[2].split()[:1] == [word]:
                out.append(parts[2])
        return out

    def text(self, num):
        return self.repo.path(self.paths[num]).read_text(encoding="utf-8")

    def status(self, num):
        return next(l for l in self.text(num).splitlines() if l.startswith("Status:"))

    def full_runs(self):
        return len(self.counts.read_text(encoding="utf-8")) if self.counts.exists() else 0
