"""Story 1: every prompt the conductor builds carries the `## Do and don't` section and the contract's ending.

Each test builds one kind of prompt through scripts/flow.py (or the public prompt builders the spec names) in a
throwaway repo with fixture roles and guides, and reads the prompt as the agent would."""

import importlib.util
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from acc_support import (ACCEPT, CHECK, FAIL, HEADING, PASS, PASSES_WHEN_BUILT, PYTHON, ROOT, SPEC, T1, T2, Drive,
                         Repo, load_contract, ticket)

SECOND = "=== SECOND REVIEWER ==="
ASKS_TOO_MUCH = PASSES_WHEN_BUILT.replace("== 'done'", "== 'done!'")
READ_ONLY = ("reviewer", "scout", "consultant", "plan-reviewer", "lens", "skeptic", "decider")

# role key -> the old last lines a prompt of that role still names in backticks, and the prefix its Do list gives
OLD = {"builder": ((), ""), "tester": ((), ""), "scout": ((), ""),
       "reviewer": (("REVIEW: PASS", "REVIEW: FAIL"), "REVIEW:"),
       "consultant": (("ANSWER: GIVEN", "ANSWER: USER"), "ANSWER:"),
       "planner": (("PLAN: READY", "PLAN: QUESTIONS"), "PLAN:"),
       "plan-reviewer": (("PLAN-REVIEW: PASS", "PLAN-REVIEW: FAIL"), "PLAN-REVIEW:"),
       "lens": (("LENS: DONE",), "LENS:"), "skeptic": (("SKEPTIC: DONE",), "SKEPTIC:"),
       "decider": ((), "DECIDE:")}


class PromptCase(Drive):
    """Drive plus the checks every prompt must pass."""

    def parts(self, prompt, role):
        return prompt.split("\n%s\n" % SECOND) if role == "reviewer" and SECOND in prompt else [prompt]

    def check(self, prompt, role, what, parts=1, old_line=True):
        """The prompt holds the section `parts` times, the section's lists, the old last line, and the role's additions.
        old_line False for a prompt that never named its role's old last line (the Block Flow repair prompt)."""
        self.assertTrue(prompt.strip(), what + ": the prompt is empty")
        self.check_section(prompt, parts, what)
        olds, prefix = OLD[role]
        for old in olds if old_line else ():
            self.assertIn("`%s`" % old, prompt, "%s: the old last line `%s` is no longer named" % (what, old))
        sections = self.sections(prompt)
        for section in sections:
            do, dont = re.split(r"(?m)^\W*Don't:", section, maxsplit=1)
            if old_line:
                self.assertIn(prefix, do, "%s: the Do list does not give the %s ending line" % (what, prefix))
            if role in READ_ONLY:
                self.assertIn("edit", dont.lower(), what + ": a read-only role is not told never to edit a file")
                self.assertIn("commit", dont.lower(), what + ": a read-only role is not told never to commit")
            if role == "builder":
                self.assertIn("Status: resolved", do, what + ": the builder's Do list does not say to resolve")
                self.assertIn("## Ask:", do, what + ": the builder's Do list does not say how to ask")
            if role == "reviewer":
                self.assertIn("MET (conductor)", do, what + ": the reviewer's Do list has no MET (conductor) rule")
                self.assertIn("conductor note", do, what + ": MET (conductor) is not tied to a conductor note")
                self.assertIn("## Question", do, what + ": the reviewer's Do list does not say how to ask")
        # the section sits before the task part
        for part in self.parts(prompt, role):
            if HEADING in part:
                for marker in ("\nYour task:", "\nROLE: "):
                    if marker in part:
                        self.assertLess(part.index(HEADING), part.index(marker),
                                        what + ": the section must come before the task part")

    def check_planner(self, prompt, what):
        do = re.split(r"(?m)^\W*Don't:", self.sections(prompt)[0], maxsplit=1)[0].lower()
        for word in ("answer", "resolved", "acceptance test"):
            self.assertIn(word, do, "%s: the planner's Do list does not say that a ticket proving the bar records "
                                    "its results in its Answer and resolves (missing %r)" % (what, word))

    def plan(self, plan=(("01-a", "A", "—", ["Level: 2"]),), **kw):
        kw.setdefault("FLOW_SCOUTS", "off")
        kw.setdefault("FLOW_TICKETS_PER_SESSION", "99")
        self.setup_plan(plan, **kw)

    def to_review(self):
        self.assertTrue(self.next().startswith("BUILD"))
        self.build(T1)
        self.assertTrue(self.next().startswith("REVIEW"))


