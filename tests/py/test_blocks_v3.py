"""The Block Flow version 3 catalog: the eight new blocks, the version 3 rules and the package data."""

import json
import re
import sys
import tempfile
import unittest
from copy import deepcopy
from importlib.util import find_spec
from pathlib import Path

import helpers
from test_trust_runner import load_runner

sys.path.insert(0, str(helpers.ROOT))
from feature_flow.plan import block_catalog as catalog
from feature_flow.plan import block_rules_v3
from feature_flow.plan.block_modes import mode_flow
from feature_flow.plan.block_modes_v3 import mode_flow_v3

NEW = ("brainstorm", "scout", "tester", "acceptance_run", "fix_tickets", "consult", "plan_repair", "handoff")
MANY = ("brainstorm", "scout", "consult", "plan_repair", "handoff")
needs_jsonschema = unittest.skipUnless(find_spec("jsonschema"), "jsonschema is not installed")


def flow3(mode="careful"):
    """A minimal version 3 build flow: one ticket loop."""
    return {"flow": mode, "version": 3, "steps": [
        {"id": "tickets", "type": "for_each_ticket", "version": 1,
         "inputs": {"steps": ["build"], "lanes": 1}, "reason": "Build each ticket."},
        {"id": "build", "type": "agent", "version": 1, "inputs": {"role": "flow-builder", "access": "workspace"},
         "reason": "Build the ticket."},
    ]}


def floored(*without, mode="careful"):
    """A version 3 flow that keeps the floor: the mode's template, less the block types under test."""
    flow = mode_flow_v3(mode)
    gone = {s["id"] for s in flow["steps"] if s["type"] in without}
    flow["steps"] = [s for s in flow["steps"] if s["id"] not in gone]
    for s in flow["steps"]:
        if s.get("needs"):
            s["needs"] = [n for n in s["needs"] if n not in gone]
    return flow


def step(name, type_, inputs, **more):
    return dict({"id": name, "type": type_, "version": 3, "inputs": inputs, "reason": "Because the test says so."}, **more)


def with_steps(*extra, base=None):
    flow = base or flow3()
    flow["steps"].extend(deepcopy(list(extra)))
    return flow


def issues(flow):
    result = catalog.validate_flow(flow)
    return [i for i in result["issues"]]


def graph_issues(flow):
    return [i for i in issues(flow) if i["code"] == "graph"]


class V3Catalog(unittest.TestCase):
    def test_version_three_lists_every_version_two_block_and_the_eight_new_ones(self):
        entries = catalog.catalog_list(3)["blocks"]
        names = {e["type"] for e in entries}
        self.assertTrue(set(NEW) <= names)
        self.assertEqual({e["type"] for e in catalog.catalog_list(2)["blocks"]} - names, set())
        self.assertEqual({e["type"]: e["version"] for e in entries if e["version"] == 3}, {n: 3 for n in NEW})
        self.assertEqual(len(entries), 13 + len(NEW))

    def test_versions_one_and_two_are_unchanged(self):
        v1 = {"agent", "ask_human", "command", "for_each_ticket", "gate", "page", "parallel", "review",
              "run_check", "tool", "use_flow", "when"}
        self.assertEqual({e["type"] for e in catalog.catalog_list(1)["blocks"]}, v1)
        self.assertEqual({e["type"] for e in catalog.catalog_list(2)["blocks"]}, v1 | {"decide"})
        self.assertEqual(len(catalog.catalog_list()["blocks"]), 12)
        with self.assertRaises(ValueError):
            catalog.catalog_get("tester", 2)
        with self.assertRaises(ValueError):
            catalog.catalog_get("nope", 3)

    def test_scaffolds_carry_version_three_and_the_schemas(self):
        for name in NEW:
            got = catalog.catalog_get(name, 3)
            self.assertEqual((got["scaffold"]["type"], got["scaffold"]["version"]), (name, 3))
            self.assertTrue(got["input_schema"]["examples"])
            self.assertEqual(got["result_schema"]["type"], "object")
        self.assertEqual(catalog.catalog_get("decide", 3)["scaffold"]["version"], 2)
        self.assertEqual(catalog.catalog_get("agent", 3)["scaffold"]["version"], 1)

    def test_package_data_globs_cover_every_v3_file(self):
        text = (helpers.ROOT / "pyproject.toml").read_text(encoding="utf-8")
        line = next(l for l in text.splitlines() if l.startswith('"feature_flow.plan" ='))
        globs = re.findall(r'"([^"]+)"', line.split("=", 1)[1])
        base = helpers.ROOT / "feature_flow" / "plan"
        files = sorted(p for p in (base / "block_data" / "v3").rglob("*.json"))
        self.assertTrue(files)
        for path in files:
            rel = path.relative_to(base).as_posix()
            self.assertTrue(any(re.fullmatch(g.replace("*", "[^/]*"), rel) for g in globs), rel)

    def test_the_trust_digest_changes_when_a_file_is_added_under_v3(self):
        runner = load_runner()
        with tempfile.TemporaryDirectory() as tmp:
            top = Path(tmp).resolve()
            here = top / "scripts"
            here.mkdir()
            folder = top / "feature_flow" / "plan" / "block_data" / "v3"
            (folder / "blocks").mkdir(parents=True)
            (folder / "flow.schema.json").write_text("{}", encoding="utf-8")
            before = runner.digest(*runner.snapshot(here, top, "f"))
            (folder / "blocks" / "added.schema.json").write_text("{}", encoding="utf-8")
            after = runner.digest(*runner.snapshot(here, top, "f"))
        self.assertNotEqual(before, after)


