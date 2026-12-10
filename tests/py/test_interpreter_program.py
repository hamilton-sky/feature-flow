"""The program a version 3 flow compiles to, and the interpreter walk over it."""

import sys
import unittest
from copy import deepcopy
from importlib.util import find_spec
from types import SimpleNamespace
from unittest import mock

from helpers import ROOT

sys.path.insert(0, str(ROOT))
from feature_flow.conductor import interpreter
from feature_flow.conductor.errors import Stop
from feature_flow.conductor.handlers import HANDLERS
from feature_flow.conductor.handlers._result import Result
from feature_flow.plan.block_catalog import validate_flow
from feature_flow.plan.block_modes_v3 import mode_flow_v3
from feature_flow.plan.block_program import compile_program
from feature_flow.plan.modes import ORDER

needs_jsonschema = unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")
BUILD = tuple(mode for mode in ORDER if mode != "explore")
FEATURE_RUN = ["base-gate", "tester", "tickets", "remainder-checkpoint", "acceptance-run", "acceptance-fixes",
               "feature-review", "feature-review-fixes", "plan-repair", "handoff"]


def ids(steps):
    return [step["id"] for step in steps]


class FakeConductor:
    def __init__(self):
        self.events = []

    def log(self, event):
        self.events.append(event)


def program_of(*steps, approved=False):
    program = compile_program({"version": 3, "flow": "feature", "steps": [
        {"id": "build-approved", "type": "when", "inputs": {"then": [s["id"] for s in steps]}}, *steps]})
    return SimpleNamespace(**{**program.__dict__, "approved": approved})


def step(name, kind="command"):
    return {"id": name, "type": kind, "inputs": {}}


class CompileTest(unittest.TestCase):
    def test_feature_run_level_order(self):
        self.assertEqual(ids(compile_program(mode_flow_v3("feature")).run_steps), FEATURE_RUN)

    def test_every_mode_ticket_steps_equal_the_loop_inputs(self):
        for mode in BUILD:
            flow = mode_flow_v3(mode)
            loop = next(s for s in flow["steps"] if s["type"] == "for_each_ticket")
            program = compile_program(flow)
            self.assertEqual(ids(program.ticket_steps), loop["inputs"]["steps"], mode)
            self.assertEqual(ids(program.run_steps).count("tickets"), 1, mode)
            self.assertEqual(program.hooks, {}, mode)

    def test_every_mode_run_steps_keep_the_run_level_order(self):
        for mode in BUILD:
            run = ids(compile_program(mode_flow_v3(mode)).run_steps)
            self.assertLess(run.index("tester"), run.index("tickets"), mode)
            self.assertLess(run.index("tickets"), run.index("acceptance-run"), mode)
            self.assertLess(run.index("acceptance-run"), run.index("acceptance-fixes"), mode)
            self.assertIn("plan-repair", run, mode)
            self.assertEqual(run[-1], "handoff", mode)

    def test_pre_plan_stops_before_build_approval(self):
        program = compile_program(mode_flow_v3("feature"))
        self.assertEqual(ids(program.pre_plan),
                         ["brainstorm", "plan-scouts", "plan", "plan-review", "plan-approval"])

    def test_explore_has_only_pre_plan_steps(self):
        program = compile_program(mode_flow_v3("explore"))
        self.assertEqual(program.run_steps, ())
        self.assertEqual(ids(program.pre_plan),
                         ["setup", "explore", "go-no-go", "feature-on-go", "careful-on-go"])

    def test_steps_keep_their_dicts(self):
        flow = mode_flow_v3("feature")
        program = compile_program(flow)
        by_id = {s["id"]: s for s in flow["steps"]}
        for found in (*program.pre_plan, *program.run_steps, *program.ticket_steps):
            self.assertIs(found, by_id[found["id"]])

    def test_tester_after_ticket_is_a_hook_not_a_run_step(self):
        flow = mode_flow_v3("feature")
        tester = next(s for s in flow["steps"] if s["id"] == "tester")
        tester["inputs"]["after_ticket"] = "01"
        program = compile_program(flow)
        self.assertNotIn("tester", ids(program.run_steps))
        self.assertEqual(ids(program.hooks["01"]), ["tester"])
        self.assertIs(program.hooks["01"][0], tester)

    def test_needs_beat_document_position(self):
        flow = mode_flow_v3("feature")
        steps = flow["steps"]
        review = next(s for s in steps if s["id"] == "feature-review")
        steps.remove(review)
        steps.insert(next(i for i, s in enumerate(steps) if s["id"] == "acceptance-run"), review)
        run = ids(compile_program(flow).run_steps)
        self.assertLess(run.index("acceptance-fixes"), run.index("feature-review"))

    def test_acceptance_run_moved_before_the_feature_review(self):
        flow = mode_flow_v3("feature")
        steps = flow["steps"]
        review = next(s for s in steps if s["id"] == "feature-review")
        review["needs"] = ["remainder-checkpoint"]
        for name in ("acceptance-run", "acceptance-fixes"):
            moved = next(s for s in steps if s["id"] == name)
            steps.remove(moved)
            steps.insert(steps.index(review), moved)
        run = ids(compile_program(flow).run_steps)
        self.assertEqual(run[run.index("acceptance-run"):run.index("feature-review") + 1],
                         ["acceptance-run", "acceptance-fixes", "feature-review"])

    def test_acceptance_run_moved_after_the_feature_review(self):
        flow = mode_flow_v3("feature")
        steps = flow["steps"]
        review = next(s for s in steps if s["id"] == "feature-review")
        review["needs"] = ["remainder-checkpoint"]
        for name in ("acceptance-run", "acceptance-fixes"):
            moved = next(s for s in steps if s["id"] == name)
            steps.remove(moved)
            steps.insert(steps.index(review) + 1, moved)
        run = ids(compile_program(flow).run_steps)
        self.assertLess(run.index("feature-review"), run.index("acceptance-run"))

    def test_needs_cycle_is_an_error(self):
        flow = deepcopy(mode_flow_v3("fix"))
        for s in flow["steps"]:
            if s["id"] == "acceptance-run":
                s["needs"] = ["acceptance-fixes"]
        with self.assertRaises(ValueError):
            compile_program(flow)

    @needs_jsonschema
    def test_a_hooked_tester_flow_is_still_a_valid_flow(self):
        flow = mode_flow_v3("feature")
        next(s for s in flow["steps"] if s["id"] == "tester")["inputs"]["after_ticket"] = "01"
        self.assertTrue(validate_flow(flow)["valid"])