class BuildPrompts(PromptCase):
    # - Each of these prompts contains the heading line `## Do and don't` exactly once: the BUILD prompt (single ticket ...
    def test_the_build_prompt_of_a_single_ticket(self):
        self.plan()
        self.assertTrue(self.next().startswith("BUILD"))
        self.check(self.prompt(), "builder", "BUILD single")

    # - ... retry ...
    def test_the_build_prompt_of_a_retry(self):
        self.plan()
        self.to_review()
        self.assertEqual(self.verdict(FAIL), (0, "OK"))
        self.assertTrue(self.next().startswith("BUILD"))
        self.check(self.prompt(), "builder", "BUILD retry")

    # - ... lane ... Edge case: a prompt built for a lane has the section once, after the lane rewrite.
    def test_the_build_prompt_of_a_lane(self):
        self.plan((("01-a", "A", "—", ["Level: 2", "Touches: a/"]), ("02-b", "B", "—", ["Level: 2", "Touches: b/"])),
                  FLOW_LANES="2")
        self.next()
        self.next()
        prompt = self.prompt("1")
        self.assertIn("lane", prompt.lower())
        self.check(prompt, "builder", "BUILD lane")

    # - ... and batch. Edge case: a batch build prompt has the section once, for the builder.
    def test_the_build_prompt_of_a_batch(self):
        self.plan((("01-a", "A", "—", ["Level: 1", "Touches: a/"]), ("02-b", "B", "—", ["Level: 1", "Touches: b/"])),
                  FLOW_FAST="1")
        self.assertTrue(self.next().startswith("BUILD"))
        self.check(self.prompt(), "builder", "BUILD batch")


class ReviewPrompts(PromptCase):
    # - the REVIEW prompt of each pass (spec ...
    def test_the_spec_review_prompt(self):
        self.plan((("01-a", "A", "—", ["Level: 2", "Review: full"]),))
        self.to_review()
        prompt = self.prompt()
        self.assertIn("(spec pass)", prompt)
        self.check(prompt, "reviewer", "REVIEW spec")

    # - ... quality ...
    def test_the_quality_review_prompt(self):
        self.plan((("01-a", "A", "—", ["Level: 2", "Review: full"]),))
        self.to_review()
        self.assertEqual(self.verdict(PASS), (0, "OK"))
        self.assertTrue(self.next().startswith("REVIEW"))
        prompt = self.prompt()
        self.assertIn("(quality pass)", prompt)
        self.check(prompt, "reviewer", "REVIEW quality")

    # - ... single ...
    def test_the_single_review_prompt(self):
        self.plan()
        self.to_review()
        prompt = self.prompt()
        self.assertIn("(single pass)", prompt)
        self.check(prompt, "reviewer", "REVIEW single")

    # - ... both parts of a pair (a pair review's prompt once in each of its two parts).
    def test_both_parts_of_a_pair_review_prompt(self):
        self.plan(FLOW_REVIEWERS="2")
        self.to_review()
        prompt = self.prompt()
        self.assertEqual(len(prompt.split("\n%s\n" % SECOND)), 2)
        self.check(prompt, "reviewer", "REVIEW pair", parts=2)
        for part in prompt.split("\n%s\n" % SECOND):
            self.check_section(part, 1, "REVIEW pair part")

    # - the feature review prompt
    def test_the_feature_review_prompt(self):
        self.plan((("01-a", "A", "—", ["Level: 1"]),), FLOW_FAST="1")
        self.assertTrue(self.next().startswith("BUILD"))
        self.build(T1)
        self.assertTrue(self.next().startswith("REVIEW plans/f all"))
        self.check(self.prompt(), "reviewer", "REVIEW feature")


