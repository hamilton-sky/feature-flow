"""`mode-fit`: the mode a drafted plan calls for, from its own facts; and a small run that escalates by itself."""

import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, Repo

sys.path.insert(0, str(ROOT))
from feature_flow import cli
from feature_flow.conductor import escalate, modefit


def ticket(num, *headers, touches="src/app.py"):
    lines = ["# T%s" % num, "Type: task", "Status: open", "Blocked by: —"] + list(headers)
    if touches is not None:
        lines.append("Touches: %s" % touches)
    return "\n".join(lines) + "\n\nbody\n\n## Done when\n\n- x\n"


class Plan(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cwd = os.getcwd()
        os.chdir(self.tmp.name)
        self.addCleanup(os.chdir, self.cwd)
        self.draft = Path(".feature-flow/state/draft/f")

    def write(self, mode, tickets, sensitive="src/auth/", folder=None):
        folder = folder or self.draft
        shutil.rmtree(str(folder / "tasks"), ignore_errors=True)
        (folder / "tasks").mkdir(parents=True, exist_ok=True)
        lines = ["# Commands: f", "", "Test: `true`"]
        if sensitive:
            lines.append("Sensitive: %s" % sensitive)
        if mode:
            lines.append("Mode: `%s`" % mode)
        (folder / "commands.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        for i, text in enumerate(tickets, 1):
            (folder / "tasks" / ("%02d-t.md" % i)).write_text(text, encoding="utf-8")

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["f", "mode-fit", *args])
        return code, out.getvalue().strip(), err.getvalue().strip()


class Fit(Plan):
    def test_a_small_plan_of_plain_tickets_fits(self):
        self.write("small", [ticket(1), ticket(2)])
        self.assertEqual(modefit.fit(self.draft)[:2], ("ok", "small"))

    def test_a_small_plan_with_a_level_3_ticket_is_raised_to_feature(self):
        self.write("small", [ticket(1), ticket(2, "Level: 3")])
        verdict, mode, reason = modefit.fit(self.draft)
        self.assertEqual((verdict, mode), ("raise", "feature"))
        self.assertIn("02", reason)

    def test_a_ticket_on_a_sensitive_path_counts_as_level_3(self):
        self.write("small", [ticket(1, touches="src/auth/login.py")])
        verdict, mode, reason = modefit.fit(self.draft)
        self.assertEqual((verdict, mode), ("raise", "feature"))
        self.assertIn("src/auth/login.py", reason)

    def test_review_full_and_convert_are_level_3(self):
        for header in ("Review: full", "Type: convert"):
            with self.subTest(header=header):
                self.write("small", [ticket(1, header)])
                self.assertEqual(modefit.fit(self.draft)[0], "raise")

    def test_too_many_tickets_for_small_is_raised(self):
        self.write("small", [ticket(i) for i in range(1, 7)])
        self.assertEqual(modefit.fit(self.draft)[:2], ("raise", "feature"))

    def test_a_fix_of_two_tickets_is_raised(self):
        self.write("fix", [ticket(1), ticket(2)])
        self.assertEqual(modefit.fit(self.draft)[:2], ("raise", "feature"))
        self.write("fix", [ticket(1)])
        self.assertEqual(modefit.fit(self.draft)[:2], ("ok", "fix"))

    def test_a_tiny_feature_plan_is_offered_small(self):
        self.write("feature", [ticket(1), ticket(2)])
        self.assertEqual(modefit.fit(self.draft)[:2], ("lighter", "small"))

    def test_a_plan_with_no_mode_line_is_read_as_feature(self):
        self.write("", [ticket(1)])
        self.assertEqual(modefit.fit(self.draft)[:2], ("lighter", "small"))

    def test_a_feature_plan_is_not_lightened_with_level_3_or_unknown_footprints(self):
        for tickets in ([ticket(1, "Level: 3")], [ticket(1, touches=None)], [ticket(i) for i in range(1, 5)]):
            with self.subTest(tickets=len(tickets)):
                self.write("feature", tickets)
                self.assertEqual(modefit.fit(self.draft)[:2], ("ok", "feature"))

    def test_careful_is_never_suggested_or_lightened(self):
        self.write("careful", [ticket(1)])
        self.assertEqual(modefit.fit(self.draft)[:2], ("ok", "careful"))
        self.write("feature", [ticket(i, "Level: 3") for i in range(1, 5)])
        self.assertEqual(modefit.fit(self.draft)[:2], ("ok", "feature"))


class Cli(Plan):
    def test_prints_the_line_for_the_draft(self):
        self.write("small", [ticket(1, "Level: 3")])
        code, out, _ = self.cli()
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("MODE-FIT raise feature: "), out)
        self.assertIn("mode-fit set feature", out)

    def test_lighter_says_only_the_user_can_take_it(self):
        self.write("feature", [ticket(1)])
        code, out, _ = self.cli()
        self.assertTrue(out.startswith("MODE-FIT lighter small: "), out)
        self.assertIn("only the user's yes", out)

    def test_set_rewrites_the_drafts_mode_line(self):
        self.write("small", [ticket(1, "Level: 3")])
        self.assertEqual(self.cli("set", "feature")[0], 0)
        text = (self.draft / "commands.md").read_text(encoding="utf-8")
        self.assertIn("Mode: `feature`", text)
        self.assertNotIn("small", text)
        self.assertTrue(self.cli()[1].startswith("MODE-FIT ok feature"))

    def test_set_adds_a_mode_line_when_there_is_none(self):
        self.write("", [ticket(1)])
        self.assertEqual(self.cli("set", "small")[0], 0)
        self.assertIn("Mode: `small`", (self.draft / "commands.md").read_text(encoding="utf-8"))

    def test_set_refuses_an_unknown_mode_and_an_accepted_plan(self):
        self.write("small", [ticket(1)])
        code, _, err = self.cli("set", "turbo")
        self.assertEqual(code, 2)
        self.assertIn("the mode must be", err)
        plan = Path("plans/g")
        self.write("small", [ticket(1)], folder=plan)
        out, errs = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(errs):
            self.assertEqual(cli.main(["g", "mode-fit", "set", "feature"]), 2)
        self.assertIn("draft plan only", errs.getvalue())
        self.assertIn("small", (plan / "commands.md").read_text(encoding="utf-8"))

    def test_reads_the_accepted_plan_when_there_is_no_draft(self):
        self.write("feature", [ticket(1, "Level: 3")], folder=Path("plans/f"))
        code, out, _ = self.cli()
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("MODE-FIT ok feature"), out)

    def test_no_plan_is_an_error(self):
        code, _, err = self.cli()
        self.assertEqual(code, 2)
        self.assertIn("no plan", err)

    def test_a_small_plan_with_an_acceptance_line_is_told_to_drop_it(self):
        self.write("small", [ticket(1)])
        self.assertNotIn("Acceptance", self.cli()[1])
        with open(str(self.draft / "commands.md"), "a", encoding="utf-8") as out:
            out.write("Acceptance: `python3 -m unittest discover -s plans/f/acceptance`\n")
        code, out, _ = self.cli()
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("MODE-FIT ok small: "), out)
        self.assertIn("drop the line", out)

    def test_the_feature_flow_command_runs_it_too(self):
        from feature_flow import command
        self.write("small", [ticket(1, "Level: 3")])
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(command.main(["mode-fit", "f"]), 0)
            self.assertEqual(command.main(["mode-fit", "f", "set", "feature"]), 0)
            self.assertEqual(command.main(["mode-fit"]), 2)
            self.assertEqual(command.main(["mode-fit", "f", "put", "x"]), 2)
            self.assertEqual(command.main(["mode-fit", "-f"]), 2)
        self.assertTrue(out.getvalue().startswith("MODE-FIT raise feature: "), out.getvalue())
        self.assertIn("Mode: `feature`", (self.draft / "commands.md").read_text(encoding="utf-8"))


