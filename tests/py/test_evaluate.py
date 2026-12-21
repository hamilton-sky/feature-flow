import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

import helpers

sys.path.insert(0, str(helpers.ROOT))
from skywrights.commands import eval_counts, evaluate, stop_kinds  # the package under test, from this checkout
from skywrights.commands import log_summary
from skywrights.conductor import codeintel
from skywrights.infra import state

LOG = """2026-10-23T10:00:00Z,-,START
2026-10-23T10:00:10Z,01,BUILD
2026-10-23T10:01:00Z,01,LEVEL-2
2026-10-23T10:01:00Z,01,GUARD-FAIL
2026-10-23T10:02:00Z,01,BUILD
2026-10-23T10:03:00Z,01,REVIEW
2026-10-23T10:04:00Z,01,VERDICT-PASS
2026-10-23T10:05:00Z,02,BUILD
2026-10-23T10:05:30Z,02,ASK
2026-10-23T10:06:00Z,02,ASK-PO-USER
2026-10-23T10:07:00Z,02,STOP a question for you
2026-10-23T10:08:00Z,02,GATE-FAIL
2026-10-23T10:09:00Z,-,HANDOFF
"""


def transcript(cwd):
    def line(ts, mid, model, out_tokens):
        return json.dumps({"cwd": cwd, "timestamp": ts, "requestId": "r" + mid,
                           "message": {"id": mid, "model": model,
                                       "usage": {"input_tokens": 10, "output_tokens": out_tokens,
                                                 "cache_read_input_tokens": 100,
                                                 "cache_creation_input_tokens": 5}}})
    return "\n".join([
        line("2026-10-23T10:00:05.000Z", "m1", "opus", 7),
        line("2026-10-23T10:00:05.000Z", "m1", "opus", 7),  # the same message logged twice
        line("2026-10-23T10:05:10.000Z", "m2", "haiku", 3),
        line("2026-10-23T11:30:00.000Z", "m3", "opus", 1000),  # after the run
        json.dumps({"cwd": "/somewhere/else", "timestamp": "2026-10-23T10:01:00Z",
                    "message": {"id": "m4", "usage": {"output_tokens": 999}}}),
        "not json",
    ]) + "\n"


