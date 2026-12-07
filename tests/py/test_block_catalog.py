"""The installed Block Flow v1 contracts and their read-only validation."""

import sys
import unittest
from importlib.util import find_spec

import helpers

sys.path.insert(0, str(helpers.ROOT))
from feature_flow.plan import block_catalog as catalog


class Catalog(unittest.TestCase):
    def test_reviewed_block_names(self):
        self.assertEqual(
            [(block["type"], block["version"]) for block in catalog.catalog_list()["blocks"]],
            [(name, 1) for name in (
                "agent", "ask_human", "command", "for_each_ticket", "gate", "page",
                "parallel", "review", "run_check", "tool", "use_flow", "when",
            )],
        )

    def test_scaffolds_use_independent_copies_of_the_reviewed_examples(self):
        for block in catalog.catalog_list()["blocks"]:
            with self.subTest(block=block["type"]):
                result = catalog.catalog_get(block["type"])
                self.assertEqual(result["description"], block["description"])
                self.assertEqual(result["scaffold"]["inputs"], result["input_schema"]["examples"][0])
                self.assertEqual(result["scaffold"]["type"], block["type"])
                self.assertTrue(result["result_schema"]["required"])
                result["scaffold"]["inputs"].clear()
                self.assertTrue(result["input_schema"]["examples"][0])
                result["input_schema"]["examples"].clear()
                self.assertTrue(catalog.catalog_get(block["type"])["scaffold"]["inputs"])
        with self.assertRaisesRegex(ValueError, "Unknown Block Flow v1 block"):
            catalog.catalog_get("../../flow")


@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")
class Validation(unittest.TestCase):
    def test_inputs_results_and_scaffolds_match_draft_2020_12(self):
        from jsonschema import Draft202012Validator

        for entry in catalog.catalog_list()["blocks"]:
            with self.subTest(block=entry["type"]):
                data = catalog.catalog_get(entry["type"])
                for key in ("input_schema", "result_schema"):
                    Draft202012Validator.check_schema(data[key])
                validator = Draft202012Validator(data["input_schema"])
                for example in data["input_schema"]["examples"]:
                    validator.validate(example)

    def test_explain_shows_declaration_order_reasons_dependencies_and_ownership(self):
        flow = catalog.sample_flow()
        self.assertEqual(catalog.validate_flow(flow), {
            "valid": True, "issues": [], "checks": ["schema", "local_graph"],
        })
        self.assertEqual(catalog.explain_flow(flow)["steps"], [
            {"id": "tickets", "type": "for_each_ticket", "owner": None, "needs": [],
             "reason": "Process ready export tickets."},
            {"id": "build", "type": "agent", "owner": "tickets", "needs": [],
             "reason": "Implement the approved ticket."},
            {"id": "verify", "type": "run_check", "owner": "tickets", "needs": ["build"],
             "reason": "An existing consumer reads the old format."},
            {"id": "review", "type": "review", "owner": "tickets", "needs": ["verify"],
             "reason": "Review the checked change."},
        ])

    def test_bad_input_has_a_json_path_and_prevents_graph_validation(self):
        flow = catalog.sample_flow()
        flow["steps"][1]["inputs"]["access"] = "unexpected"
        result = catalog.validate_flow(flow)
        self.assertFalse(result["valid"])
        self.assertEqual(result["checks"], ["schema"])
        self.assertEqual(result["issues"][0]["path"], "$.steps[1].inputs.access")
        self.assertEqual(catalog.explain_flow(flow), result)

    def test_graph_issues(self):
        cases = (
            ("duplicate IDs", 2, "id", "build", "Step IDs must be unique"),
            ("unknown dependency", 2, "needs", ["missing"], "Dependency must be a step in the same scope"),
            ("cross-scope dependency", 2, "needs", ["tickets"], "Dependency must be a step in the same scope"),
            ("dependency cycle", 1, "needs", ["review"], "Cycle:"),
            ("ownership cycle", 0, "inputs", {"lanes": 1, "steps": ["tickets"]}, "Cycle:"),
            ("unknown child", 0, "inputs", {"lanes": 1, "steps": ["missing"]}, "Unknown or multiply owned child"),
            ("lane limit", 0, "inputs", {"lanes": 2.0, "max_lanes": 1, "steps": ["build", "verify", "review"]},
             "Requested lanes exceed max_lanes"),
            ("review target", 3, "inputs", {"reviewers": 1, "rounds": 2, "on_fail": "tickets", "scope": "ticket"},
             "on_fail must name an earlier dependency"),
        )
        for label, index, key, value, message in cases:
            with self.subTest(case=label):
                flow = catalog.sample_flow()
                flow["steps"][index][key] = value
                result = catalog.validate_flow(flow)
                self.assertFalse(result["valid"])
                self.assertEqual(result["checks"], ["schema", "local_graph"])
                self.assertTrue(any(issue["code"] == "graph" and message in issue["message"]
                                    for issue in result["issues"]), result)

    def test_when_condition_handles_nested_choice_references_and_branch_ownership(self):
        decision = catalog.catalog_get("ask_human")["scaffold"]
        branch = catalog.catalog_get("when")["scaffold"]
        branch["needs"] = [decision["id"]]
        branch["inputs"] = {
            "condition": {"all": [{"not": {"decision": decision["id"], "choice": "missing"}}, {"level": 3}]},
            "then": ["verify"],
        }
        flow = {"flow": "choice", "version": 1, "steps": [decision, branch, catalog.sample_flow()["steps"][2]]}
        flow["steps"][2].pop("needs")
        result = catalog.validate_flow(flow)
        self.assertEqual(result["issues"], [{
            "path": "$.steps[1]", "code": "graph", "message": "Unknown decision choice: missing",
        }])

        choice = decision["inputs"]["options"][0]["id"]
        branch["inputs"]["condition"]["all"][0]["not"]["choice"] = choice
        self.assertTrue(catalog.validate_flow(flow)["valid"])

        branch["inputs"]["otherwise"] = ["verify"]
        self.assertEqual(catalog.validate_flow(flow)["issues"], [{
            "path": "$.steps[1]", "code": "graph", "message": "Unknown or multiply owned child: verify",
        }])
        del branch["inputs"]["otherwise"]

        del branch["needs"]
        self.assertEqual(catalog.validate_flow(flow)["issues"], [{
            "path": "$.steps[1]", "code": "graph",
            "message": "Condition requires a preceding ask_human step: " + decision["id"],
        }])


if __name__ == "__main__":
    unittest.main()
