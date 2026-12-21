"""Every prompt the conductor builds carries `## Do and don't` and the ending the contract writes."""

import importlib
import os
import re
import shutil
import subprocess
import sys
import unittest

from helpers import ROOT, Repo

sys.path.insert(0, str(ROOT))

contract = importlib.import_module("feature_flow.conductor.contract")
prompts = importlib.import_module("feature_flow.conductor.prompts")
scouts = importlib.import_module("feature_flow.conductor.scouts")

HEADING = "## Do and don't"
SCRIPTS = ROOT / "scripts"
OLD = {"builder": (), "tester": (), "scout": (), "reviewer": ("REVIEW: PASS", "REVIEW: FAIL"),
       "consultant": ("ANSWER: GIVEN", "ANSWER: USER"), "planner": ("PLAN: READY", "PLAN: QUESTIONS"),
       "plan-reviewer": ("PLAN-REVIEW: PASS", "PLAN-REVIEW: FAIL"), "lens": ("LENS: DONE",),
       "skeptic": ("SKEPTIC: DONE",), "decider": ()}


class Case(unittest.TestCase):
    def sections(self, text):
        return [text[m.end():].split("\n---\n")[0].split("\nYour task:")[0].split("\nROLE:")[0]
                for m in re.finditer(r"(?m)^%s$" % re.escape(HEADING), text)]

    def check(self, text, role, parts=1):
        self.assertEqual(len(self.sections(text)), parts, text[:200])
        for old in OLD[role]:
            self.assertIn("`%s`" % old, text)
        for section in self.sections(text):
            do, dont = section.split("Don't:", 1)
            self.assertIn("Do:", do)
            self.assertIn("STATUS:", do)
            self.assertIn("EVIDENCE:", do)
            self.assertIn("conductor command", dont)
            self.assertIn("orchestrator", dont)
            self.assertIn("parked", dont)
            if role == "reviewer":
                self.assertIn("MET (conductor)", do)
            if role == "planner":
                for word in ("answer", "resolved", "acceptance test"):
                    self.assertIn(word, do.lower())