class ParseTests(unittest.TestCase):
    def test_times_catches_and_people(self):
        rows = log_summary.timed(LOG)
        per, totals, you, window = log_summary.run_summary(rows)
        self.assertEqual(per["01"]["builds"], 2)
        self.assertEqual(per["01"]["level"], 2)
        self.assertEqual(totals["reworked"], ["01"])
        self.assertEqual(totals["catches_by_check"], {"GUARD-FAIL": 1, "GATE-FAIL": 1})
        self.assertEqual(you["questions_to_user"], 1)
        self.assertEqual(you["stops"], [{"ticket": "02", "reason": "a question for you", "kind": "question"}])
        self.assertEqual(you["stops_by_kind"], {"work": 0, "plan": 0, "budget": 0, "question": 1, "flow": 0})
        self.assertEqual(you["handoffs"], 1)
        self.assertEqual(window[0].hour, 10)
        self.assertEqual(log_summary.catch_ids(rows), ["01 GUARD-FAIL 1", "02 GATE-FAIL 1"])

    def test_an_old_log_has_no_window(self):
        rows = log_summary.timed("10:00:00,-,START\n10:00:01,01,BUILD\n")
        self.assertIsNone(log_summary.run_summary(rows)[3])

    def test_run_wide_acceptance_and_review_do_not_count_as_tickets(self):
        rows = log_summary.timed("""2026-10-23T10:00:00Z,accept,TEST
2026-10-23T10:01:00Z,accept,TEST-WRITTEN
2026-10-23T10:02:00Z,01,BUILD
2026-10-23T10:03:00Z,01,REVIEW
2026-10-23T10:04:00Z,01,VERDICT-PASS
2026-10-23T10:05:00Z,02,BUILD
2026-10-23T10:06:00Z,02,REVIEW-DEFERRED
2026-10-23T10:07:00Z,accept,ACCEPT-FAIL
2026-10-23T10:08:00Z,all,REVIEW
2026-10-23T10:12:00Z,all,FEATURE-PASS
2026-10-23T10:13:00Z,all,DONE
""")
        per, totals, _, _ = log_summary.run_summary(rows)
        self.assertEqual(list(per), ["01", "02"])
        self.assertEqual((totals["tickets"], totals["builds"], totals["reviews"]), (2, 2, 2))
        self.assertEqual(totals["catches_by_check"], {"ACCEPT-FAIL": 1})
        self.assertEqual(log_summary.catch_ids(rows), ["accept ACCEPT-FAIL 1"])
        timing = log_summary.timing(rows, per)
        self.assertEqual(timing["wall_minutes"], 13)
        self.assertEqual(timing["by_phase"]["test"], 2)
        self.assertEqual(timing["by_phase"]["review"], 7)
        self.assertEqual(list(timing["by_ticket"]), ["01", "02"])
        self.assertEqual(timing["slowest"]["ticket"], "01")

    def test_empty_and_feature_only_runs_have_zero_tickets(self):
        feature = log_summary.timed("2026-10-23T10:00:00Z,accept,TEST\n2026-10-23T10:01:00Z,all,REVIEW")
        for rows, reviews in (([], 0), (feature, 1)):
            with self.subTest(rows=rows):
                per, totals, _, _ = log_summary.run_summary(rows)
                self.assertEqual(per, {})
                self.assertEqual((totals["tickets"], totals["reviews"]), (0, reviews))

    def test_the_verdict_form_reads_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            form = Path(tmp) / "v.md"
            form.write_text(evaluate.verdict_template("f", ["01 GUARD-FAIL 1", "02 GATE-FAIL 1"]), encoding="utf-8")
            self.assertIsNone(evaluate.read_verdict(form))  # untouched
            text = form.read_text(encoding="utf-8")
            text = text.replace("plan: (right", "plan: partly\nx: (right").replace("hand-fixes: (how", "hand-fixes: 2\ny: (how")
            text = text.replace("01 GUARD-FAIL 1: ", "01 GUARD-FAIL 1: real").replace("02 GATE-FAIL 1: ", "02 GATE-FAIL 1: false, flaky")
            form.write_text(text, encoding="utf-8")
            verdict = evaluate.read_verdict(form)
        self.assertEqual(verdict["plan"], "partly")
        self.assertEqual(verdict["hand_fixes"], "2")
        self.assertEqual((verdict["real_catches"], verdict["false_alarms"]), (1, 1))


class CountsTests(unittest.TestCase):
    EVENTS = ["STORY-DONE", "GATE-QUICK", "GATE-SKIP-UNCHANGED", "GATE-QUICK", "STORY-DONE", "GATE-FULL"]

    def test_counts_and_the_line(self):
        counts = eval_counts.counts(self.EVENTS)
        self.assertEqual(counts, {"stories": 2, "full_runs_skipped": 1, "quick_checks": 2, "depth_retightens": 0,
                                  "level3_stories": 0})
        self.assertEqual(eval_counts.line(counts), "  stories 2, quick checks 2, full runs skipped as unchanged 1")

    def test_a_log_without_them_counts_zero_and_has_no_line(self):
        counts = eval_counts.counts(["BUILD", "GATE-FULL"])
        self.assertEqual(counts, {"stories": 0, "full_runs_skipped": 0, "quick_checks": 0, "depth_retightens": 0,
                                  "level3_stories": 0})
        self.assertEqual(eval_counts.line(counts), "")
        self.assertEqual(eval_counts.line(dict(counts, tickets=3)), "")  # a whole totals dict, other keys non-zero
        self.assertEqual(eval_counts.counts([]), counts)

    def test_the_run_summary_totals_carry_them(self):
        extra = "".join("2026-10-23T10:0%d:00Z,0%d,%s\n" % (i, i, e) for i, e in enumerate(self.EVENTS, 1))
        totals = log_summary.run_summary(log_summary.timed(LOG + extra))[1]
        self.assertEqual((totals["stories"], totals["full_runs_skipped"], totals["quick_checks"]), (2, 1, 2))
        plain = log_summary.run_summary(log_summary.timed(LOG))[1]
        self.assertEqual((plain["stories"], plain["full_runs_skipped"], plain["quick_checks"]), (0, 0, 0))


