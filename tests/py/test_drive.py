"""The internal run loop (skywrights run is its only caller) runs the routine loop itself and wakes the
orchestrator with one WAKE line. A fixture repo as test_trust_drive.py builds one, a run started through
the pinned loader, then drive with a fake launcher script that acts per agent name."""

import contextlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

import helpers
from helpers import Repo

sys.path.insert(0, str(helpers.ROOT))
from skywrights.infra import envvars, runner

T1 = "plans/f/tasks/01-a.md"
T2 = "plans/f/tasks/02-b.md"
HANDOFF = ".skywrights/state/handoff-f.md"
LOG = ".skywrights/state/flow-f.log"
RESULT = ".skywrights/state/result-f.json"
PROGRESS_LOG = ".skywrights/state/progress-f.log"
TRUST = re.compile(r"^TRUST ([0-9a-f]{16}\.[0-9a-f]{16})$")
PYTHON = '"%s"' % sys.executable
COMMANDS = ("# Commands: f\n\n"
            "Build: `%s -c \"pass\"`\n"
            "Smoke: `%s -c \"pass\"`\n"
            "Test: `%s t.py`\n") % ((PYTHON,) * 3)

# The fake agent: started as `<python> <script> <agent> <model>` with the prompt on stdin, its stdout is the reply.
FAKE = r'''
import json, os, re, subprocess, sys
from pathlib import Path
BASE = Path(__file__).resolve().parent
agent, model = sys.argv[1], sys.argv[2]
prompt = sys.stdin.read()
scenario = json.loads((BASE / "scenario.json").read_text())
counts_path = BASE / "counts.json"
counts = json.loads(counts_path.read_text()) if counts_path.exists() else {}
def bump(key):
    counts[key] = counts.get(key, 0) + 1
    counts_path.write_text(json.dumps(counts))
    return counts[key]
bump(agent)
with open(str(BASE / "calls.jsonl"), "a") as handle:
    handle.write(json.dumps({"agent": agent, "prompt": prompt, "has_session": "session" in os.environ,
                             "has_trust": "trust" in os.environ}) + "\n")
def git(*a):
    subprocess.run(["git"] + list(a), check=True, stdout=subprocess.DEVNULL)
def open_ticket():
    for p in sorted(Path("plans/f/tasks").glob("*.md")):
        if "Status: resolved" not in p.read_text().splitlines()[:20]:
            return p
if agent == "ticket-builder":
    p = open_ticket()
    nth = bump("build:" + p.name)
    if scenario.get("builder_noop"):
        print("did nothing\nSTATUS: done")
    elif nth == 1 and p.name in scenario.get("builder_asks", {}):
        with open(str(p), "a") as handle:
            handle.write("\n## Ask: %s\n\nWhich way should this go?\n" % scenario["builder_asks"][p.name])
        git("add", "-A"); git("commit", "-qm", "ask")
        print("asking\nSTATUS: ask")
    else:
        if p.name == "01-a.md" and nth <= scenario.get("wrong_status", 0):
            p.write_text(re.sub(r"(?m)^Status: .*$", "Status: submitted", p.read_text()))
        else:
            p.write_text(re.sub(r"(?m)^Status: .*$", "Status: resolved", p.read_text()))
        Path("work-%s.txt" % p.stem).write_text("work\n")
        git("add", "-A"); git("commit", "-qm", "feat: " + p.stem)
        print("built\nSTATUS: done")
elif agent == "ticket-reviewer":
    if bump("review") in scenario.get("review_fails", []):
        print("not good\nREVIEW: FAIL")
    else:
        print("fine\nREVIEW: PASS")
elif agent == "flow-po":
    print("## Answer\n\n%s\n\n%s" % (scenario.get("po_answer", "Go ahead."), scenario.get("po_last", "ANSWER: GIVEN")))
elif agent == "flow-tester":
    print("tests written\nSTATUS: done")
else:
    print("## Answer\n\nok\n\nANSWER: GIVEN")
'''