class HandlersTest(unittest.TestCase):
    def test_every_scope_and_type_has_a_handler(self):
        for scope in ("pre_plan", "run", "ticket"):
            for kind in ("command", "gate", "run_check", "review", "agent", "when", "decide", "ask_human",
                         "for_each_ticket", "parallel", "scout", "consult", "brainstorm", "plan_repair",
                         "handoff", "tester", "acceptance_run", "fix_tickets"):
                self.assertIn((scope, kind), HANDLERS)

    def test_the_default_handler_does_nothing(self):
        self.assertIsNone(HANDLERS[("run", "gate")](FakeConductor(), step("x", "gate"), {}))

    def test_two_non_default_modules_claiming_one_key_is_an_import_error(self):
        from feature_flow.conductor import handlers

        def fake_path(names):
            files = [SimpleNamespace(stem=name) for name in names]
            return lambda _file: SimpleNamespace(parent=SimpleNamespace(glob=lambda pattern: files))

        def module(name):
            return SimpleNamespace(HANDLES={("run", "gate"): lambda c, s, x: None})

        with mock.patch.object(handlers, "Path", fake_path(["_default", "a", "b"])), \
                mock.patch.object(handlers.importlib, "import_module",
                                  side_effect=lambda full: module(full) if not full.endswith("_default")
                                  else SimpleNamespace(HANDLES={("run", "gate"): None})):
            with self.assertRaises(ImportError):
                handlers._build()

    def test_a_module_replaces_the_default(self):
        from feature_flow.conductor import handlers

        def fake_path(names):
            files = [SimpleNamespace(stem=name) for name in names]
            return lambda _file: SimpleNamespace(parent=SimpleNamespace(glob=lambda pattern: files))

        def mine(c, s, x):
            return None

        modules = {"_default": SimpleNamespace(HANDLES={("run", "gate"): None}),
                   "mine": SimpleNamespace(HANDLES={("run", "gate"): mine})}
        with mock.patch.object(handlers, "Path", fake_path(["mine", "_default"])), \
                mock.patch.object(handlers.importlib, "import_module",
                                  side_effect=lambda full: modules[full.rsplit(".", 1)[1]]):
            self.assertIs(handlers._build()[("run", "gate")], mine)


