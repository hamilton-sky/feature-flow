"""SKYWRIGHTS_UNATTENDED=1 policies in drive: the product owner's answer is final (SKYWRIGHTS_ON_ASK_USER=po), a plan gap is
repaired with no person (SKYWRIGHTS_ON_REPAIR=allow) but never by relaxing a check, and every default stops."""

import json
import sys
import unittest

import helpers
from helpers import slow
from test_drive import Fixture, brief, wakes

sys.path.insert(0, str(helpers.ROOT))
from skywrights.commands import stop_policy

RESULT = ".skywrights/state/result-f.json"
T1 = "plans/f/tasks/01-a.md"
# Wraps the test's fake agent: a flow-po asked for an unattended final call answers, and a feature-planner repairs
# the plan (scenario "planner": "touches" adds a note under 01's Answer, "widen" adds a Touches: line to 01's
# header, which changes the approved ticket, "relax" drops the Smoke line) and lets the builder succeed from then on.
# With "widen" the builder can do 01 only once its Touches line allows work-01-a.txt.
WRAPPER = r'''
import io, json, re, runpy, subprocess, sys
from pathlib import Path
BASE = Path(__file__).resolve().parent
agent = sys.argv[1]
prompt = sys.stdin.read()
scenario = json.loads((BASE / "scenario.json").read_text())
with open(str(BASE / "seen.jsonl"), "a") as out:
    out.write(json.dumps({"agent": agent, "unattended": "This run is unattended" in prompt}) + "\n")
if agent == "flow-po" and "This run is unattended" in prompt:
    print("## Answer\n\nUse the cache module: it is the smallest change.\n\n" + scenario.get("final", "ANSWER: GIVEN"))
    sys.exit(0)
if (agent == "ticket-builder" and scenario.get("planner") == "widen"
        and not re.search(r"(?m)^Touches: work-01-a\.txt$", Path("plans/f/tasks/01-a.md").read_text())
        and "Status: resolved" not in Path("plans/f/tasks/01-a.md").read_text()):
    print("01 needs work-01-a.txt, which its Touches line does not allow\nSTATUS: done")
    sys.exit(0)
if agent == "feature-planner":
    if scenario.get("planner") == "widen":
        p = Path("plans/f/tasks/01-a.md")
        p.write_text(re.sub(r"(?m)^(Status: .*)$", r"\1\nTouches: work-01-a.txt", p.read_text(), count=1))
    elif scenario.get("planner") in ("late", "exit"):  # weaken the last check of 01's long check block
        p = Path("plans/f/tasks/01-a.md")
        lines = p.read_text().split("\n")
        last = max(i for i, line in enumerate(lines) if line == "exit 0")
        if scenario["planner"] == "late":
            del lines[last]
        else:
            lines[last] = "exit 1"
        p.write_text("\n".join(lines))
    elif scenario.get("planner") == "relax":
        p = Path("plans/f/commands.md")
        p.write_text("\n".join(l for l in p.read_text().splitlines() if not l.startswith("Smoke:")) + "\n")
    else:
        p = Path("plans/f/tasks/01-a.md")
        p.write_text(p.read_text() + "\nThe repair: this ticket also writes work-01-a.txt.\n")
    scenario["builder_noop"] = False
    (BASE / "scenario.json").write_text(json.dumps(scenario))
    print("REPAIRED: 01 may touch work-01-a.txt\nFOOTPRINT: unchanged\nKEPT: all")
    sys.exit(0)
sys.stdin = io.StringIO(prompt)
sys.argv = [str(BASE / "real_agent.py")] + sys.argv[1:]
runpy.run_path(str(BASE / "real_agent.py"), run_name="__main__")
'''


def wrapped(test, scenario):
    fx = Fixture(test, scenario)
    real = fx.fake_dir / "real_agent.py"
    real.write_text(fx.script.read_text(encoding="utf-8"), encoding="utf-8")
    fx.script.write_text(WRAPPER, encoding="utf-8")
    fx.start()
    return fx


def seen(fx):
    path = fx.fake_dir / "seen.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


ASKS = {"builder_asks": {"01-a.md": "user"}, "po_last": "ANSWER: USER"}