@needs_jsonschema
class V3Validation(unittest.TestCase):
    def test_each_new_block_scaffold_validates_in_a_minimal_flow(self):
        for name in NEW:
            scaffold = deepcopy(catalog.catalog_get(name, 3)["scaffold"])
            flow = floored()
            at = next(i for i, s in enumerate(flow["steps"]) if s["type"] == name)
            old = flow["steps"][at]
            scaffold["id"] = old["id"]
            for key in ("needs", "after", "when", "reason"):
                if key in old:
                    scaffold[key] = old[key]
            if name == "acceptance_run":
                scaffold["inputs"]["on_fail"] = old["inputs"]["on_fail"]
            flow["steps"][at] = scaffold
            if name in MANY:
                flow["steps"][at] = old
                scaffold["id"] = name + "-added"
                scaffold.pop("needs", None)
                flow["steps"].append(scaffold)
            result = catalog.validate_flow(flow)
            self.assertEqual(result["issues"], [], name)
            self.assertTrue(result["valid"], name)

    def test_a_new_block_needs_version_three_and_its_inputs(self):
        bad = with_steps(step("t", "tester", {"after_ticket": "1"}))
        self.assertTrue(any(i["code"] == "schema" for i in issues(bad)))
        old = with_steps(dict(step("t", "tester", {}), version=1))
        self.assertTrue(any(i["code"] == "schema" for i in issues(old)))
        extra = with_steps(step("t", "tester", {"nope": 1}))
        self.assertTrue(any(i["code"] == "schema" for i in issues(extra)))

    def test_a_version_two_block_stays_valid_in_a_version_three_flow(self):
        flow = floored()
        flow["steps"].append({"id": "rev", "type": "review", "version": 2,
                              "inputs": {"reviewers": 1, "rounds": 2, "on_fail": "build", "scope": "feature"},
                              "reason": "Review the whole feature."})
        self.assertEqual(issues(flow), [])

    def test_a_tickets_step_must_exist_in_a_build_mode(self):
        flow = flow3()
        del flow["steps"][0]
        flow["steps"] = [s for s in flow["steps"] if s["id"] != "tickets"]
        flow["steps"][0]["inputs"] = {"role": "flow-builder", "access": "workspace"}
        self.assertTrue(any("for_each_ticket" in i["message"] for i in graph_issues(flow)))
        explore = deepcopy(flow)
        explore["flow"] = "explore"
        self.assertEqual(graph_issues(explore), [])
        self.assertEqual(graph_issues(flow3()), [])

    def test_at_most_one_tester_tickets_and_acceptance_run(self):
        two_testers = with_steps(step("t1", "tester", {}), step("t2", "tester", {}))
        self.assertTrue(any(i["path"] == "$.steps[3]" for i in graph_issues(two_testers)))
        self.assertEqual(graph_issues(with_steps(step("t1", "tester", {}))), [])
        second = with_steps({"id": "more", "type": "for_each_ticket", "version": 1,
                             "inputs": {"steps": ["again"], "lanes": 1}, "reason": "A second loop."},
                            {"id": "again", "type": "agent", "version": 1,
                             "inputs": {"role": "flow-builder", "access": "workspace"}, "reason": "Build again."})
        self.assertTrue(any(i["path"] == "$.steps[2]" for i in graph_issues(second)))
        fix = step("fixes", "fix_tickets", {"source": "acceptance", "max_rounds": 1}, needs=["a1"])
        ok = with_steps(step("a1", "acceptance_run", {"on_fail": "fixes"}, needs=["tickets"]), fix)
        self.assertEqual(graph_issues(ok), [])
        twice = with_steps(step("a1", "acceptance_run", {"on_fail": "fixes"}, needs=["tickets"]),
                           step("a2", "acceptance_run", {"on_fail": "fixes"}, needs=["tickets"]), fix)
        self.assertTrue(any(i["path"] == "$.steps[3]" for i in graph_issues(twice)))

    def test_tester_after_ticket_is_two_digits(self):
        ok = floored()
        next(s for s in ok["steps"] if s["type"] == "tester")["inputs"] = {"after_ticket": "01"}
        self.assertEqual(issues(ok), [])
        flow = with_steps(step("t", "tester", {"after_ticket": "1"}))
        self.assertTrue(block_rules_v3.check(flow))
        self.assertEqual(block_rules_v3.check(flow)[0]["code"], "graph")
        self.assertEqual(block_rules_v3.check(with_steps(step("t", "tester", {"after_ticket": "12"}))), [])

    def test_acceptance_run_needs_tickets_and_a_fix_tickets_on_fail(self):
        fix = step("fixes", "fix_tickets", {"source": "acceptance", "max_rounds": 1}, needs=["a1"])
        self.assertEqual(graph_issues(with_steps(step("a1", "acceptance_run", {"on_fail": "fixes"}, needs=["tickets"]), fix)), [])
        no_needs = with_steps(step("a1", "acceptance_run", {"on_fail": "fixes"}), fix)
        self.assertTrue(any("tickets" in i["message"] for i in graph_issues(no_needs)))
        wrong = with_steps(step("a1", "acceptance_run", {"on_fail": "build"}, needs=["tickets"]), fix)
        self.assertTrue(any("fix_tickets" in i["message"] for i in graph_issues(wrong)))
        gone = with_steps(step("a1", "acceptance_run", {"on_fail": "nowhere"}, needs=["tickets"]))
        self.assertTrue(any("fix_tickets" in i["message"] for i in graph_issues(gone)))

    def test_fix_tickets_needs_its_source_step(self):
        acceptance = step("a1", "acceptance_run", {"on_fail": "fixes"}, needs=["tickets"])
        fixes = step("fixes", "fix_tickets", {"source": "acceptance", "max_rounds": 1}, needs=["a1"])
        self.assertEqual(graph_issues(with_steps(acceptance, fixes)), [])
        lone = step("fixes", "fix_tickets", {"source": "acceptance", "max_rounds": 1})
        self.assertTrue(any(i["path"] == "$.steps[2]" for i in graph_issues(with_steps(lone))))
        review = {"id": "rev", "type": "review", "version": 2, "needs": ["tickets"], "reason": "Review the feature.",
                  "inputs": {"reviewers": 1, "rounds": 2, "on_fail": "build", "scope": "feature"}}
        from_review = step("rfix", "fix_tickets", {"source": "feature-review", "max_rounds": 1}, needs=["rev"])
        self.assertEqual(graph_issues(with_steps(review, from_review)), [])
        self.assertTrue(graph_issues(with_steps(from_review)))
        ticket_review = dict(deepcopy(review), inputs={"reviewers": 1, "rounds": 2, "on_fail": "build", "scope": "ticket"})
        self.assertTrue(graph_issues(with_steps(ticket_review, from_review)))

    def test_version_one_and_two_flows_still_validate(self):
        v1 = mode_flow("careful")
        self.assertTrue(catalog.validate_flow(v1)["valid"])
        v2 = mode_flow("careful")
        v2["version"] = 2
        self.assertTrue(catalog.validate_flow(v2)["valid"], catalog.validate_flow(v2)["issues"][:2])
        self.assertTrue(catalog.validate_flow(floored())["valid"])
        self.assertEqual(catalog.validate_flow(floored())["checks"][-2:], ["rules", "floor"])


@needs_jsonschema
class V3Schemas(unittest.TestCase):
    def test_every_example_is_valid_against_its_schema(self):
        from jsonschema import Draft202012Validator

        for name in NEW:
            schema = catalog.catalog_get(name, 3)["input_schema"]
            Draft202012Validator.check_schema(schema)
            for example in schema["examples"]:
                Draft202012Validator(schema).validate(example)

    def test_the_flow_schema_is_version_three(self):
        schema = json.loads((helpers.ROOT / "feature_flow/plan/block_data/v3/flow.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(schema["properties"]["version"], {"const": 3})
        self.assertIn("/v3/", schema["$id"])


if __name__ == "__main__":
    unittest.main()
