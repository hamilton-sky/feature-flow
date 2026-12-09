"""The ratchet classifier: one row per rule of the table, and the order of severity."""

import copy
import sys
import unittest

from helpers import ROOT
from test_readonly_hook import hook_code

sys.path.insert(0, str(ROOT))
from feature_flow.plan.block_modes import mode_flow
from feature_flow.plan import block_ratchet
from feature_flow.plan.block_ratchet import CONSULT_ROLES, READ_ONLY_ROLES, base_steps, classify


def step(ident, kind, inputs, **more):
    return dict({"id": ident, "type": kind, "version": 1, "inputs": inputs, "reason": "test"}, **more)


def appended(flow, *steps):
    new = copy.deepcopy(flow)
    new["steps"] = new["steps"] + list(steps)
    return new


def check(ident="extra", check_id="lint"):
    return step(ident, "run_check", {"check_id": check_id}, needs=["tickets"])


def consult(role="flow-po", access="read"):
    return step("ask", "agent", {"role": role, "guide": "consult", "access": access})


def decide(by="flow-po"):
    return step("pick", "decide", {"by": by, "question": "Which?", "options": [{"id": "a", "label": "A"}], "default": "a"})


class Ratchet(unittest.TestCase):
    def setUp(self):
        self.old = mode_flow("careful")

    def one(self, new, cls, why, change=None, **kwargs):
        result = classify(self.old, new, **kwargs)
        self.assertEqual(result["class"], cls, result)
        self.assertEqual(len(result["changes"]), 1, result)
        found = result["changes"][0]
        self.assertEqual(found["class"], cls)
        self.assertIn(why, found["why"])
        if change:
            self.assertEqual(found["change"], change)
        return found

    def test_same_flow_is_none_and_version_2_alone_is_none(self):
        self.assertEqual(classify(self.old, self.old), {"class": "none", "changes": []})
        self.assertEqual(classify(self.old, dict(copy.deepcopy(self.old), version=2)), {"class": "none", "changes": []})

    def test_stricter_rows(self):
        self.one(appended(self.old, check()), "stricter", "extra", "added", checks={"lint"})
        self.one(appended(self.old, check()), "stricter", "extra", "added")
        self.one(appended(self.old, step("rev", "review", {"reviewers": 1, "rounds": 1, "scope": "ticket"})),
                 "stricter", "rev", "added")
        for role in CONSULT_ROLES:
            self.one(appended(self.old, consult(role)), "stricter", "ask", "added")
        self.one(appended(self.old, step("w", "when", {"condition": {"check": "x", "result": "failed"}, "then": []})),
                 "stricter", "w", "added")
        for role in READ_ONLY_ROLES:
            self.one(appended(self.old, decide(role)), "stricter", "pick", "added")
        self.one(appended(self.old, step("h", "ask_human", {"question": "Ok?", "options": [], "default": "a"})),
                 "stricter", "h", "added")
        had = dict(copy.deepcopy(self.old), adopt="stricter", unsafe=True)
        self.assertEqual(classify(had, self.old)["class"], "stricter")
        self.assertEqual(classify(dict(self.old, unsafe=True), self.old)["class"], "stricter")
        found = classify(had, self.old)["changes"]
        self.assertEqual([item["change"] for item in found], ["flow", "flow"])
        self.assertIn("unsafe", found[0]["why"])
        self.assertIn("adopt", found[1]["why"])

    def test_scope_rows(self):
        result = classify(self.old, self.old, tickets={"09-new-thing.md": "# T"})
        self.assertEqual(result["class"], "scope")
        self.assertEqual(result["changes"][0]["change"], "ticket")
        self.assertIn("09-new-thing.md", result["changes"][0]["why"])

    def test_looser_rows(self):
        base = appended(self.old, check())
        gone = classify(base, self.old)
        self.assertEqual(gone["class"], "looser")
        self.assertEqual((gone["changes"][0]["step"], gone["changes"][0]["change"]), ("extra", "removed"))
        self.assertIn("extra", gone["changes"][0]["why"])
        edited = copy.deepcopy(base)
        edited["steps"][-1]["reason"] = "other"
        result = classify(base, edited)
        self.assertEqual(result["class"], "looser")
        self.assertEqual(result["changes"][0]["change"], "changed")
        self.assertIn("extra", result["changes"][0]["why"])
        self.one(dict(copy.deepcopy(self.old), adopt="stricter"), "looser", "adopt", "flow")
        self.one(appended(self.old, step("rev", "review", {"reviewers": 1, "rounds": 1, "scope": "feature"})),
                 "looser", "rev", "added")
        self.one(dict(copy.deepcopy(self.old), note="x"), "looser", "note", "flow")
        result = classify(self.old, self.old, tickets={"notes.md": "x"})
        self.assertEqual(result["class"], "looser")

    def test_forbidden_rows(self):
        changed = copy.deepcopy(self.old)
        changed["steps"][0]["reason"] = "other"
        self.one(changed, "forbidden", "plan", "changed")
        removed = copy.deepcopy(self.old)
        removed["steps"] = removed["steps"][1:]
        self.one(removed, "forbidden", "plan", "removed")
        self.one(dict(copy.deepcopy(self.old), flow="fix"), "forbidden", "flow", "flow")
        self.one(dict(copy.deepcopy(self.old), unsafe=True), "forbidden", "unsafe", "flow")
        self.one(appended(self.old, step("c", "command", {"name": "Smoke", "timeout_seconds": 5})), "forbidden", "c", "added")
        self.one(appended(self.old, consult(access="workspace")), "forbidden", "ask", "added")
        self.one(appended(self.old, consult(role="ticket-builder")), "forbidden", "ask", "added")
        self.one(appended(self.old, decide("ticket-builder")), "forbidden", "pick", "added")
        self.one(appended(self.old, check()), "forbidden", "extra", "added", checks={"other"})
        template_id = appended(self.old, step("plan", "agent", {"role": "flow-po", "guide": "x", "access": "read"}))
        self.assertEqual(classify(self.old, template_id)["class"], "forbidden")

    def test_ownership_links_are_stripped_before_comparing(self):
        new = appended(self.old, check())
        for item in new["steps"]:
            if item["id"] == "tickets":
                item["inputs"]["steps"] = item["inputs"]["steps"] + ["extra"]
        found = self.one(new, "stricter", "extra", "added")
        self.assertEqual(found["step"], "extra")
        tampered = copy.deepcopy(self.old)
        for item in tampered["steps"]:
            if item["id"] == "tickets":
                item["inputs"]["steps"] = item["inputs"]["steps"][1:]
        self.assertEqual(classify(self.old, tampered)["class"], "forbidden")

    def test_base_steps_strips_only_appended_links(self):
        template = self.old["steps"]
        steps = copy.deepcopy(template)
        for item in steps:
            if item["id"] == "build-approved":
                item["inputs"]["then"] = item["inputs"]["then"] + ["a"]
            if item["id"] == "tickets":
                item["inputs"]["steps"] = item["inputs"]["steps"] + ["b"]
        base, ownership = base_steps(steps, template)
        self.assertEqual(base, template)
        self.assertEqual(ownership, {"a": "feature", "b": "ticket"})

    def test_link_to_a_template_step_is_forbidden(self):
        new = copy.deepcopy(self.old)
        for item in new["steps"]:
            if item["id"] == "tickets":
                item["inputs"]["steps"] = item["inputs"]["steps"] + ["plan"]
        result = classify(self.old, new)
        self.assertEqual(result["class"], "forbidden", result)
        self.assertIn("tickets", result["changes"][0]["why"])

    def test_dangling_link_is_looser(self):
        new = copy.deepcopy(self.old)
        for item in new["steps"]:
            if item["id"] == "tickets":
                item["inputs"]["steps"] = item["inputs"]["steps"] + ["ghost"]
        result = classify(self.old, new)
        self.assertEqual(result["class"], "looser", result)
        self.assertIn("ghost", result["changes"][0]["why"])

    def test_reordered_template_steps_are_forbidden(self):
        new = copy.deepcopy(self.old)
        new["steps"][0], new["steps"][1] = new["steps"][1], new["steps"][0]
        result = classify(self.old, new)
        self.assertEqual(result["class"], "forbidden", result)
        self.assertEqual(len(result["changes"]), 1, result)
        self.assertIn("order", result["changes"][0]["why"])

    def test_appended_step_before_the_template_is_forbidden(self):
        new = copy.deepcopy(self.old)
        new["steps"] = [check()] + new["steps"]
        result = classify(self.old, new)
        self.assertEqual(result["class"], "forbidden", result)
        self.assertIn("extra", " ".join(item["why"] for item in result["changes"]))

    def test_reordered_appended_steps_are_looser(self):
        old = appended(self.old, check("one"), check("two"))
        new = appended(self.old, check("two"), check("one"))
        result = classify(old, new)
        self.assertEqual(result["class"], "looser", result)
        self.assertIn("order", result["changes"][0]["why"])

    def test_duplicate_step_id_is_forbidden(self):
        result = classify(self.old, appended(self.old, check(), check()))
        self.assertEqual(result["class"], "forbidden", result)
        self.assertIn("extra", " ".join(item["why"] for item in result["changes"]))

    def test_ticket_names_are_matched_in_full(self):
        for name in ("01-x.md\n", "1-x.md", "001-x.md", "01-..md", "01-.md"):
            result = classify(self.old, self.old, tickets={name: "t"})
            self.assertEqual(result["class"], "looser", name)
        self.assertEqual(classify(self.old, self.old, tickets={"01-x.md": "t"})["class"], "scope")

    def test_severity_order_and_change_order(self):
        new = appended(self.old, check(), consult("flow-po", "workspace"))
        new["adopt"] = "stricter"
        result = classify(self.old, new, tickets={"09-x.md": "t"})
        self.assertEqual(result["class"], "forbidden")
        self.assertEqual([item["change"] for item in result["changes"]], ["added", "added", "flow", "ticket"])
        looser = classify(self.old, dict(appended(self.old, check()), adopt="stricter"), tickets={"09-x.md": "t"})
        self.assertEqual(looser["class"], "looser")
        self.assertEqual(classify(appended(self.old, check()), appended(self.old, check()),
                                  tickets={"09-x.md": "t"})["class"], "scope")
        self.assertEqual(classify(self.old, appended(self.old, check()))["class"], "stricter")

    def test_removals_come_after_additions(self):
        old = appended(self.old, check("gone"))
        new = appended(self.old, check("fresh"))
        result = classify(old, new)
        self.assertEqual([(item["step"], item["change"]) for item in result["changes"]],
                         [("fresh", "added"), ("gone", "removed")])
        self.assertEqual(result["class"], "looser")

    def test_arguments_are_not_mutated(self):
        old = appended(self.old, check("gone"))
        new = appended(self.old, check("fresh"), consult())
        new["steps"][3]["inputs"]["then"] = new["steps"][3]["inputs"]["then"] + ["fresh"]
        tickets = {"09-x.md": "t"}
        checks = {"lint"}
        before = copy.deepcopy((old, new, tickets, checks))
        classify(old, new, checks=checks, tickets=tickets)
        self.assertEqual((old, new, tickets, checks), before)

    def test_module_reads_no_files_or_environment(self):
        with open(block_ratchet.__file__, encoding="utf-8") as handle:
            source = handle.read()
        for word in ("import os", "subprocess", "open(", "pathlib", "conductor"):
            self.assertNotIn(word, source)


class RoleFiles(unittest.TestCase):
    def test_every_read_only_role_has_the_hook_and_no_write_tools(self):
        for name in READ_ONLY_ROLES:
            self.assertIsNotNone(hook_code(name), name)
            front = (ROOT / "agents" / ("%s.md" % name)).read_text(encoding="utf-8").split("\n---\n", 1)[0]
            for tool in ("- Edit", "- Write", "- NotebookEdit"):
                self.assertNotIn(tool + "\n", front + "\n", name)

    def test_consult_roles_are_read_only_roles(self):
        self.assertTrue(set(CONSULT_ROLES) <= set(READ_ONLY_ROLES))


if __name__ == "__main__":
    unittest.main()