class FakeStore(dict):
    def num(self, key):
        return int(self.get(key) or 0)


class FakeConductor:
    def __init__(self, fast="1", **extra):
        self.all = FakeStore(fast=fast, **extra)
        self.lines, self.saves = [], 0

    def fast(self):
        return self.all.get("fast") == "1"

    def num_all(self, key):
        return self.all.num(key)

    def log(self, line):
        self.lines.append(line)

    def save(self):
        self.saves += 1


class Escalate(unittest.TestCase):
    def test_two_red_full_suites_switch_fast_off_once(self):
        c = FakeConductor()
        escalate.after_gate(c, False, False)
        self.assertTrue(c.fast())
        self.assertEqual(c.lines, [])
        escalate.after_gate(c, False, False)
        self.assertFalse(c.fast())
        self.assertEqual(c.all["escalated"], "1")
        self.assertEqual(len(c.lines), 1)
        self.assertTrue(c.lines[0].startswith("MODE-ESCALATE "))
        escalate.after_gate(c, False, False)
        self.assertEqual(len(c.lines), 1)

    def test_passes_quick_gates_and_non_fast_runs_count_nothing(self):
        for ok, quick, fast in ((True, False, "1"), (False, True, "1"), (False, False, "")):
            c = FakeConductor(fast=fast)
            escalate.after_gate(c, ok, quick)
            escalate.after_gate(c, ok, quick)
            self.assertEqual((c.lines, c.all.get("red_full")), ([], None))

    def test_fast_the_budget_switched_on_is_left_alone(self):
        c = FakeConductor(budget_fast="12")
        escalate.after_gate(c, False, False)
        escalate.after_gate(c, False, False)
        self.assertTrue(c.fast())


class StartKeepsTheEscalation(unittest.TestCase):
    def test_a_new_sessions_start_does_not_switch_fast_back_on(self):
        repo = Repo()
        self.addCleanup(repo.close)
        rc, out = repo.flow("start", FLOW_FAST="1")
        self.assertEqual((rc, out.split()[0]), (0, "OK"), out)
        self.assertEqual(repo.state().get("fast"), "1")
        path = repo.path(".feature-flow/state/flow-f.state")
        text = "".join(line for line in path.read_text(encoding="utf-8").splitlines(True)
                       if not line.startswith("fast="))
        path.write_text(text + "fast=\nescalated=1\n", encoding="utf-8")
        rc, out = repo.flow("start", FLOW_FAST="1", FLOW_TAKEOVER="1")
        self.assertEqual(rc, 0, out)
        self.assertEqual(repo.state().get("fast", ""), "")


if __name__ == "__main__":
    unittest.main()