class TesterPrompts(PromptCase):
    def acceptance_plan(self):
        self.plan((("01-t", "T", "—", ["Level: 2"]),), commands="Acceptance: `%s %s`\n" % (PYTHON, ACCEPT), spec=SPEC)

    # - the TEST prompt (writing tests ...
    def test_the_test_prompt_for_writing_tests(self):
        self.acceptance_plan()
        self.assertTrue(self.next().startswith("TEST"))
        self.check(self.prompt(), "tester", "TEST write")

    # - ... and changing ruled tests).
    def test_the_test_prompt_for_changing_ruled_tests(self):
        self.acceptance_plan()
        fix = "plans/f/tasks/02-acceptance-fixes-1.md"
        self.next()
        self.write(ACCEPT, ASKS_TOO_MUCH)
        self.repo.commit("test(f): acceptance tests")
        self.assertTrue(self.next().startswith("BUILD"))
        self.build("plans/f/tasks/01-t.md", {"feature.txt": "done\n"})
        self.assertTrue(self.next().startswith("REVIEW"))
        self.verdict(PASS)
        self.assertTrue(self.next().startswith("BUILD %s" % fix))
        self.append(fix, "\n## Ask: po\n\ncheck.py wants 'done!', but the spec says 'done'.\n")
        self.assertTrue(self.next().startswith("ASK po"))
        self.verdict("## Answer\n\nThe spec says done.\n\nRULING: TEST WRONG\n\nANSWER: GIVEN\n")
        self.assertTrue(self.next().startswith("BUILD %s" % fix))
        self.repo.set_status(fix, "resolved")
        self.repo.commit("feat: nothing to fix in the code")
        self.assertTrue(self.next().startswith("REVIEW"))
        self.verdict(PASS)
        line = self.next()
        self.assertTrue(line.startswith("TEST plans/f"), line)
        prompt = self.prompt()
        self.assertIn("the product owner ruled some acceptance tests of the feature `f` wrong", prompt)
        self.check(prompt, "tester", "TEST ruled")


class AskPrompts(PromptCase):
    # - the ASK prompt for each role (`architect`, `designer`, `po`, `tester`, `reviewer`)
    def test_the_ask_prompt_of_each_role(self):
        for role in ("architect", "designer", "po", "tester", "reviewer"):
            with self.subTest(role=role):
                self.plan()
                self.assertTrue(self.next().startswith("BUILD"))
                self.append(T1, "\n## Ask: %s\n\nWhat should the %s decide here?\n" % (role, role))
                self.assertTrue(self.next().startswith("ASK %s" % role))
                prompt = self.prompt()
                self.assertIn("What should the %s decide here?" % role, prompt)
                self.check(prompt, "consultant", "ASK %s" % role)


class ScoutPrompts(PromptCase):
    def scout_prompts(self):
        rc, out = self.flow("scouts")
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.startswith("SCOUT"), out)
        found = []
        for line in out.splitlines():
            rc, text = self.flow("scout-prompt", line.split()[1])
            self.assertEqual(rc, 0, text)
            found.append(text)
        return found

    # - every scout prompt (build ...
    def test_the_build_phase_scout_prompts(self):
        self.plan((("01-a", "A", "—", ["Level: 3"]),), FLOW_SCOUTS="on")
        self.assertTrue(self.next().startswith("BUILD"))
        for prompt in self.scout_prompts():
            self.check(prompt, "scout", "scout (build)")

    # - ... review ...
    def test_the_review_phase_scout_prompts(self):
        self.plan((("01-a", "A", "—", ["Level: 3"]),), FLOW_SCOUTS="on")
        self.to_review()
        for prompt in self.scout_prompts():
            self.check(prompt, "scout", "scout (review)")

    # - ... and consult phases ...
    def test_the_consult_phase_scout_prompts(self):
        self.plan(FLOW_SCOUTS="on")
        self.assertTrue(self.next().startswith("BUILD"))
        self.append(T1, "\n## Ask: designer\n\nWhich empty state?\n")
        self.assertTrue(self.next().startswith("ASK designer"))
        prompts = self.scout_prompts()
        self.assertTrue(prompts)
        for prompt in prompts:
            self.assertIn("ROLE: designer", prompt)
            self.check(prompt, "scout", "scout (consult)")

    # - ... and the plan scouts `flow-scout` and `flow-web`
    def test_the_plan_scout_prompts(self):
        self.setup_plan((("01-a", "A", "—", ["Level: 2"]),), start=False)
        self.write("brief.md", "Feature: g\nWhat: a thing\nThe bar: `true` exits 0\n")
        self.repo.commit("brief")
        rc, out = self.other("g", "plan-scouts", "brief.md")
        self.assertEqual(rc, 0, out)
        agents = [line.split()[2] for line in out.splitlines() if line.startswith("SCOUT")]
        self.assertEqual(sorted(agents), ["flow-scout", "flow-web"])
        for line in out.splitlines():
            rc, prompt = self.other("g", "plan-scout-prompt", line.split()[1])
            self.assertEqual(rc, 0, prompt)
            self.check(prompt, "scout", "plan scout %s" % line.split()[2])