class StopKindTests(unittest.TestCase):
    F4_FLOW = ["01's failing test commit abc is before where this build started (def), so the test-first check cannot",
               "the installed skill copy is out of date: run skywrights install",
               "flow files changed since the last step: skills/skywrights/SKILL.md"]

    def test_each_kind(self):
        cases = {"01 still fails the gate (full) after 3 round(s)": "work",
                 "02 is still unresolved after 2 attempt(s)": "work",
                 "03 failed the test-first check the same way twice: x": "work",
                 "the ticket needs a file. fix the plan (replan-prompt repair), not the build": "plan",
                 "04 passed its review but touched y, and it was rebuilt once already. its Touches line is likely "
                 "too narrow": "plan",
                 "over the time budget for f: 90 of 60 active minute(s) spent": "budget",
                 "05 asks you: which colour? answer it": "question"}
        for reason, want in cases.items():
            with self.subTest(reason=reason):
                self.assertEqual(stop_kinds.kind(reason), want)
        for reason in self.F4_FLOW + ["", "something new"]:
            with self.subTest(reason=reason):
                self.assertEqual(stop_kinds.kind(reason), "flow")

    def test_the_line_names_the_kinds_and_the_aim(self):
        counts = stop_kinds.by_kind(self.F4_FLOW + ["01 still fails the gate (full) after 3 round(s)"])
        self.assertEqual(counts, {"work": 1, "plan": 0, "budget": 0, "question": 0, "flow": 3})
        self.assertEqual(stop_kinds.note(counts), " (1 work, 3 flow; the aim is 0 flow)")
        self.assertEqual(stop_kinds.note(stop_kinds.by_kind([])), "")

    def test_the_summary_shows_them(self):
        log = LOG.replace("STOP a question for you", "STOP the installed skill copy is out of date")
        totals = log_summary.run_summary(log_summary.timed(log))
        self.assertEqual(totals[2]["stops_by_kind"]["flow"], 1)

    def test_mode_fit_and_escalations_are_totals(self):
        extra = ("2026-10-23T10:09:10Z,-,MODE-FIT raise feature\n"
                 "2026-10-23T10:09:20Z,-,MODE-ESCALATE the full suite failed 2 times\n")
        totals = log_summary.run_summary(log_summary.timed(LOG + extra))[1]
        self.assertEqual((totals["mode_fit"], totals["mode_escalations"]), ("raise feature", 1))
        plain = log_summary.run_summary(log_summary.timed(LOG))[1]
        self.assertEqual((plain["mode_fit"], plain["mode_escalations"]), ("", 0))


class DepthTotalsTests(unittest.TestCase):
    DEPTH = ("2026-10-23T10:04:30Z,-,DEPTH s1 strict->light two clean passes\n"
             "2026-10-23T10:04:40Z,01,STORY-LEVEL3 s1 02\n"
             "2026-10-23T10:04:50Z,-,DEPTH s1 light->strict re-tighten: quick check\n")

    def test_totals_hold_the_depth_changes_in_log_order_and_the_counts(self):
        totals = log_summary.run_summary(log_summary.timed(LOG + self.DEPTH))[1]
        self.assertEqual(totals["depth_changes"], [
            {"story": "s1", "from": "strict", "to": "light", "reason": "two clean passes"},
            {"story": "s1", "from": "light", "to": "strict", "reason": "re-tighten: quick check"}])
        self.assertEqual((totals["depth_retightens"], totals["level3_stories"]), (1, 1))
        self.assertEqual(eval_counts.line(totals),
                         "  depth changes 2 (re-tightened 1), stories with a level 3 ticket 1")

    def test_a_log_without_them_has_an_empty_list_zeros_and_the_same_other_totals(self):
        plain = log_summary.run_summary(log_summary.timed(LOG))[1]
        self.assertEqual((plain["depth_changes"], plain["depth_retightens"], plain["level3_stories"]), ([], 0, 0))
        self.assertEqual(eval_counts.line(plain), "")
        with_depth = log_summary.run_summary(log_summary.timed(LOG + self.DEPTH))[1]
        for key in ("tickets", "builds", "reviews", "catches", "reworked", "catches_by_check"):
            self.assertEqual(with_depth[key], plain[key], key)