class Direct(Case):
    def test_each_role_has_a_section_and_an_ending(self):
        for role in contract.ROLES:
            with self.subTest(role=role):
                self.check(contract.block(role), role)
                text = contract.ending(role)
                self.assertIn("final reply must end", text)
                self.assertIn("`STATUS:", text)
                for old in OLD[role] or (("DECIDE: <option id> <reason>",) if role == "decider" else ()):
                    self.assertIn("`%s`" % old, text)
                self.assertLessEqual(len(contract.block(role).splitlines()), 14)

    def test_generated_instructions_fit_windows_pipes(self):
        # Python can use the Windows ANSI code page when stdout is redirected.
        for role in contract.ROLES:
            with self.subTest(role=role):
                contract.block(role).encode("cp1252")
        contract.block("reviewer", final=True).encode("cp1252")

    def test_every_advertised_verdict_round_trips_through_the_parser(self):
        for role in ("planner", "plan-reviewer", "reviewer", "tester", "builder"):
            ending = contract.ending(role)
            examples = dict(re.findall(r"(\w+) -> `([^`]+)`", ending))
            for status in contract.ROLES[role].statuses:
                with self.subTest(role=role, status=status):
                    answer = "STATUS: %s\nEVIDENCE: observed output" % status
                    if status == "ask":
                        answer += "\nASK: architect"
                    if contract.ROLES[role].legacy and status != "blocked":
                        answer += "\n" + examples[status].replace("<role>", "architect")
                    parsed = contract.parse(answer, role)
                    self.assertEqual(parsed.status, status)
                    self.assertEqual(bool(parsed.problem), status == "blocked")
                    if role == "reviewer" and status == "ask":
                        self.assertEqual(parsed.ask, "architect")

    def test_the_builder_prompts(self):
        for retry in (False, True):
            text = prompts.build("build", SCRIPTS, "f", "plans/f/tasks/01-a.md", "01", "abc", retry=retry)
            self.check(text, "builder")
            self.assertTrue(text.startswith("Your task: build ticket 01"))
            self.assertEqual(text.count(contract.ending("builder")), 1)
            self.assertIn("Never substitute it", text)
            self.assertIn("Status: resolved", text)
            self.assertNotIn("Status: submitted", text)
            self.assertNotIn("Ticket status correction", text)
            self.assertNotIn("Trust it over the original plan", text)
            self.assertNotIn("--serve", text)
            if retry:
                self.assertIn("The debugging guide follows", text)
        lane = prompts.build("build", SCRIPTS, "f", "plans/f/tasks/01-a.md", "01", "abc", workdir=("/tmp/w", "b"))
        self.check(lane, "builder")
        self.assertIn("Status: resolved", lane)
        self.assertNotIn("Status: submitted", lane)

    def test_story_builder_only_receives_the_story_completion_status(self):
        for retry in (False, True):
            text = prompts.build("build", SCRIPTS, "f", "plans/f/tasks/01-a.md", "01", "abc",
                                 story=True, retry=retry)
            self.check(text, "builder")
            self.assertIn("Status: submitted", text)
            self.assertNotIn("Status: resolved", text)
            self.assertNotIn("Ticket status correction", text)

    def test_status_correction_requires_fresh_proof_without_a_rebuild(self):
        text = prompts.build("build", SCRIPTS, "f", "plans/f/tasks/01-a.md", "01", "abc",
                             retry=True, status_retry=True)
        self.check(text, "builder")
        self.assertIn("previous commit recorded `submitted`", text)
        self.assertIn("Status: resolved", text)
        self.assertNotIn("Status: submitted", text)
        self.assertIn("run the required proof again", text)
        self.assertIn("changing only this ticket's Status", text)
        self.assertNotIn("The debugging guide follows", text)
        self.assertIn("Never weaken the bar", text)

    def test_each_review_pass_and_the_feature_review(self):
        for phase in ("review", "review-quality", "review-single"):
            with self.subTest(phase=phase):
                text = prompts.build(phase, SCRIPTS, "f", "plans/f/tasks/01-a.md", "01", "abc")
                self.check(text, "reviewer")
                self.assertTrue(text.startswith("Your task: review ticket 01"))
                self.assertIn("Do not edit any file or create a commit.", text)
                self.assertEqual(text.count(contract.ending("reviewer")), 1)
                self.assertEqual(text.count("REVIEW: ASK"), 1)
                self.assertIn("same command, revision and relevant inputs", text)
        text = prompts.feature_review(SCRIPTS, "f", "plans/f", "abc", ["01"])
        self.check(text, "reviewer")
        self.assertTrue(text.startswith("Your task: review the whole feature"))
        self.assertEqual(text.count(contract.ending("reviewer", final=True)), 1)
        self.assertNotIn("REVIEW: ASK", text)
        self.assertNotIn("ASK: <role>", text)

    def test_the_tester_prompt(self):
        for rulings in ((), ("test 1 is wrong",)):
            text = prompts.tester(SCRIPTS, "f", "plans/f", "abc", "python3 -m unittest", "plans/f/acceptance", rulings)
            self.check(text, "tester")
            self.assertTrue(text.startswith("Your task:"))
            self.assertEqual(text.count(contract.ending("tester")), 1)
            self.assertIn("native disabled button cannot receive focus", text)
            self.assertIn('aria-disabled="true"', text)
            self.assertIn("focus restoration only when the spec requires it", text)

    def test_the_plan_and_replan_prompts(self):
        for phase, role in (("plan", "planner"), ("plan-review", "plan-reviewer")):
            text = prompts.plan(phase, SCRIPTS, "f", "draft/", "The brief")
            self.check(text, role)
            self.assertTrue(text.startswith("Your task:"))
            self.assertEqual(text.count(contract.ending(role)), 1)
            self.assertNotIn("--serve", text)
        for kwargs in ({}, {"repair": ""}):
            text = prompts.replan(SCRIPTS, "f", "plans/f", ["plans/f/tasks/01-a.md"], **kwargs)
            self.check(text, "planner")
            self.assertTrue(text.startswith("Your task:"))
            self.assertEqual(text.count(contract.ending("planner")), 1)

    def test_the_scout_prompt_puts_the_section_before_role(self):
        text = scouts.prompt("You are a scout.", "builder", "What does it do?", workdir="w")
        self.check(text, "scout")
        self.assertLess(text.index(HEADING), text.index("ROLE: builder"))

    def test_planning_and_review_separate_red_replay_from_current_checks(self):
        for phase in ("plan", "plan-review"):
            with self.subTest(phase=phase):
                text = prompts.plan(phase, SCRIPTS, "f", "draft/", "The brief", findings="Recheck proof")
                self.assertIn("test-only commit", text)
                self.assertIn("complete file list", text)
                self.assertIn("product assertion", text)
                self.assertIn("timeout", text)
                self.assertIn("exactly one match", text)
                self.assertIn("adjacent context", text)
                self.assertIn("disposable copy", text)
                self.assertIn("outside the plan tree", text)
                self.assertIn(".feature-flow/state/", text)
        self.assertIn("git diff-tree --no-commit-id --name-only --no-renames -r", prompts.plan(
            "plan", SCRIPTS, "f", "draft/", "The brief"))
        repair = prompts.replan(SCRIPTS, "f", "plans/f", [], repair="tasks/01-a.md")
        self.assertIn("test-only commit", repair)
        self.assertIn("exactly one match in the named scope", repair)

    def test_the_ending_sentence_is_written_only_in_the_contract_module(self):
        holders = [p.relative_to(ROOT).as_posix() for p in sorted((ROOT / "feature_flow").rglob("*.py"))
                   if "final reply must end" in p.read_text(encoding="utf-8") and p.name != "contract.py"]
        self.assertEqual(holders, [])


