"""The build check pipeline: stub checks for the order, the first failure and the notes, and each real
check class once against a throwaway repo."""

import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

import helpers

sys.path.insert(0, str(helpers.ROOT))
from skywrights.infra import git  # the package under test, from this checkout
from skywrights.conductor import buildchecks, gatenote, guards, ruledchecks, testfirst
from skywrights.conductor.errors import Stop

T1 = "plans/f/tasks/01-a.md"
FENCE = "```"


def py(code):
    return '"%s" -c "%s"' % (sys.executable, code)


class Stub:
    def __init__(self, name, source=None, notes=(), ran=None):
        self.name, self.source, self.notes, self.ran = name, source, list(notes), ran

    def run(self, c):
        self.ran.append(self.name)
        if self.source:
            return self.source, "report of %s" % self.name, []
        return None, "", list(self.notes)


class Handle:
    """The parts of the conductor a check reads, over a throwaway repo."""

    def __init__(self, base, gate_on=True, quick=False):
        self.scripts = Path("scripts")
        self.feature = "f"
        self.plan = Path("plans") / "f"
        self.commands = self.plan / "commands.md"
        self.gate_timeout = 1
        self.gate_on = gate_on
        self.quick = quick
        self.checks_ran = False
        self.st = {"ticket": T1, "num": "01", "base": base}
        self.events = []
        self.saved = []

    def get(self, key, default=""):
        return self.st.get(key, default)

    def checkpointing(self):
        return False

    def log(self, event):
        self.events.append(event)

    def save(self):
        self.saved.append(True)

    def ticket_name(self):
        return "01-a"

    def ticket(self):
        return T1

    def at(self, path):
        return Path(path)

    def fast(self):
        return False

    def gate_quick(self):
        return self.quick

    def ticket_at_base(self):
        return git.show_text("%s:%s" % (self.get("base"), T1))


class Pipeline(unittest.TestCase):
    def test_runs_in_order_and_collects_notes(self):
        ran = []
        checks = [Stub("a", notes=["n1"], ran=ran), Stub("b", ran=ran), Stub("c", notes=["n2", "n3"], ran=ran)]
        self.assertEqual(buildchecks.run(object(), checks), (None, "", ["n1", "n2", "n3"]))
        self.assertEqual(ran, ["a", "b", "c"])

    def test_stops_at_the_first_failure_without_notes(self):
        ran = []
        checks = [Stub("a", notes=["n1"], ran=ran), Stub("b", source="floor guard", ran=ran),
                  Stub("c", source="done when", ran=ran)]
        self.assertEqual(buildchecks.run(object(), checks), ("floor guard", "report of b", []))
        self.assertEqual(ran, ["a", "b"])

    def names(self, gate_on, gate=True):
        c = Handle("HEAD", gate_on=gate_on)
        return [type(check).__name__ for check in buildchecks.pipeline(c, gate=gate)]

    def test_the_full_pipeline(self):
        self.assertEqual(self.names(True), ["Gate", "FloorGuard", "Footprint", "DoneWhen", "TicketAcceptance", "TestFirst"])

    def test_the_batch_pipeline_has_no_gate(self):
        self.assertEqual(self.names(True, gate=False), ["FloorGuard", "Footprint", "DoneWhen", "TicketAcceptance", "TestFirst"])

    def test_gate_off_runs_only_the_guard_and_the_footprint(self):
        self.assertEqual(self.names(False), ["FloorGuard", "Footprint"])
        self.assertEqual(self.names(False, gate=False), ["FloorGuard", "Footprint"])