class WalkTest(unittest.TestCase):
    def walk(self, program, handlers, scope="run"):
        c = FakeConductor()
        calls = []

        def handler(name, result):
            def call(conductor, found, ctx):
                calls.append((found["id"], ctx))
                return result
            return call

        table = {(scope, "command"): None}
        table.update({(scope, kind): handler(kind, result) for kind, result in handlers.items()})
        with mock.patch.object(interpreter, "program_for", return_value=program), \
                mock.patch.object(interpreter, "HANDLERS", table):
            return c, calls, interpreter.walk(c, scope, "ctx")

    def test_calls_handlers_in_program_order_and_returns_none_when_all_pass(self):
        program = program_of(step("a"), step("b", "gate"), step("c"))
        c, calls, result = self.walk(program, {"command": None, "gate": None})
        self.assertEqual([name for name, _ in calls], ["a", "b", "c"])
        self.assertEqual({ctx for _, ctx in calls}, {"ctx"})
        self.assertIsNone(result)
        self.assertEqual(c.events, [])

    def test_returns_the_first_result_at_once(self):
        program = program_of(step("a"), step("b", "gate"), step("c"))
        first = Result("DO THIS", ran=False)
        c, calls, result = self.walk(program, {"command": first, "gate": None})
        self.assertIs(result, first)
        self.assertEqual([name for name, _ in calls], ["a"])

    def test_logs_a_ran_step_only_with_a_version_3_flow(self):
        for approved, expected in ((True, ["BLOCK-STEP a"]), (False, [])):
            program = program_of(step("a"), approved=approved)
            c, _, result = self.walk(program, {"command": Result("LINE", ran=True)})
            self.assertEqual(result.line, "LINE")
            self.assertEqual(c.events, expected, approved)

    def test_a_step_that_did_not_run_is_not_logged(self):
        program = program_of(step("a"), approved=True)
        c, _, _ = self.walk(program, {"command": Result("LINE", ran=False)})
        self.assertEqual(c.events, [])

    def test_a_missing_handler_stops_before_any_handler_runs(self):
        program = program_of(step("a"), step("b", "gate"))
        c = FakeConductor()
        calls = []
        table = {("run", "command"): lambda *args: calls.append(args)}
        with mock.patch.object(interpreter, "program_for", return_value=program), \
                mock.patch.object(interpreter, "HANDLERS", table):
            with self.assertRaises(Stop) as caught:
                interpreter.walk(c, "run", None)
        self.assertEqual(str(caught.exception), "Block Flow step b has no handler for type gate")
        self.assertEqual(calls, [])

    def test_the_ticket_scope_walks_the_ticket_steps(self):
        flow = mode_flow_v3("fix")
        program = compile_program(flow)
        seen = []
        table = {("ticket", s["type"]): (lambda c, found, ctx: seen.append(found["id"])) for s in program.ticket_steps}
        with mock.patch.object(interpreter, "program_for", return_value=program), \
                mock.patch.object(interpreter, "HANDLERS", table):
            interpreter.walk(FakeConductor(), "ticket", None)
        self.assertEqual(seen, ids(program.ticket_steps))

    def test_the_pre_plan_scope_walks_the_pre_plan_steps(self):
        program = compile_program(mode_flow_v3("fix"))
        seen = []
        table = {("pre_plan", s["type"]): (lambda c, found, ctx: seen.append(found["id"])) for s in program.pre_plan}
        with mock.patch.object(interpreter, "program_for", return_value=program), \
                mock.patch.object(interpreter, "HANDLERS", table):
            interpreter.walk(FakeConductor(), "pre_plan", None)
        self.assertEqual(seen, ["diagnose", "diagnosis-approval"])


class ProgramForTest(unittest.TestCase):
    def conductor(self, mode):
        c = FakeConductor()
        c.settings = SimpleNamespace(mode=mode)
        return c

    def test_no_approved_flow_compiles_the_template_of_the_mode(self):
        with mock.patch.object(interpreter, "active", return_value=None):
            program = interpreter.program_for(self.conductor("feature"))
        self.assertEqual(ids(program.run_steps), FEATURE_RUN)
        self.assertFalse(program.approved)

    def test_a_plan_with_no_mode_is_a_fix(self):
        with mock.patch.object(interpreter, "active", return_value=None):
            program = interpreter.program_for(self.conductor(""))
        self.assertEqual(ids(program.pre_plan), ["diagnose", "diagnosis-approval"])

    def test_a_version_1_or_2_flow_runs_the_template_and_is_not_approved(self):
        data = {"mode": "small", "path": "p", "plan_revision": "r", "flow_digest": "d"}
        with mock.patch.object(interpreter, "active", return_value=data), \
                mock.patch.object(interpreter, "_approved_v3", return_value=None):
            program = interpreter.program_for(self.conductor("feature"))
        self.assertFalse(program.approved)
        self.assertIn("feature-review", ids(program.run_steps))
        self.assertNotIn("brainstorm", ids(program.pre_plan))

    def test_an_approved_version_3_flow_is_compiled_and_marked(self):
        flow = mode_flow_v3("fix")
        with mock.patch.object(interpreter, "active", return_value={"mode": "fix"}), \
                mock.patch.object(interpreter, "_approved_v3", return_value=flow):
            program = interpreter.program_for(self.conductor("fix"))
        self.assertTrue(program.approved)
        self.assertEqual(ids(program.run_steps), ids(compile_program(flow).run_steps))


if __name__ == "__main__":
    unittest.main()
