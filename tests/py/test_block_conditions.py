"""The `when` conditions of Block Flow versions 1 and 2: a table of condition, facts and result for every kind."""

import sys
import unittest

from helpers import ROOT

sys.path.insert(0, str(ROOT))
from feature_flow.plan.block_conditions import evaluate

FACTS = {
    "mode": "careful", "level": 2, "touches": ["src/auth/login.py", "docs/a.md"],
    "ticket": {"builder": "backend", "type": "task"},
    "decisions": {"next-move": "halt"}, "reviews": {"security-review": "fail"},
    "failures": 2, "attempt": 3, "checks": {"compat": "passed", "footprint": "failed"},
    "diff_lines": 40, "budget_spent": 50, "consults": {"ask-po": "given"},
}

TABLE = (
    ({"mode": "careful"}, True), ({"mode": "fix"}, False),
    ({"level": 2}, True), ({"level": 3}, False),
    ({"touches": "src/auth/"}, True), ({"touches": "docs/*"}, True), ({"touches": "lib/"}, False),
    ({"touches": "*.py"}, True),
    ({"ticket_field": "builder", "equals": "backend"}, True),
    ({"ticket_field": "Builder", "equals": "frontend"}, False),
    ({"ticket_field": "reviewer", "equals": "security"}, False),
    ({"decision": "next-move", "choice": "halt"}, True), ({"decision": "next-move", "choice": "rebuild"}, False),
    ({"decision": "other", "choice": "halt"}, False),
    ({"review": "security-review", "verdict": "fail"}, True), ({"review": "security-review", "verdict": "pass"}, False),
    ({"failures": {"at_least": 2}}, True), ({"failures": {"at_least": 3}}, False),
    ({"attempt": {"at_least": 3}}, True), ({"attempt": {"at_least": 4}}, False),
    ({"check": "compat", "result": "passed"}, True), ({"check": "compat", "result": "failed"}, False),
    ({"check": "footprint", "result": "failed"}, True), ({"check": "never-ran", "result": "passed"}, False),
    ({"diff_lines": {"at_least": 40}}, True), ({"diff_lines": {"at_least": 41}}, False),
    ({"budget_spent": {"at_least_percent": 50}}, True), ({"budget_spent": {"at_least_percent": 51}}, False),
    ({"consult": "ask-po", "outcome": "given"}, True), ({"consult": "ask-po", "outcome": "user"}, False),
    ({"consult": "ask-architect", "outcome": "given"}, False),
    ({"all": [{"mode": "careful"}, {"level": 2}]}, True), ({"all": [{"mode": "careful"}, {"level": 3}]}, False),
    ({"any": [{"mode": "fix"}, {"level": 2}]}, True), ({"any": [{"mode": "fix"}, {"level": 3}]}, False),
    ({"not": {"mode": "fix"}}, True), ({"not": {"mode": "careful"}}, False),
    ({"all": [{"not": {"level": 3}}, {"any": [{"failures": {"at_least": 9}}, {"touches": "src/"}]}]}, True),
)


class Conditions(unittest.TestCase):
    def test_every_kind(self):
        for condition, expected in TABLE:
            with self.subTest(condition=condition):
                self.assertIs(evaluate(condition, FACTS), expected)

    def test_the_result_is_a_bool_and_the_input_is_left_alone(self):
        facts = {"mode": "fix", "touches": ["a"]}
        before = repr(facts)
        self.assertIs(evaluate({"mode": "fix"}, facts), True)
        self.assertEqual(repr(facts), before)

    def test_a_fact_the_boundary_does_not_have_is_false_and_named(self):
        for condition, name in (
            ({"touches": "src/"}, "touches"), ({"failures": {"at_least": 1}}, "failures"),
            ({"attempt": {"at_least": 1}}, "attempt"), ({"diff_lines": {"at_least": 1}}, "diff_lines"),
            ({"level": 1}, "level"), ({"ticket_field": "builder", "equals": "x"}, "ticket_field"),
            ({"check": "compat", "result": "passed"}, "check"), ({"consult": "ask-po", "outcome": "given"}, "consult"),
            ({"decision": "d", "choice": "c"}, "decision"), ({"review": "r", "verdict": "pass"}, "review"),
        ):
            with self.subTest(condition=condition):
                read = []
                self.assertIs(evaluate(condition, {"mode": "careful"}, read), False)
                self.assertTrue(any(name in item and "not measured" in item for item in read), read)

    def test_a_missing_fact_does_not_turn_true_under_not(self):
        read = []
        self.assertIs(evaluate({"not": {"touches": "src/"}}, {"mode": "fix"}, read), False)
        self.assertTrue(any("touches" in item for item in read), read)
        self.assertIs(evaluate({"any": [{"touches": "src/"}, {"mode": "fix"}]}, {"mode": "fix"}), True)
        self.assertIs(evaluate({"all": [{"touches": "src/"}, {"mode": "fix"}]}, {"mode": "fix"}), False)

    def test_no_budget_is_false_without_being_missing(self):
        read = []
        facts = {"mode": "fix", "budget_spent": None}
        self.assertIs(evaluate({"budget_spent": {"at_least_percent": 1}}, facts, read), False)
        self.assertFalse(any("not measured" in item for item in read), read)

    def test_the_read_facts_are_named_with_their_values(self):
        read = []
        evaluate({"all": [{"failures": {"at_least": 2}}, {"touches": "src/auth/"}]}, FACTS, read)
        text = "; ".join(read)
        self.assertIn("failures=2", text)
        self.assertIn("touches", text)

    def test_an_empty_touches_list_is_a_measured_false(self):
        read = []
        self.assertIs(evaluate({"touches": "src/"}, {"touches": []}, read), False)
        self.assertFalse(any("not measured" in item for item in read), read)

    def test_an_unknown_condition_is_an_error(self):
        for bad in ({}, {"colour": "red"}, {"mode": "fix", "level": 1}, "mode", {"all": []}):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    evaluate(bad, FACTS)


if __name__ == "__main__":
    unittest.main()