class EvalCommandTests(unittest.TestCase):
    def setUp(self):
        self.repo = helpers.Repo(local=False)
        self.cwd = os.getcwd()
        os.chdir(str(self.repo.dir))
        self.home = tempfile.TemporaryDirectory()
        folder = state.state_dir(self.repo.dir)
        (folder / "flow-f.log").write_text(LOG, encoding="utf-8")
        (folder / "flow-f.state").write_text("spent=725\n", encoding="utf-8")
        project = Path(self.home.name) / "projects" / "-tmp-x"
        project.mkdir(parents=True)
        (project / "s.jsonl").write_text(transcript(str(self.repo.dir.resolve() / "sub")), encoding="utf-8")

    def tearDown(self):
        os.chdir(self.cwd)
        self.home.cleanup()
        self.repo.close()

    def run_eval(self, *args):
        out, err = io.StringIO(), io.StringIO()
        code = evaluate.main(list(args) + ["--claude-home", self.home.name], out, err)
        return code, out.getvalue(), err.getvalue()

    def test_it_writes_the_record_and_the_form(self):
        code, out, err = self.run_eval("f")
        self.assertEqual(code, 0, err)
        plan = self.repo.dir / "plans" / "f"
        record = json.loads((plan / "eval.json").read_text(encoding="utf-8"))
        self.assertTrue((plan / "eval-verdict.md").is_file())
        self.assertEqual(record["active_minutes"], 12)
        self.assertEqual(record["totals"]["catches"], 2)
        tok = record["tokens"]
        self.assertEqual(tok["total"], {"input": 20, "output": 10, "cache_read": 200, "cache_write": 10})
        self.assertEqual(tok["by_model"]["haiku"]["output"], 3)
        self.assertEqual(tok["by_ticket"]["-"]["output"], 7)  # between START and ticket 01's first line
        self.assertEqual(tok["by_ticket"]["02"]["output"], 3)
        self.assertIsNone(record["verdict"])
        self.assertIn("2 catch(es)", out)
        self.assertIn("fill in", out)

    def test_it_records_the_driver_the_followups_and_the_settled_tickets(self):
        folder = state.state_dir(self.repo.dir)
        (folder / "flow-f.log").write_text(LOG.replace("START\n", "START\n2026-10-23T10:00:01Z,-,DRIVER-AGENT\n", 1)
                                           + "2026-10-23T10:09:30Z,02,DONEWHEN-DEFERRED 2\n", encoding="utf-8")
        plan = self.repo.dir / "plans" / "f"
        (plan / "tasks" / "03-c.md").write_text(helpers.ticket_text("C", "resolved", "—"), encoding="utf-8")
        (plan / "followups.md").write_text("# Follow-ups: f\n\n## 01-a (left for later)\n\n- one\n- two\n",
                                           encoding="utf-8")
        code, out, err = self.run_eval("f")
        self.assertEqual(code, 0, err)
        record = json.loads((plan / "eval.json").read_text(encoding="utf-8"))
        self.assertEqual(record["driver"], "agent")
        self.assertEqual(record["totals"]["settled_at_plan"], ["03"])
        self.assertEqual(record["totals"]["followups"], 2)
        self.assertEqual(record["totals"]["deferred_checks"], 2)
        self.assertIn("settled at plan approval (never built): 03", out)
        self.assertIn("follow-ups: 2 in followups.md, 2 deferred check(s)", out)
        self.assertIn("needed the driving agent (not you): 1 stop(s)", out)
        self.assertIn("an agent drove this run", (plan / "eval-verdict.md").read_text(encoding="utf-8"))

    def test_a_person_drives_by_default(self):
        code, out, err = self.run_eval("f")
        record = json.loads((self.repo.dir / "plans" / "f" / "eval.json").read_text(encoding="utf-8"))
        self.assertEqual(record["driver"], "person")
        self.assertIsNone(record["brainstorm"])
        self.assertNotIn("brainstorm:", out)

    def test_it_records_who_picked_the_brainstormed_option(self):
        plan = self.repo.dir / "plans" / "f"
        for picked, expect in (("agent", "agent"), ("person", "person"), ("<person|agent>", "unknown")):
            (plan / "brainstorm.md").write_text("# Brainstorm: f\n\nPicked by: %s\n" % picked, encoding="utf-8")
            code, out, err = self.run_eval("f")
            self.assertEqual(code, 0, err)
            record = json.loads((plan / "eval.json").read_text(encoding="utf-8"))
            self.assertEqual(record["brainstorm"], {"picked_by": expect, "helpers": {}, "type": "standard",
                                                    "credit": {"ideas": {}, "chosen": {}}})
            self.assertIn("brainstorm: yes, the option picked by %s, no helpers" % expect, out)
        (plan / "brainstorm.md").write_text("# Brainstorm: f\n\nPicked by: agent\nType: explore\n", encoding="utf-8")
        code, out, err = self.run_eval("f")
        self.assertEqual(json.loads((plan / "eval.json").read_text(encoding="utf-8"))["brainstorm"]["type"], "explore")
        self.assertIn("brainstorm: yes (explore), the option picked by agent", out)
        folder = state.state_dir(self.repo.dir)
        (folder / "flow-f.log").write_text("2026-10-23T09:50:00Z,-,BRAINSTORM-SCOUT\n2026-10-23T09:51:00Z,-,BRAINSTORM-SCOUT\n"
                                           "2026-10-23T09:55:00Z,-,BRAINSTORM-SKEPTIC\n" + LOG, encoding="utf-8")
        code, out, err = self.run_eval("f")
        record = json.loads((plan / "eval.json").read_text(encoding="utf-8"))
        self.assertEqual(record["brainstorm"]["helpers"], {"scout": 2, "skeptic": 1})
        self.assertIn("scout x2, skeptic x1", out)
        self.assertIn("needed you: 1 stop(s)", out)

    def test_it_counts_the_guided_stops_and_credits_the_helpers(self):
        plan = self.repo.dir / "plans" / "f"
        (plan / "brainstorm.md").write_text(
            "# Brainstorm: f\n\nPicked by: person\n\n## Options\n\n### A. Stream it\n\n- Pros: no memory spike [architect]\n"
            "- Cons: see [the docs](https://example.com) [skeptic]\n\n### B. Batch it\n\n- Pros: simple [po]\n\n"
            "## Chosen\n\nA, with B's limit [po]\n", encoding="utf-8")
        folder = state.state_dir(self.repo.dir)
        (folder / "flow-f.log").write_text("2026-10-23T09:40:00Z,-,GUIDED-SETUP\n2026-10-23T09:50:00Z,-,BRAINSTORM-ARCHITECT\n"
                                           "2026-10-23T09:52:00Z,-,GUIDED-OPTIONS\n2026-10-23T09:54:00Z,-,GUIDED-PLAN\n" + LOG,
                                           encoding="utf-8")
        code, out, err = self.run_eval("f")
        self.assertEqual(code, 0, err)
        record = json.loads((plan / "eval.json").read_text(encoding="utf-8"))
        self.assertEqual(record["you"]["guided_stops"], ["setup", "options", "plan"])
        self.assertEqual(record["brainstorm"]["credit"], {"ideas": {"architect": 1, "skeptic": 1, "po": 1},
                                                          "chosen": {"architect": 1, "skeptic": 1, "po": 1}})
        self.assertIn("guided stops: 3 (setup, options, plan; the aim is 3 or fewer)", out)
        self.assertIn("architect 1/1/1, po 0/1/1, skeptic 0/1/1", out)

    def test_a_filled_form_lands_in_the_record(self):
        self.run_eval("f")
        form = self.repo.dir / "plans" / "f" / "eval-verdict.md"
        form.write_text(form.read_text(encoding="utf-8").replace("would-use-again: (yes | no)", "would-use-again: yes"),
                        encoding="utf-8")
        code, out, _ = self.run_eval("f")
        self.assertEqual(code, 0)
        record = json.loads((self.repo.dir / "plans" / "f" / "eval.json").read_text(encoding="utf-8"))
        self.assertEqual(record["verdict"]["would_use_again"], "yes")
        self.assertIn("your verdict", out)

    def test_public_report_redacts_private_scout_findings(self):
        folder = state.state_dir(self.repo.dir)
        diagnostics = state.file_path(folder, "f", "codeintel")
        secret = "ghp_syntheticevalabc"
        codeintel.keep_lines(diagnostics, "scout", "codeintel: symbol sample: wrong, used " + secret)
        codeintel.keep_lines(diagnostics, "scout", "codeintel: " + secret + " sample: helped")
        code, out, err = self.run_eval("f")
        self.assertEqual(code, 0, err)
        self.assertIn(secret, diagnostics.read_text(encoding="utf-8"))
        report = (self.repo.dir / "plans/f/eval.json").read_text(encoding="utf-8")
        self.assertNotIn(secret, report + out + err)
        findings = json.loads(report)["codeintel"]
        self.assertEqual(findings["wrong"][0]["why"], "used [redacted]")
        self.assertEqual(findings["queries"], {"symbol": 1, "[redacted]": 1})

    def test_later_finds_fix_commits_on_touched_paths(self):
        ticket = self.repo.dir / "plans" / "f" / "tasks" / "01-a.md"
        ticket.write_text(ticket.read_text(encoding="utf-8").replace("Test first: no", "Test first: no\nTouches: src/"),
                          encoding="utf-8")
        self.repo.commit("touches")
        (self.repo.dir / "src").mkdir()
        (self.repo.dir / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
        self.repo.commit("fix: the off by one in a")
        code, out, err = self.run_eval("f", "--later")
        self.assertEqual(code, 0, err)
        record = json.loads((self.repo.dir / "plans" / "f" / "eval.json").read_text(encoding="utf-8"))
        self.assertEqual(list(record["later"]["fix_commits"]), ["01"])
        self.assertIn("fixes since the run: 01 x1", out)

    def test_the_wakes_are_counted_from_the_progress_log(self):
        folder = state.state_dir(self.repo.dir)
        self.assertIsNone(evaluate.wakes(folder, "f"))
        (folder / "progress-f.log").write_text(
            "2026-10-23T10:01:00Z PROGRESS f ticket 01 build 1 min\n"
            "2026-10-23T10:02:00Z WAKE ask-user: 01 asks you\n"
            "2026-10-23T10:03:00Z WAKE done: DONE f\n", encoding="utf-8")
        self.assertEqual(evaluate.wakes(folder, "f"), {"total": 2, "by_reason": {"ask-user": 1, "done": 1}})
        code, out, err = self.run_eval("f")
        self.assertEqual(code, 0, err)
        record = json.loads((self.repo.dir / "plans" / "f" / "eval.json").read_text(encoding="utf-8"))
        self.assertEqual(record["wakes"], {"total": 2, "by_reason": {"ask-user": 1, "done": 1}})

    def test_a_run_with_no_progress_log_has_null_wakes(self):
        code, out, err = self.run_eval("f")
        self.assertEqual(code, 0, err)
        record = json.loads((self.repo.dir / "plans" / "f" / "eval.json").read_text(encoding="utf-8"))
        self.assertIn("wakes", record)
        self.assertIsNone(record["wakes"])

    def test_no_log_says_so_with_a_hint(self):
        code, _, err = self.run_eval("g")
        self.assertEqual(code, 2)
        self.assertIn("no run log for g", err)

    def test_bad_arguments_are_a_usage_error(self):
        self.assertEqual(self.run_eval("f", "--nope")[0], 2)
        self.assertEqual(self.run_eval()[0], 2)


if __name__ == "__main__":
    unittest.main()