class Failures(unittest.TestCase):
    """Review findings of round 2: any failure still ends in one WAKE line and a handoff, and every wait is bounded."""

    def driver(self, top, **kw):
        from skywrights.commands import run_loop as drive

        return drive.Driver("f", top, kw.get("runner"), kw.get("launcher"), helpers.pack({"trust": "a.b", "session": "s"}))

    def run_quiet(self, driver):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = driver.run()
        return code, out.getvalue().splitlines()

    def test_the_handoff_reads_where_the_run_stands_without_the_removed_status_command(self):
        with tempfile.TemporaryDirectory() as outer:
            driver = self.driver(Path(outer).resolve())
            with unittest.mock.patch("skywrights.commands.run_loop.scripts_folder", return_value=Path(outer) / "no-scripts"):
                stands = driver.stands()
            self.assertTrue(stands)
            self.assertNotIn("unknown command", stands)

    def test_an_unexpected_error_still_gives_one_stop_wake_and_a_handoff(self):
        with tempfile.TemporaryDirectory() as outer:
            driver = self.driver(Path(outer).resolve())
            driver.stands = lambda: "table"

            def boom():
                raise RuntimeError("disk on fire")

            driver.loop = boom
            code, lines = self.run_quiet(driver)
            self.assertEqual(code, 0)
            found = [line for line in lines if line.startswith("WAKE ")]
            self.assertEqual(len(found), 1)
            self.assertTrue(found[0].startswith("WAKE stop: the run failed: RuntimeError: disk on fire"), found)
            self.assertIn("the run failed", driver.handoff.read_text(encoding="utf-8"))

    def test_an_interrupt_gives_a_stop_wake(self):
        with tempfile.TemporaryDirectory() as outer:
            driver = self.driver(Path(outer).resolve())
            driver.stands = lambda: "table"

            def stop():
                raise KeyboardInterrupt()

            driver.loop = stop
            code, lines = self.run_quiet(driver)
            self.assertEqual(code, 0)
            self.assertEqual(len([line for line in lines if line.startswith("WAKE stop: the run failed")]), 1)

    def test_a_handoff_that_cannot_be_written_still_prints_trust_and_the_wake(self):
        with tempfile.TemporaryDirectory() as outer:
            driver = self.driver(Path(outer).resolve())

            def nothing():
                raise OSError("read-only")

            driver.write_handoff = nothing
            driver.loop = lambda: (_ for _ in ()).throw(RuntimeError("x"))
            code, lines = self.run_quiet(driver)
            self.assertEqual(code, 0)
            self.assertEqual(lines[0], "TRUST a.b")
            self.assertEqual(len([line for line in lines if line.startswith("WAKE ")]), 1)
            self.assertIn("handoff not written", lines[-1])

    def test_a_short_scout_line_is_an_unknown_wake(self):
        from skywrights.commands import run_loop as drive

        with tempfile.TemporaryDirectory() as outer:
            driver = self.driver(Path(outer).resolve())
            driver.call = lambda *args, **kw: ["SCOUT 1 flow-scout"]
            with self.assertRaises(drive.Wake) as caught:
                driver.scouts()
            self.assertEqual(caught.exception.reason, "unknown")

    def test_a_scout_target_outside_the_repo_is_refused(self):
        from skywrights.commands import run_loop as drive

        with tempfile.TemporaryDirectory() as outer:
            top = Path(outer).resolve() / "top"
            top.mkdir()
            driver = self.driver(top)
            target = Path(outer).resolve() / "evil.txt"
            driver.call = lambda *args, **kw: ["SCOUT 1 flow-scout %s" % target] if args == ("scouts",) else ["p"]
            driver.start_all = lambda jobs: ["reply"]
            with self.assertRaises(drive.Wake) as caught:
                driver.scouts()
            self.assertEqual(caught.exception.reason, "stop")
            self.assertFalse(target.exists())

    def test_a_hung_conductor_call_ends_in_a_stop_wake(self):
        from skywrights.commands import run_loop as drive

        with tempfile.TemporaryDirectory() as outer:
            top = Path(outer).resolve()
            hung = top / "hung.py"
            hung.write_text("import time\ntime.sleep(60)\n", encoding="utf-8")
            driver = self.driver(top, runner=hung)
            driver.call_timeout = 1
            with self.assertRaises(drive.Wake) as caught:
                driver.call("next")
            self.assertEqual(caught.exception.reason, "stop")
            self.assertEqual(caught.exception.reason, "stop")

    def test_a_call_slower_than_the_old_1800_seconds_share_waits_inside_the_gate_timeout(self):
        from skywrights.commands import run_loop as drive

        with tempfile.TemporaryDirectory() as outer:
            top = Path(outer).resolve()
            driver = self.driver(top, runner=top / "none.py")
            self.assertEqual(driver.call_timeout, 5700)  # the default is above the old 1800
            waits = []

            def patient(wait, seconds):  # the conductor answers after 3000 seconds: past 1800, inside 5700
                waits.append(seconds)
                if seconds < 3000:
                    raise subprocess.TimeoutExpired("flow-trust.py", seconds)
                return "TRUST 0123456789abcdef.0123456789abcdef\nDONE x\n", ""

            driver.patient = patient
            driver.stands = lambda: "table"
            with unittest.mock.patch.object(drive.subprocess, "Popen"):
                self.assertEqual(driver.call("next"), ["DONE x"])
            driver.call_timeout = 2100
            with self.assertRaises(drive.Wake) as caught:
                driver.call("next")
            self.assertEqual(waits, [5700, 2100])
            self.assertEqual(caught.exception.reason, "stop")
            self.assertIn("did not answer in 2100 seconds", caught.exception.text)

    def test_call_timeout_is_three_gate_timeouts_and_five_minutes(self):
        from skywrights.commands import run_loop as drive

        self.assertEqual(drive.call_timeout(helpers.pack({})), 5700)
        self.assertEqual(drive.call_timeout(helpers.pack({"gate_timeout": "10"})), 2100)
        self.assertEqual(drive.call_timeout(helpers.pack({"gate_timeout": "0"})), 5700)
        for bad in ("abc", "1.5"):
            with self.assertRaises(ValueError, msg=bad):
                drive.call_timeout(helpers.pack({"gate_timeout": bad}))

    def test_each_depth_option_makes_a_depth_call_before_the_loop_and_a_refusal_does_not_end_the_run(self):
        from skywrights.commands import run_loop as drive

        with tempfile.TemporaryDirectory() as outer:
            driver = drive.Driver("f", Path(outer).resolve(), None, None, helpers.pack({"trust": "a.b", "session": "s"}),
                                  depths=["s1 lighten one reason", "s2 remove second-reviewer two"])
            driver.stands = lambda: "table"
            calls = []
            answers = iter(["DEPTH s1 strict->light one reason", "DEPTH-REFUSED s2 strict->strict floor x: two"])
            driver.call = lambda *args, **kw: calls.append(args) or [next(answers)]
            driver.loop = lambda: calls.append("loop") or (_ for _ in ()).throw(drive.Wake("done", "end", "DONE"))
            code, lines = self.run_quiet(driver)
            self.assertEqual(calls, [("depth", "s1", "lighten", "one", "reason"),
                                     ("depth", "s2", "remove", "second-reviewer", "two"), "loop"])
            self.assertIn("DEPTH s1 strict->light one reason", lines)
            self.assertIn("DEPTH-REFUSED s2 strict->strict floor x: two", lines)
            self.assertEqual(len([l for l in lines if l.startswith("WAKE done")]), 1)

    def test_a_stop_from_a_depth_call_is_a_wake(self):
        from skywrights.commands import run_loop as drive

        with tempfile.TemporaryDirectory() as outer:
            driver = drive.Driver("f", Path(outer).resolve(), None, None, helpers.pack({"trust": "a.b", "session": "s"}),
                                  depths=["nosuch lighten why"])
            driver.stands = lambda: "table"
            driver.call = lambda *args, **kw: ["STOP usage: depth ..."]
            driver.loop = lambda: self.fail("the loop must not start")
            code, lines = self.run_quiet(driver)
            self.assertTrue([l for l in lines if l.startswith("WAKE stop:")], lines)

    def test_agents_of_one_step_share_one_deadline(self):
        from skywrights.commands import run_loop as drive

        class Slow:
            name = "slow"

            def command(self, agent, prompt, top, reply):
                return [sys.executable, "-c", "import time; time.sleep(2)"]

            def reply(self, done, reply):
                return done.stdout

        with tempfile.TemporaryDirectory() as outer:
            driver = drive.Driver("f", Path(outer).resolve(), None, Slow(),
                                  helpers.pack({"trust": "a.b", "session": "s", "agent_timeout": "3"}))
            self.assertEqual(len(driver.start_all([("a", "x")] * 2)), 2)

    def test_the_loop_has_a_ceiling_on_conductor_calls(self):
        from skywrights.commands import run_loop as drive

        with tempfile.TemporaryDirectory() as outer:
            driver = self.driver(Path(outer).resolve())
            driver.call = lambda *args, **kw: ["TEST 1 a"]
            driver.agent_step = lambda *args, **kw: None
            old, drive.MAX_CALLS = getattr(drive, "MAX_CALLS", None), 5
            try:
                with self.assertRaises(drive.Wake) as caught:
                    driver.loop()
            finally:
                drive.MAX_CALLS = old
            self.assertEqual(caught.exception.reason, "stop")