class Planning(Case):
    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)
        for folder in ("guides", "agents"):
            shutil.copytree(str(ROOT / folder), str(self.repo.path(".feature-flow/" + folder)))
        self.repo.path("q.md").write_text("How does the code export rows today?\n", encoding="utf-8")
        self.repo.path("brief.md").write_text("Feature: g\n", encoding="utf-8")
        self.repo.commit("guides and a brief")

    def flow(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith("FLOW_")}
        env["FLOW_CODEINTEL"] = "off"
        done = subprocess.run([sys.executable, "scripts/flow.py", "g"] + list(args), cwd=str(self.repo.dir),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout.strip()

    def test_the_consult_prompt_of_each_role(self):
        self.flow("plan-prompt", "brief.md")
        for role in ("architect", "designer", "po"):
            text = self.flow("consult-prompt", role, "q.md")
            self.check(text, "consultant")
            self.assertTrue(text.rstrip().endswith("`ANSWER: GIVEN` or `ANSWER: USER`."), text[-80:])

    def test_the_brainstorm_prompt_of_each_helper(self):
        for helper, role, end in (("scout", "scout", "change nothing."), ("web", "scout", "change nothing."),
                                  ("architect", "consultant", "`ANSWER: GIVEN` or `ANSWER: USER`."),
                                  ("designer", "consultant", "`ANSWER: GIVEN` or `ANSWER: USER`."),
                                  ("po", "consultant", "`ANSWER: GIVEN` or `ANSWER: USER`."),
                                  ("skeptic", "skeptic", "`SKEPTIC: DONE`."), ("ux", "lens", "`LENS: DONE`.")):
            with self.subTest(helper=helper):
                counts = self.repo.path(".feature-flow/state/brainstorm-g.helpers")
                if counts.exists():
                    counts.unlink()
                text = self.flow("brainstorm-prompt", helper, "q.md")
                self.check(text, role)
                self.assertTrue(text.endswith(end), text[-80:])