class PlanningPrompts(PromptCase):
    def draft(self):
        """A brief for the feature g and the planner's prompt for it, then a draft plan for the plan reviewer."""
        self.setup_plan((("01-a", "A", "—", ["Level: 2"]),), start=False)
        self.write("brief.md", "Feature: g\nWhat: a thing\nThe bar: `true` exits 0\n")
        self.repo.commit("brief")
        rc, prompt = self.other("g", "plan-prompt", "brief.md")
        self.assertEqual(rc, 0, prompt)
        return prompt

    # - `plan-prompt` ... and Do list: "a ticket that proves the bar records its results in its Answer and resolves"
    def test_the_plan_prompt(self):
        prompt = self.draft()
        self.check(prompt, "planner", "plan-prompt")
        self.check_planner(prompt, "plan-prompt")

    # - `plan-review-prompt`
    def test_the_plan_review_prompt(self):
        self.draft()
        draft = ".feature-flow/state/draft/g"
        self.write(draft + "/tasks/01-a.md", ticket("A", "—", ["Level: 2"]))
        for name in ("spec", "map", "learnings", "commands"):
            self.write("%s/%s.md" % (draft, name), "# %s\n" % name)
        rc, prompt = self.other("g", "plan-review-prompt")
        self.assertEqual(rc, 0, prompt)
        self.check(prompt, "plan-reviewer", "plan-review-prompt")

    # - `replan-prompt` (fold ...
    def test_the_replan_prompt_that_folds(self):
        self.plan((("01-a", "A", "—", ["Level: 2"]), ("02-b", "B", "01", ["Level: 2"]), ("03-c", "C", "02", ["Level: 2"])))
        rc, prompt = self.flow("replan-prompt")
        self.assertEqual(rc, 0, prompt)
        self.check(prompt, "planner", "replan-prompt fold")
        self.check_planner(prompt, "replan-prompt fold")

    # - ... repair ...
    def test_the_replan_prompt_that_repairs(self):
        self.plan((("01-a", "A", "—", ["Level: 2"]), ("02-b", "B", "01", ["Level: 2"])))
        self.assertTrue(self.next().startswith("BUILD"))
        rc, prompt = self.flow("replan-prompt", "repair")
        self.assertEqual(rc, 0, prompt)
        self.check(prompt, "planner", "replan-prompt repair")
        self.check_planner(prompt, "replan-prompt repair")

    # - `consult-prompt`
    def test_the_consult_prompt(self):
        for role in ("architect", "designer", "po"):
            with self.subTest(role=role):
                self.setup_plan((("01-a", "A", "—", ["Level: 2"]),), start=False)
                self.write("q.md", "Which storage fits a 10k row export?\n")
                rc, prompt = self.other("g", "consult-prompt", role, "q.md")
                self.assertEqual(rc, 0, prompt)
                self.assertIn("Which storage fits", prompt)
                self.check(prompt, "consultant", "consult-prompt %s" % role)