class AskUser(unittest.TestCase):
    def test_po_makes_the_final_call_and_it_is_logged_as_an_assumption(self):
        fx = wrapped(self, ASKS)
        done = fx.drive("--launcher", fx.fake(), SKYWRIGHTS_UNATTENDED="1", SKYWRIGHTS_ON_ASK_USER="po")
        self.assertEqual(done.returncode, 0, brief(done))
        self.assertTrue(wakes(done)[0].startswith("WAKE done: "), brief(done))
        self.assertIn("ASSUMPTION 01-a Use the cache module", done.stdout)
        self.assertIn("Assumed by the product owner in an unattended run", fx.read(T1))
        found = json.loads(fx.read(RESULT))
        self.assertEqual([a["ticket"] for a in found["assumptions"]], ["01-a"])
        self.assertEqual(found["repairs"], [])

    def test_a_po_that_still_says_user_stops(self):
        fx = wrapped(self, dict(ASKS, final="ANSWER: USER"))
        done = fx.drive("--launcher", fx.fake(), SKYWRIGHTS_UNATTENDED="1", SKYWRIGHTS_ON_ASK_USER="po")
        self.assertEqual(done.returncode, 10, brief(done))
        self.assertNotIn("Assumed by the product owner", fx.read(T1))


class Repair(unittest.TestCase):
    @slow
    def test_a_plan_gap_is_repaired_once_and_the_ticket_built_again(self):
        fx = wrapped(self, {"builder_noop": True})
        done = fx.drive("--launcher", fx.fake(), SKYWRIGHTS_UNATTENDED="1", SKYWRIGHTS_ON_REPAIR="allow", max_retries="1")
        self.assertEqual(done.returncode, 0, brief(done))
        self.assertTrue(wakes(done)[0].startswith("WAKE done: "), brief(done))
        self.assertIn("REPAIR-UNATTENDED 01", done.stdout)
        self.assertIn("plan(f): repair the plan", fx.repo.git("log", "--format=%s"))
        self.assertEqual(len(json.loads(fx.read(RESULT))["repairs"]), 1)

    def test_a_repair_that_relaxes_a_check_is_refused_and_undone(self):
        fx = wrapped(self, {"builder_noop": True, "planner": "relax"})
        done = fx.drive("--launcher", fx.fake(), SKYWRIGHTS_UNATTENDED="1", SKYWRIGHTS_ON_REPAIR="allow", max_retries="1")
        self.assertEqual(done.returncode, 12, brief(done))
        self.assertIn("REPAIR-REFUSED", done.stdout)
        self.assertIn("Smoke:", fx.read("plans/f/commands.md"))
        self.assertNotIn("repair the plan", fx.repo.git("log", "--format=%s"))

    def test_repair_max_must_be_a_number(self):
        self.assertEqual(stop_policy.settings(helpers.pack({"repair_max": "5"}))["repair_max"], 5)
        self.assertEqual(stop_policy.settings(helpers.pack({}))["repair_max"], 3)
        with self.assertRaises(ValueError):
            stop_policy.settings(helpers.pack({"repair_max": "many"}))


class Relaxes(unittest.TestCase):
    def diff(self, path, *lines):
        return "--- a/%s\n+++ b/%s\n@@ -1,3 +1,3 @@\n%s\n" % (path, path, "\n".join(lines))

    def test_what_relaxes(self):
        cases = {
            self.diff("plans/f/commands.md", "-Smoke: `make smoke`", "+Smoke: `true`"): "commands.md changes",
            self.diff("plans/f/commands.md", "+Floor: allow skip, reason: flaky"): "adds `Floor:",
            self.diff("plans/f/commands.md", "-Story S1: strict", "+Story S1: light"): "commands.md changes",
            self.diff("plans/f/tasks/01-a.md", " ```check", "-$ make test", " ```"): "removes `$ make test`",
            self.diff("plans/f/tasks/01-a.md", " ## Done when", "", "-- prints ok"): "removes",
            self.diff("plans/f/tasks/01-a.md", "+Check: none no command"): "adds `Check: none",
            self.diff("plans/f/tasks/01-a.md", "-Level: 3", "+Level: 2"): "removes `Level: 3`",
        }
        for diff, said in cases.items():
            self.assertIn(said, stop_policy.relaxes(diff, "f") or "", diff)

    def test_what_does_not(self):
        for diff in (self.diff("plans/f/tasks/01-a.md", "-Touches: src/a.py", "+Touches: src/a.py, tests/t.py"),
                     self.diff("plans/f/tasks/03-c.md", "+# New ticket", "+Touches: src/c.py"),
                     self.diff("plans/f/tasks/01-a.md", " ```check", "+$ make lint", " ```"),
                     self.diff("plans/f/tasks/01-a.md", "-Some prose.", "+Better prose.")):
            self.assertIsNone(stop_policy.relaxes(diff, "f"), diff)


if __name__ == "__main__":
    unittest.main()