class Fixture:
    def __init__(self, test, scenario=None, **extra):
        self.test = test
        self.extra = extra
        self.repo = Repo()
        test.addCleanup(self.repo.close)
        self.runner = self.repo.path("scripts/flow-trust.py")
        shutil.copy(str(helpers.ROOT / "scripts" / "flow-trust.py"), str(self.runner))
        for folder in ("guides", "agents"):
            shutil.copytree(str(helpers.ROOT / folder), str(self.repo.path(".skywrights/" + folder)))
        self.repo.path(".claude/agents").mkdir(parents=True)
        for role in sorted((helpers.ROOT / "agents").glob("*.md")):
            shutil.copy(str(role), str(self.repo.path(".claude/agents/" + role.name)))
        shutil.copytree(str(helpers.ROOT / "skills" / "skywrights"), str(self.repo.path(".claude/skills/skywrights")))
        self.repo.path("plans/f/commands.md").write_text(COMMANDS, encoding="utf-8")
        self.repo.path("t.py").write_text("assert 1 + 1 == 2\nprint('TAP version 13\\nok 1\\n1..1')\n", encoding="utf-8")
        self.repo.path(".gitignore").write_text(".skywrights/state/\n__pycache__/\n", encoding="utf-8")
        self.fake_dir = Path(tempfile.mkdtemp(prefix="fake-agent-"))
        test.addCleanup(shutil.rmtree, str(self.fake_dir), True)
        self.script = self.fake_dir / "fake_agent.py"
        self.script.write_text(FAKE, encoding="utf-8")
        self.scenario(**(scenario or {}))
        self.homes = {}
        for name in ("CLAUDE_HOME", "AGENTS_HOME", "SKYWRIGHTS_HOME"):
            folder = tempfile.TemporaryDirectory()
            test.addCleanup(folder.cleanup)
            self.homes[name] = folder.name
        self.repo.commit("layout")
        self.digest = "new"
        self.token = None

    def scenario(self, **values):
        (self.fake_dir / "scenario.json").write_text(json.dumps(values), encoding="utf-8")

    def counts(self):
        path = self.fake_dir / "counts.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def calls(self):
        path = self.fake_dir / "calls.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def env(self, **extra):
        env = helpers.clean_environ()
        env.update(self.homes)
        env["invoke"] = "/skywrights"
        env.update(self.extra)
        env.update(extra)
        return helpers.pack(env)

    def start(self):
        env = self.env(trust="new")
        done = subprocess.run([sys.executable, "-I", "-c", runner.LOADER, str(self.runner.resolve()),
                               runner.PIN, "f", "start"], cwd=str(self.repo.dir), env=helpers.pack(env),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        lines = done.stdout.splitlines()
        self.test.assertTrue(lines and TRUST.match(lines[0]), (lines, done.stderr))
        self.digest = TRUST.match(lines[0]).group(1)
        self.test.assertTrue(lines[1].startswith("OK "), lines)
        self.token = lines[1].split()[1]

    def drive(self, *args, remove=(), **env):
        full = self.env(trust=self.digest, session=self.token, **env)
        for key in remove:
            envvars.drop(key, environ=full)
        return subprocess.run([sys.executable, str(Path(__file__).with_name("drive_entry.py")), "f"] + list(args),
                              cwd=str(self.repo.dir), env=full, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, timeout=300)

    def fake(self):
        return "fake:%s" % self.script

    def read(self, rel):
        return self.repo.path(rel).read_text(encoding="utf-8")


SLEEPY = FAKE.replace("bump(agent)\n", 'bump(agent)\nif agent == "ticket-builder":\n'
                      '    import time\n    time.sleep(scenario.get("builder_sleep", 0))\n', 1)


def wakes(done):
    return [line for line in done.stdout.splitlines() if line.startswith("WAKE ")]


def brief(done):
    return "exit %s\nstdout tail: %s\nstderr head: %s" % (done.returncode, done.stdout[-900:], done.stderr[:400])


class Runs(unittest.TestCase):
    def run_drive(self, scenario=None, **env):
        fx = Fixture(self, scenario)
        fx.start()
        return fx, fx.drive("--launcher", fx.fake(), **env)

    def one_wake(self, fx, done, reason, ci=False):
        """Exactly one WAKE line, of this reason, last, right after a TRUST line; the handoff file holds both."""
        self.assertEqual(done.returncode, 0, brief(done))
        found = wakes(done)
        self.assertEqual(len(found), 1, brief(done))
        self.assertTrue(found[0].startswith("WAKE %s: " % reason), found)
        lines = done.stdout.rstrip("\n").splitlines()
        self.assertEqual(lines[-1], found[0])
        match = TRUST.match(lines[-2])
        self.assertIsNotNone(match, lines[-3:])
        text = fx.read(HANDOFF)
        self.assertIn(found[0], text)
        self.assertIn("## Resume\n\nskywrights run %s--launcher %s --resume f\n" % ("--ci " if ci else "", shlex.quote(fx.fake())),
                      text)  # the run's launcher is repeated
        self.assertNotIn(fx.token, text)
        return found[0]

    def test_done_gives_one_wake_and_resolves_both_tickets(self):
        """The one run that ends in done (per-ticket reviews, a slow builder with progress lines, SKYWRIGHTS_UNATTENDED=1):
        what the wake, the tickets, the agents' environment and prompts, the result file, the evaluation and the
        progress log each say."""
        fx = Fixture(self, {"builder_sleep": 3})
        fx.script.write_text(SLEEPY, encoding="utf-8")
        fx.start()
        done = fx.drive("--launcher", fx.fake(), review="ticket", progress="1", SKYWRIGHTS_UNATTENDED="1")
        self.one_wake(fx, done, "done", ci=True)  # SKYWRIGHTS_UNATTENDED=1 resumes with --ci
        for ticket in (T1, T2):
            self.assertIn("Status: resolved", fx.read(ticket))
        self.assertEqual(fx.counts().get("ticket-builder"), 2, fx.counts())
        self.assertGreaterEqual(fx.counts().get("ticket-reviewer", 0), 2, fx.counts())
        reply = fx.repo.path(".skywrights/state/flow-review-f.txt")
        self.assertIn("REVIEW: PASS", reply.read_text(encoding="utf-8"))
        if os.name != "nt":
            self.assertEqual(reply.stat().st_mode & 0o077, 0)
        self.assertTrue(fx.calls())
        for call in fx.calls():
            self.assertFalse(call["has_session"] or call["has_trust"], call["agent"])
            if call["agent"] != "flow-scout":
                self.assertRegex(call["prompt"], r"^Read \S+\.md in full \(its sha256 is [0-9a-f]{64}\) and follow it "
                                                 r"as your whole prompt\.\s*$")
        found = json.loads(fx.read(RESULT))
        self.assertEqual(found["schema"], 1)
        self.assertEqual(found["reason"], "done")
        self.assertEqual(found["exit_code"], 0)
        self.assertEqual([(t["num"], t["status"]) for t in found["tickets"]], [("01", "resolved"), ("02", "resolved")])
        self.assertTrue(found["line"].startswith("DONE"), found)
        text = fx.read(RESULT)
        self.assertNotIn(fx.token, text)
        self.assertNotIn(fx.digest, text)
        self.assertNotIn("session", text)
        self.assertEqual(found["eval"], ".skywrights/state/eval/f/eval.json", found)
        self.assertTrue(fx.repo.path(found["eval"]).is_file(), found)
        self.assertEqual(fx.repo.porcelain(), "")
        printed = [line for line in done.stdout.splitlines() if line.startswith("PROGRESS ")]
        self.assertGreaterEqual(len([line for line in printed if " ticket 01 build " in line]), 2, brief(done))
        log = fx.read(PROGRESS_LOG).splitlines()
        self.assertEqual(printed, [line.split(" ", 1)[1] for line in log if " PROGRESS " in line])
        self.assertEqual(log[-1].split(" ", 1)[1], wakes(done)[0])
        self.assertRegex(log[-1], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ WAKE done: ")

    def test_a_reviewer_fail_is_rebuilt_and_still_one_wake(self):
        fx, done = self.run_drive({"review_fails": [1]}, review="ticket")  # judges a per-ticket rebuild
        self.one_wake(fx, done, "done")
        self.assertEqual(fx.counts().get("build:01-a.md"), 2, fx.counts())

    def test_a_po_question_is_answered_without_a_wake(self):
        fx, done = self.run_drive({"builder_asks": {"01-a.md": "po"}, "po_answer": "Use the cache module."})
        self.one_wake(fx, done, "done")
        self.assertEqual(fx.counts().get("flow-po"), 1, fx.counts())
        self.assertEqual(fx.counts().get("build:01-a.md"), 2, fx.counts())
        self.assertIn("Use the cache module.", fx.read(T1))

    def test_a_user_question_gives_one_ask_user_wake(self):
        fx, done = self.run_drive({"builder_asks": {"01-a.md": "user"}, "po_last": "ANSWER: USER"})
        self.one_wake(fx, done, "ask-user")
        found = json.loads(fx.read(RESULT))  # without --exit-codes the run still exits 0
        self.assertEqual(found["reason"], "ask-user")
        self.assertEqual(found["exit_code"], 0)

    def test_a_builder_that_never_resolves_gives_one_stop_wake_with_the_reason(self):
        fx, done = self.run_drive({"builder_noop": True}, max_retries="1")
        wake = self.one_wake(fx, done, "stop")
        self.assertIn("01-a is still unresolved", wake)
        self.assertIn("STOP 01-a is still unresolved", fx.read(HANDOFF))


class Hardening(unittest.TestCase):
    """Review findings of round 1: what drive runs or reads outside the pinned runner, and what it waits for."""

    def test_the_status_table_script_runs_isolated_without_the_session_or_trust(self):
        fx = Fixture(self)
        fx.start()
        seen = fx.fake_dir / "status-env.json"
        fx.repo.path("scripts/flow-status.py").write_text(
            "import json, os, sys\nopen(%r, 'w').write(json.dumps({'env': sorted(os.environ), "
            "'isolated': sys.flags.isolated}))\nprint('table')\n" % str(seen), encoding="utf-8")
        fx.repo.commit("plant flow-status")
        done = fx.drive("--launcher", fx.fake())
        self.assertEqual(done.returncode, 0, brief(done))
        found = json.loads(seen.read_text(encoding="utf-8"))
        self.assertNotIn("session", found["env"])
        self.assertNotIn("trust", found["env"])
        self.assertEqual(found["isolated"], 1)

    def test_followups_outside_the_repo_are_not_read(self):
        from skywrights.commands import run_loop as drive

        with tempfile.TemporaryDirectory() as outer:
            top = Path(outer) / "top"
            (top / "plans" / "f").mkdir(parents=True)
            (Path(outer) / "plans" / "f").mkdir(parents=True)
            (Path(outer) / "plans" / "f" / "followups.md").write_text("SECRET", encoding="utf-8")
            (Path(outer) / "real.md").write_text("SECRET", encoding="utf-8")
            (top / "plans" / "f" / "followups.md").symlink_to(Path(outer) / "real.md")
            for environ in ({"dir": "../plans"}, {"dir": str(Path(outer) / "plans")}, {}):
                env = helpers.pack(dict(environ, trust="a.b", session="s"))
                self.assertEqual(drive.Driver("f", top.resolve(), None, None, env).followups(), "none", environ)

    def test_a_damaged_resume_section_is_rebuilt(self):
        from skywrights.commands import run_loop as drive

        with tempfile.TemporaryDirectory() as outer:
            top = Path(outer).resolve()
            driver = drive.Driver("f", top, None, None, helpers.pack({"trust": "old", "session": "s"}))
            driver.stands = lambda: "table"
            driver.write_resume()
            driver.handoff.write_text("# Handoff: f\n\nedited by hand\n", encoding="utf-8")
            driver.digest = "new"
            driver.write_resume()
            self.assertIn("skywrights run --resume f", driver.handoff.read_text(encoding="utf-8"))

    def test_a_hung_agent_ends_in_a_time_wake_and_is_killed(self):
        from skywrights.commands import run_loop as drive

        class Hung:
            name = "hung"

            def command(self, agent, prompt, top, reply):
                return [sys.executable, "-c", "import time; time.sleep(60)"]

            def reply(self, done, reply):
                return done.stdout

        with tempfile.TemporaryDirectory() as outer:
            top = Path(outer).resolve()
            driver = drive.Driver("f", top, None, Hung(),
                                  helpers.pack({"trust": "a.b", "session": "s", "agent_timeout": "1"}))
            with self.assertRaises(drive.Wake) as caught:
                driver.start_all([("ticket-builder", "x")])
            self.assertEqual(caught.exception.reason, "time")


class Classify(unittest.TestCase):
    """The function that turns a conductor line into a wake reason, or None for a routine step."""

    def reason(self, line):
        from skywrights.commands import run_loop as drive

        found = drive.wake_for(line, "f")
        return found[0] if found else None

    def test_routine_lines_do_not_wake(self):
        for line in ("BUILD plans/f/tasks/01-a.md 01 abc", "REVIEW plans/f/tasks/01-a.md 01 abc",
                     "REVIEW plans/f/tasks/01-a.md 01 abc pair", "REVIEW plans/f all abc",
                     "ASK po plans/f/tasks/01-a.md 01 abc", "TEST plans/f abc"):
            self.assertIsNone(self.reason(line), line)

    def test_done_and_handoff(self):
        self.assertEqual(self.reason("DONE f is complete: 2 ticket(s)"), "done")
        self.assertEqual(self.reason("HANDOFF /skywrights f 1234.5678"), "handoff")

    def test_stops_by_their_text(self):
        self.assertEqual(self.reason("STOP 01-a is still unresolved"), "stop")
        self.assertEqual(self.reason("STOP 01-a asks you: which way. answer it at the end"), "ask-user")
        self.assertEqual(self.reason("STOP fix the plan (replan-prompt repair), not the build"), "replan")

    def test_lane_words_and_wait(self):
        self.assertEqual(self.reason("WAIT 1,2"), "waiting")
        self.assertEqual(self.reason("BUILD plans/f/tasks/01-a.md 01 abc 1"), "lanes")
        self.assertEqual(self.reason("REVIEW plans/f/tasks/01-a.md 01 abc 2"), "lanes")
        self.assertEqual(self.reason("ASK po plans/f/tasks/01-a.md 01 abc 1"), "lanes")

    def test_anything_else_is_unknown(self):
        self.assertEqual(self.reason("BANANA 1 2"), "unknown")
        self.assertEqual(self.reason(""), "unknown")


if __name__ == "__main__":
    unittest.main()