class BrainstormPrompts(PromptCase):
    LENSES = ("positive", "researcher", "open-minded", "artistic", "ux", "security")
    ENDINGS = {"scout": "change nothing.", "web": "change nothing.",
               "architect": "`ANSWER: GIVEN` or `ANSWER: USER`.", "designer": "`ANSWER: GIVEN` or `ANSWER: USER`.",
               "po": "`ANSWER: GIVEN` or `ANSWER: USER`.", "skeptic": "`SKEPTIC: DONE`."}

    ROLE = {"scout": "scout", "web": "scout", "architect": "consultant", "designer": "consultant",
            "po": "consultant", "skeptic": "skeptic"}

    def brainstorm(self, helper):
        self.setup_plan((("01-a", "A", "—", ["Level: 2"]),), start=False)
        shutil.copytree(str(ROOT / "guides" / "lenses"), str(self.repo.path("guides/lenses")))
        self.write("q.md", "How does the code export rows today?\n")
        rc, prompt = self.other("g", "brainstorm-prompt", helper, "q.md", FLOW_SCOUTS="on")
        self.assertEqual(rc, 0, prompt)
        return prompt

    # - `brainstorm-prompt` for every helper (`scout`, `web`, `architect`, `designer`, `po`, `skeptic` ...
    # - ... the brainstorm prompts still end with the same text they end with today.
    def test_the_brainstorm_prompt_of_each_helper(self):
        for helper, ending in sorted(self.ENDINGS.items()):
            with self.subTest(helper=helper):
                prompt = self.brainstorm(helper)
                self.check(prompt, self.ROLE[helper], "brainstorm %s" % helper)
                self.assertTrue(prompt.rstrip().endswith(ending), prompt[-120:])

    # - ... and each lens)
    def test_the_brainstorm_prompt_of_each_lens(self):
        for lens in self.LENSES:
            with self.subTest(lens=lens):
                prompt = self.brainstorm(lens)
                self.check(prompt, "lens", "brainstorm lens %s" % lens)
                self.assertTrue(prompt.rstrip().endswith("`LENS: DONE`."), prompt[-120:])


try:
    import jsonschema  # noqa: F401
    HAVE_BLOCKS = True
except ImportError:
    HAVE_BLOCKS = False