class RealChecks(unittest.TestCase):
    def setUp(self):
        self.repo = helpers.Repo(local=False)
        self.here = os.getcwd()
        os.chdir(str(self.repo.dir))
        env = helpers.clean_environ()
        self.env = mock.patch.dict(os.environ, helpers.pack(env), clear=True)
        self.env.start()

    def tearDown(self):
        self.env.stop()
        os.chdir(self.here)
        self.repo.close()

    def ticket(self, header="", done_when=""):
        path = self.repo.path(T1)
        text = path.read_text(encoding="utf-8").replace("Test first: no\n", "Test first: no\n" + header)
        text = text.replace("- x\n", "- x\n\n" + done_when)
        path.write_text(text, encoding="utf-8")

    def test_first_yes(self):
        path = self.repo.path(T1)
        path.write_text(path.read_text(encoding="utf-8").replace("Test first: no", "Test first: yes"),
                        encoding="utf-8")

    def commands(self, test=None, quick=None):
        lines = ["# Commands: f", ""]
        if test:
            lines.append("Test: `%s`" % test)
        if quick:
            lines.append("Quick: `%s`" % quick)
        self.repo.path("plans/f/commands.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    def base(self):
        if self.repo.porcelain():
            self.repo.commit("plan")
        return Handle(self.repo.head())

    def work(self, rel, message="work"):
        self.repo.path(rel).parent.mkdir(parents=True, exist_ok=True)
        self.repo.path(rel).write_text("x\n", encoding="utf-8")
        self.repo.commit(message)

    def test_managed_completion_requires_the_ticket_mapping_after_tester_repairs(self):
        path = "plans/f/acceptance/test_missing.py"
        self.ticket(header="Acceptance: `%s %s`\n" % (py("raise SystemExit(1)"), path))
        c = self.base()
        c.all = {"delivery_id": "managed", "accept_ruled": "01"}
        c.scheduler = mock.Mock()
        end = c.scheduler().end
        end.acceptance_command.return_value = ""
        end.acceptance_folder.return_value = "plans/f/acceptance/"
        final = buildchecks.ticket_behavior(final=True)["ticket-acceptance"]
        with self.assertRaisesRegex(Stop, "no Acceptance command"):
            final.run(c)
        end.acceptance_command.return_value = py("pass")
        end.tests_due.return_value = True
        with self.assertRaisesRegex(Stop, "no committed tests"):
            final.run(c)
        end.tests_due.return_value = False
        self.assertIsNone(buildchecks.TicketAcceptance().run(c)[0])
        with self.assertRaisesRegex(Stop, "paths are missing"):
            final.run(c)
        self.work(path)
        self.assertIsNone(buildchecks.TicketAcceptance().run(c)[0])
        self.assertEqual(final.run(c)[0], "acceptance tests")

    def test_gate_full_and_quick(self):
        self.commands(test=py("import sys; sys.exit(1)"), quick=py("pass"))
        c = self.base()
        source, report, notes = buildchecks.Gate().run(c)
        self.assertEqual((source, notes), ("gate (full)", []))
        self.assertIn("Test failed", report)
        self.assertRegex(c.events[0], r"^GATE-TIME Test=\d+$")  # how long the gate's Test took, in seconds
        self.assertEqual(c.events[1:], ["GATE-FULL", "GATE-FAIL"])
        c.quick, c.events = True, []
        self.assertEqual(buildchecks.Gate().run(c), (None, "", []))
        self.assertRegex(c.events[0], r"^GATE-TIME Quick=\d+$")
        self.assertEqual(c.events[1:], ["GATE-QUICK", "GATE-PASS"])

    def test_gate_records_what_passed_and_a_failure_clears_it(self):
        self.commands(test=py("pass"), quick=py("pass"))
        c = self.base()
        head = self.repo.head()
        self.assertEqual(buildchecks.Gate(quick=False).run(c)[0], None)
        self.assertEqual(c.st["gate_at"], "full " + head)
        self.assertIn("ran the whole Test command (`%s`) at commit %s and it passed" % (py("pass"), head[:12]),
                      gatenote.gate_note(c, head))
        self.assertIn("did not pass the whole Test command at commit %s" % ("0" * 12),
                      gatenote.gate_note(c, "0" * 40))
        self.assertEqual(buildchecks.Gate(quick=True).run(c)[0], None)
        self.assertEqual(c.st["gate_at"], "quick " + head)
        self.assertIn("did not pass the whole Test command at commit %s" % head[:12], gatenote.gate_note(c, head))
        self.commands(test=py("import sys; sys.exit(1)"))
        self.assertEqual(buildchecks.Gate(quick=False).run(c)[0], "gate (full)")
        self.assertEqual(c.st["gate_at"], "")
        self.assertIn("did not pass", gatenote.gate_note(c, head))
        c.gate_on = False
        self.assertIn("gate is off for this run", gatenote.gate_note(c, head))

    def test_floor_guard(self):
        c = self.base()
        self.work("work.txt")
        self.assertEqual(buildchecks.FloorGuard().run(c)[0], None)
        self.assertEqual(c.events, ["GUARD-PASS"])
        self.repo.path("plans/f/tasks/02-b.md").write_text("changed\n", encoding="utf-8")
        self.repo.commit("edit another ticket")
        c.events = []
        source, report, notes = buildchecks.FloorGuard().run(c)
        self.assertEqual((source, notes), ("floor guard", []))
        self.assertIn("02-b.md", report)
        self.assertEqual(c.events, ["GUARD-FAIL"])

    def test_footprint(self):
        self.ticket("Touches: src/\n")
        c = self.base()
        self.work("src/a.txt")
        self.assertEqual(buildchecks.Footprint().run(c), (None, "", []))
        self.assertEqual(c.events, ['CHANGED ["src/a.txt"]', "FOOTPRINT-PASS"])
        self.work("other.txt")
        c.events = []
        source, report, notes = buildchecks.Footprint().run(c)
        self.assertEqual(source, "footprint check")
        self.assertIn("outside the ticket's `Touches:` line (src/): other.txt", report)
        self.assertEqual(c.events, ['CHANGED ["other.txt", "src/a.txt"]', "FOOTPRINT-FAIL"])

    def test_one_extra_file_named_in_the_answer_passes_for_the_reviewer_to_judge(self):
        self.ticket("Touches: src/\n")
        c = self.base()
        self.work("src/a.txt")
        self.work("setup.cfg")
        with open(T1, "a", encoding="utf-8") as handle:
            handle.write("\nExtra file: `setup.cfg` - the new module has to be registered there\n")
        self.repo.commit("answer")
        source, report, notes = buildchecks.Footprint().run(c)
        self.assertIsNone(source)
        self.assertEqual(c.events, ['CHANGED ["setup.cfg", "src/a.txt"]', "FOOTPRINT-EXTRA"])
        self.assertIn("`setup.cfg` (the new module has to be registered there)", notes[0])
        self.work("other.txt")  # a second one is not passed
        c.events = []
        self.assertEqual(buildchecks.Footprint().run(c)[0], "footprint check")

    def test_an_extra_file_line_inside_a_bullet_counts_too(self):
        self.ticket("Touches: src/\n")
        c = self.base()
        self.work("src/a.txt")
        self.work("setup.cfg")
        with open(T1, "a", encoding="utf-8") as handle:
            handle.write("\n- **Extra file:** `setup.cfg` - the new module has to be registered there\n")
        self.repo.commit("answer")
        source, report, notes = buildchecks.Footprint().run(c)
        self.assertIsNone(source)
        self.assertEqual(c.events, ['CHANGED ["setup.cfg", "src/a.txt"]', "FOOTPRINT-EXTRA"])

    def test_footprint_without_touches_logs_only_what_changed(self):
        c = self.base()
        self.work("other.txt")
        self.assertEqual(buildchecks.Footprint().run(c), (None, "", []))
        self.assertEqual(c.events, ['CHANGED ["other.txt"]'])

    def test_done_when(self):
        self.ticket(done_when=FENCE + "check\n$ " + py("print('hi')") + "\nprints hi\n" + FENCE + "\n")
        c = self.base()
        self.assertEqual(buildchecks.DoneWhen().run(c),
                         (None, "", ["the conductor ran 1 Done when check(s) and all passed"]))
        self.assertTrue(c.checks_ran)
        self.assertEqual(c.events, ["DONEWHEN-PASS"])

    def test_done_when_fails_and_skips(self):
        self.ticket(done_when=FENCE + "check\n$ " + py("print('no')") + "\nprints hi\n" + FENCE + "\n")
        c = self.base()
        source, report, notes = buildchecks.DoneWhen().run(c)
        self.assertEqual((source, notes), ("done when", []))
        self.assertTrue(report)
        self.assertEqual(c.events, ["DONEWHEN-FAIL"])
        self.repo.path(T1).write_text(helpers.ticket_text("A", "open", "—"), encoding="utf-8")
        c = self.base()
        self.assertEqual(buildchecks.DoneWhen().run(c),
                         (None, "", ["the conductor ran no Done when checks: the ticket has no check block"]))
        self.assertFalse(c.checks_ran)
        self.assertEqual(c.events, ["DONEWHEN-SKIP"])

    def test_an_acceptance_check_is_referred_while_the_tester_owes_a_ruling(self):
        failing = py("print('Ran 2 tests'); import sys; sys.exit(1)")
        self.repo.path("plans/f/commands.md").write_text("# Commands: f\n\nAcceptance: `%s`\n" % failing,
                                                         encoding="utf-8")
        self.ticket(done_when=FENCE + "check\n$ " + failing + "\nprints OK\n" + FENCE + "\n")
        c = self.base()
        self.assertEqual(buildchecks.DoneWhen().run(c)[0], "done when")  # no ruling: a plain failure
        c = self.base()
        c.all = {"accept_rulings": "RULING: TEST WRONG for test_x"}
        source, _, notes = buildchecks.DoneWhen().run(c)
        self.assertIsNone(source)
        self.assertIn("REFERRED (conductor)", notes[0])
        self.assertEqual(c.events, ["DONEWHEN-REFERRED 1"])
        c = self.base()
        c.all = {"accept_rulings": ""}  # the tester changed the tests: judged again
        self.assertEqual(buildchecks.DoneWhen().run(c)[0], "done when")

    def test_only_exact_suite_on_the_covered_ticket_is_referred(self):
        c = self.base()
        c.all = {"accept_rulings": "RULING: TEST WRONG for test_x", "accept_ruled": "01"}
        suite = "python acceptance.py"
        checks = [buildchecks.proof.Check(suite + suffix) for suffix in ("", "_extra", " -k test_y", " && false")]
        with mock.patch.object(ruledchecks.tickets, "commands_value", return_value=suite):
            self.assertEqual(ruledchecks.split(c, checks), (checks[1:], checks[:1]))
            c.all["accept_ruled"] = "02"
            self.assertEqual(ruledchecks.split(c, checks), (checks, []))

    def test_unrelated_commands_and_selectors_still_block(self):
        command = py("raise SystemExit(1)")
        self.repo.path("plans/f/commands.md").write_text("Acceptance: `%s`\n" % command, encoding="utf-8")
        for suffix in ("_extra", " -k test_other", " && echo extra"):
            with self.subTest(suffix=suffix):
                self.ticket(done_when=FENCE + "check\n$ " + command + suffix + "\nprints OK\n" + FENCE + "\n")
                c = self.base()
                c.all = {"accept_rulings": "RULING: TEST WRONG for test_x"}
                self.assertEqual(buildchecks.DoneWhen().run(c)[0], "done when")
                self.assertEqual(c.events, ["DONEWHEN-FAIL"])

    def test_done_when_defers_a_check_this_host_cannot_run(self):
        self.ticket(done_when=FENCE + "check\n$ " + py("import sys; sys.exit(1)") + "\nneeds a robot\n"
                    + FENCE + "\n")
        c = self.base()
        source, _, notes = buildchecks.DoneWhen().run(c)
        self.assertIsNone(source)
        self.assertIn("deferred, not met", notes[0])
        self.assertEqual(c.events, ["DONEWHEN-PASS", "DONEWHEN-DEFERRED 1"])
        self.assertIn("deferred check, needs a robot", c.st["due_checks"])

    def test_done_when_stops_on_a_dirty_tree(self):
        self.ticket(done_when=FENCE + "check\n$ " + py("open('dirt.txt', 'w').write('x')") + "\n" + FENCE + "\n")
        c = self.base()
        with self.assertRaises(Stop):
            buildchecks.DoneWhen().run(c)

    def test_test_first(self):
        self.test_first_yes()
        self.commands(test=py("import os,sys; sys.exit(0 if os.path.exists('code.txt') else 1)"))
        c = self.base()
        branch = self.repo.git("symbolic-ref", "--short", "HEAD")
        self.work("tests/t.txt", "test")
        self.assertEqual(testfirst.accept_red(c), "")
        self.assertEqual(self.repo.git("symbolic-ref", "--short", "HEAD"), branch)
        self.assertEqual(self.repo.porcelain(), "")
        self.work("code.txt", "code")
        source, report, notes = buildchecks.TestFirst().run(c)
        self.assertIsNone(source)
        self.assertIn("fail the Test command before the code", notes[0])
        self.assertEqual([e.split()[0] for e in c.events], ["TESTFIRST-RED", "TESTFIRST-PASS"])

    def test_required_red_needs_a_failing_test_instead_of_an_unclassified_exit(self):
        self.test_first_yes()
        self.commands(test=py("import os,sys; sys.exit(0 if os.path.exists('code.txt') else 1)"))
        c = self.base()
        c.all = {"test_evidence": "required"}
        self.work("tests/t.txt", "test")
        report = testfirst.accept_red(c)
        self.assertIn("unclassified failure", report)
        self.assertNotIn("testfirst_red_01", c.all)

    def test_required_red_recognizes_node_strict_assertion(self):
        self.test_first_yes()
        self.commands(test=py("import sys; sys.exit('AssertionError [ERR_ASSERTION]: Expected values to be strictly equal:')"))
        c = self.base()
        c.all = {"test_evidence": "required"}
        self.work("tests/t.txt", "test")
        self.assertEqual(testfirst.accept_red(c), "")
        self.assertIn("testfirst_red_01", c.all)

    def test_required_red_accepts_a_real_assertion(self):
        self.test_first_yes()
        self.commands(test=py("import os; assert os.path.exists('code.txt')"))
        c = self.base()
        c.all = {"test_evidence": "required"}
        self.work("tests/t.txt", "test")
        self.assertEqual(testfirst.accept_red(c), "")
        self.assertIn("testfirst_red_01", c.all)

    def test_required_red_accepts_a_bare_assertion_with_windows_line_endings(self):
        self.test_first_yes()
        self.commands(test=py(r"import sys; sys.stderr.buffer.write(b'AssertionError\r\n'); sys.exit(1)"))
        c = self.base()
        c.all = {"test_evidence": "required"}
        self.work("tests/t.txt", "test")
        self.assertEqual(testfirst.accept_red(c), "")
        self.assertIn("testfirst_red_01", c.all)

    def test_a_quick_command_with_a_placeholder_runs_only_the_new_test_file(self):
        self.test_first_yes()
        self.commands(test=py("raise SystemExit(0)"),
                      quick=py("import sys; print('AssertionError: ' + ' '.join(sys.argv[1:])); sys.exit(1)") + " {changed:tests/*}")
        c = self.base()
        self.work("tests/t.txt", "test")
        self.assertEqual(testfirst.accept_red(c), "")
        self.assertEqual(json.loads(c.st["testfirst_red_01"])["via"], "Quick")

    def test_the_red_record_must_still_stand_after_the_fix(self):
        self.test_first_yes()
        self.commands(test=py("import os,sys; sys.exit(0 if os.path.exists('code.txt') else 1)"))
        c = self.base()
        original = c.get("base")
        main = self.repo.git("symbolic-ref", "--short", "HEAD")
        self.repo.git("checkout", "-b", "ticket")
        self.work("tests/t.txt", "test")
        self.assertEqual(testfirst.accept_red(c), "")
        red = self.repo.head()
        self.work("code.txt", "code")
        self.assertIsNone(buildchecks.TestFirst().run(c)[0])

        # a reopened ticket whose branch was merged keeps its red commit in the history
        self.repo.git("checkout", main)
        self.work("other.txt")
        self.repo.git("merge", "--no-ff", "--no-edit", "ticket")
        c.st["base"] = self.repo.head()
        self.assertIsNone(buildchecks.TestFirst().run(c)[0])
        self.assertFalse(testfirst.red_due(c))

        self.repo.path("tests/t.txt").write_text("rewritten\n", encoding="utf-8")
        self.repo.commit("rewrite the red test")
        source, report, _ = buildchecks.TestFirst().run(c)
        self.assertEqual(source, "test first")
        self.assertIn("test files of the red commit %s changed" % red[:10], report)

        self.repo.git("checkout", "-b", "unrelated", original)
        c.st["base"] = original
        source, report, _ = buildchecks.TestFirst().run(c)
        self.assertEqual(source, "test first")
        self.assertIn("no longer in the history", report)
        self.assertTrue(testfirst.red_due(c))

    def test_a_red_that_only_failed_by_exit_is_confirmed_by_a_green_run_after_the_fix(self):
        self.test_first_yes()
        self.commands(test=py("import os,sys; sys.exit(0 if os.path.exists('code.txt') else 2)"))
        c = self.base()
        self.work("tests/t.txt", "test")
        self.assertEqual(testfirst.accept_red(c), "")
        self.assertTrue(json.loads(c.st["testfirst_red_01"])["control"])
        source, report, _ = buildchecks.TestFirst().run(c)
        self.assertEqual(source, "test first")
        self.assertIn("failed green run", report)
        self.work("code.txt", "code")
        self.assertIsNone(buildchecks.TestFirst().run(c)[0])

    def test_managed_checks_cannot_move_head(self):
        commit = "git commit --allow-empty -qm changed"
        self.commands(test=commit)
        self.ticket(done_when=FENCE + "check\n$ " + commit + "\n" + FENCE + "\n")
        c = self.base()
        c.all = {"delivery_id": "managed"}
        c.folder = None
        c.settings = mock.Mock(base_gate=True)
        with self.assertRaisesRegex(Stop, "base gate changed"):
            guards.BaseGate().run(c, [])
        self.assertNotIn("base_gate", c.all)
        with mock.patch.dict(os.environ, helpers.pack(smoke=commit)), self.assertRaisesRegex(Stop, "smoke test changed"):
            guards.run_smoke(c)
        with self.assertRaisesRegex(Stop, "gate changed"):
            buildchecks.Gate().run(c)
        with self.assertRaisesRegex(Stop, "Done when check changed"):
            buildchecks.DoneWhen().run(c)

    def test_test_first_fails_skips_and_is_off(self):
        c = self.base()
        self.assertEqual(buildchecks.TestFirst().run(c), (None, "", []))
        self.assertEqual(c.events, [])
        self.test_first_yes()
        c = self.base()
        self.assertEqual(buildchecks.TestFirst().run(c),
                         (None, "", ["the conductor did not check test first: commands.md has no Test command"]))
        self.assertEqual(c.events, ["TESTFIRST-SKIP"])
        self.commands(test=py("pass"))
        c = self.base()
        self.work("code.txt")
        source, report, notes = buildchecks.TestFirst().run(c)
        self.assertEqual((source, notes), ("test first", []))
        self.assertIn("no red commit was recorded", report)
        self.assertEqual(c.events, ["TESTFIRST-FAIL"])

    def test_the_red_call_is_only_for_a_checked_test_first_ticket(self):
        self.commands(test=py("pass"))
        self.assertFalse(testfirst.wants(self.base()))
        self.test_first_yes()
        self.assertTrue(testfirst.wants(self.base()))
        self.assertFalse(testfirst.wants(Handle(self.repo.head(), gate_on=False)))
        c = self.base()
        c.st["batch"] = "plans/f/tasks/02-b.md"
        self.assertFalse(testfirst.wants(c))

    def test_the_pipeline_stops_at_the_footprint(self):
        self.ticket("Touches: src/\n", FENCE + "check\n$ " + py("pass") + "\n" + FENCE + "\n")
        c = self.base()
        self.work("other.txt")
        source, _, notes = buildchecks.run(c, buildchecks.pipeline(c, gate=False))
        self.assertEqual((source, notes), ("footprint check", []))
        self.assertEqual(c.events, ["GUARD-PASS", 'CHANGED ["other.txt"]', "FOOTPRINT-FAIL"])
        self.assertFalse(c.checks_ran)


if __name__ == "__main__":
    unittest.main()