@unittest.skipUnless(HAVE_BLOCKS, "requires the optional blocks extra")
class BlockFlowPrompts(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(ROOT))
        from feature_flow.plan.block_modes import mode_flow
        self.mode_flow = mode_flow
        self.repo = Repo(tickets=(("01-a", "Sign in", "—"),))
        self.addCleanup(self.repo.close)
        self.homes = {}
        for name in ("CLAUDE_HOME", "AGENTS_HOME", "FEATURE_FLOW_HOME"):
            holder = tempfile.TemporaryDirectory()
            self.addCleanup(holder.cleanup)
            self.homes[name] = holder.name
        for folder in ("agents", "guides"):
            shutil.copytree(str(ROOT / folder), str(self.repo.path(folder)))

    def commands(self, mode, extra=""):
        self.repo.path("plans/f/commands.md").write_text(
            "# Commands\n\nMode: %s\n%sBuild: `\"%s\" -c pass`\nTest: `\"%s\" -c pass`\n"
            % (mode, extra, sys.executable, sys.executable), encoding="utf-8")

    def start(self, **env):
        rc, out = self.repo.flow("start", FLOW_SCOUTS="off", **dict(self.homes, **env))
        self.assertEqual(rc, 0, out)
        self.token = out.split()[1]

    def flow(self, *args):
        return self.repo.flow(*args, FLOW_SESSION=self.token, FLOW_SCOUTS="off", **self.homes)

    # - the Block Flow `decide <step> prompt` for a decide step.
    def test_the_decide_prompt(self):
        step = {"id": "next-move", "type": "decide", "version": 2,
                "inputs": {"by": "flow-architect", "question": "This ticket failed twice. What next?",
                           "options": [{"id": "rebuild", "label": "Build again", "then": ["build"]},
                                       {"id": "halt", "label": "Stop for the user", "then": ["stop"]}],
                           "default": "halt", "max": 1}, "reason": "A fresh architect reads the findings."}
        when = {"id": "twice-failed", "type": "when", "version": 2, "at": "on_fail",
                "inputs": {"condition": {"failures": {"at_least": 2}}, "then": ["next-move"]},
                "reason": "Two failed rounds usually mean the plan, not the code."}
        self.commands("careful")
        flow = self.mode_flow("careful")
        flow["version"] = 2
        {s["id"]: s for s in flow["steps"]}["tickets"]["inputs"]["steps"].append("twice-failed")
        flow["steps"] += [when, step]
        self.repo.path("plans/f/flow.json").write_text(json.dumps(flow, indent=2) + "\n", encoding="utf-8")
        self.repo.commit("plan(f): approve flow")
        self.start()
        reply = self.repo.dir.parent / (self.repo.dir.name + "-reply.txt")
        self.addCleanup(lambda: reply.unlink() if reply.exists() else None)
        reply.write_text(FAIL, encoding="utf-8")
        for name in ("a.txt", "b.txt"):
            self.assertTrue(self.flow("next")[1].startswith("BUILD"))
            self.repo.path(name).write_text("x\n", encoding="utf-8")
            self.repo.resolve("plans/f/tasks/01-a.md")
            self.assertTrue(self.flow("next")[1].startswith("REVIEW"))
            self.assertEqual(self.flow("verdict", str(reply)), (0, "OK"))
        rc, line = self.flow("next")
        self.assertTrue(line.startswith("DECIDE flow-architect"), line)
        rc, prompt = self.flow("decide", "next-move", "prompt")
        self.assertEqual(rc, 0, prompt)
        self.assertIn("DECIDE: <option id> <reason>", prompt)
        self.as_case().check(prompt, "decider", "decide prompt")

    def as_case(self):
        case = PromptCase("run")
        case.repo = self.repo
        return case

    # - The Block Flow repair prompt (`replan-prompt repair` while a Block Flow is active) still starts `Add in-scope
    #   named verification`, asks the agent only to edit `flow.json`, and says the session that started it runs
    #   `repair-check`, commits on the user's approval and runs `next`. It never tells the agent to run them.
    def test_the_block_flow_repair_prompt(self):
        self.repo.set_status("plans/f/tasks/01-a.md", "resolved")
        self.commands("fix", "Block check compat: `\"%s\" -c pass`\n" % sys.executable)
        self.repo.path("plans/f/flow.json").write_text(json.dumps(self.mode_flow("fix"), indent=2) + "\n", encoding="utf-8")
        self.repo.commit("plan(f): approve flow")
        self.start()
        rc, prompt = self.flow("replan-prompt", "repair")
        self.assertEqual(rc, 0, prompt)
        self.assertTrue(prompt.startswith("Add in-scope named verification"), prompt[:80])
        case = self.as_case()
        case.check(prompt, "planner", "Block Flow repair prompt", old_line=False)
        case.check_planner(prompt, "Block Flow repair prompt")
        self.assertIn("flow.json", prompt)
        for imperative in ("Run repair-check.", "Then run next.", "Commit the exact checked flow.json"):
            self.assertNotIn(imperative, prompt, "the repair prompt still tells the agent to do the session's steps")
        self.assertRegex(prompt, r"(?is)session[^.]*repair-check")
        self.assertRegex(prompt, r"(?is)session[^.]*\bnext\b")
        self.assertRegex(prompt, r"(?is)approval|approves")


class SourceFiles(unittest.TestCase):
    # - No source file under `feature_flow/` other than the contract module holds the words `final reply must end`:
    #   every ending sentence comes from the contract.
    def test_only_the_contract_module_holds_the_ending_sentence(self):
        contract = ROOT / "feature_flow" / "conductor" / "contract.py"
        self.assertTrue(contract.is_file(), "feature_flow/conductor/contract.py does not exist")
        holders = []
        for path in sorted((ROOT / "feature_flow").rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts and path != contract and path.suffix != ".pyc":
                if "final reply must end" in path.read_text(encoding="utf-8", errors="replace"):
                    holders.append(path.relative_to(ROOT).as_posix())
        self.assertEqual(holders, [], "ending sentences written outside the contract module")


class Builders(unittest.TestCase):
    # - Interfaces: `block(role) -> str`: the section, starting with the line `## Do and don't`;
    #   `ending(role, ...)` names the contract lines and ends with the old last line(s) in backticks.
    def test_block_starts_with_the_heading_for_every_role(self):
        contract = load_contract(self)
        for role in sorted(contract.ROLES):
            with self.subTest(role=role):
                text = contract.block(role)
                self.assertEqual(text.splitlines()[0], HEADING)
                self.assertEqual(text.count(HEADING), 1)


if __name__ == "__main__":
    unittest.main()
