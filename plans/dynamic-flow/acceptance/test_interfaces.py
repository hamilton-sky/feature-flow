"""The Python interfaces of spec.md § Interfaces: the validator, the floor layer, the ratchet and the book."""

import copy
import sys
import unittest

import dynflow_support as s

sys.path.insert(0, str(s.ROOT))


@s.requires_blocks
class PythonInterfaces(unittest.TestCase):
    # `validate_flow(flow)`: version 1 unchanged; version 2 adds `"floor"` to `checks`, and a floor issue has code
    # `floor` and a message that starts with `floor: `.
    def test_validate_flow_floor_issue_shape(self):
        from feature_flow.plan.block_catalog import validate_flow

        flow = s.mode_flow("careful")
        flow["steps"] = [step for step in flow["steps"] if step["id"] != "floor-guard"]
        s.step_of(flow, "tickets")["inputs"]["steps"].remove("floor-guard")
        s.step_of(flow, "footprint")["needs"] = ["ticket-gate"]
        result = validate_flow(flow)
        self.assertFalse(result["valid"])
        self.assertEqual(result["checks"], ["schema", "local_graph", "floor"])
        floor = [issue for issue in result["issues"] if issue["code"] == "floor"]
        self.assertTrue(floor, result)
        self.assertTrue(floor[0]["message"].startswith("floor: "), floor)
        self.assertEqual(set(floor[0]), {"path", "code", "message"})

    # `catalog_list(version=2)` gives the version 2 set (the twelve blocks plus `decide`).
    def test_the_version_2_catalog_has_decide(self):
        from feature_flow.plan.block_catalog import catalog_get, catalog_list

        types = {block["type"] for block in catalog_list(version=2)["blocks"]}
        self.assertIn("decide", types)
        self.assertEqual(len(types), 13)
        self.assertEqual(len(catalog_list(version=1)["blocks"]), 12)
        self.assertIn("decide", str(catalog_get("decide", version=2)))

    # `block_floor.check(flow)` -> a list of floor issues.
    def test_floor_check_lists_issues(self):
        from feature_flow.plan import block_floor

        self.assertEqual(block_floor.check(s.mode_flow("careful")), [])
        flow = s.example_flow()
        s.step_of(flow, "next-move")["inputs"]["by"] = "ticket-builder"
        self.assertTrue(block_floor.check(flow))

    # `block_ratchet.classify(old, new, *, checks=None, tickets=())`: the classes of the ratchet table, and the
    # overall class is the most severe change's.
    def test_classify_follows_the_ratchet_table(self):
        from feature_flow.plan.block_ratchet import CONSULT_ROLES, READ_ONLY_ROLES, classify

        self.assertTrue({"ticket-reviewer", "flow-architect", "flow-designer", "flow-po", "flow-skeptic"}
                        <= set(READ_ONLY_ROLES))
        self.assertNotIn("ticket-builder", READ_ONLY_ROLES)
        self.assertTrue(CONSULT_ROLES)
        base = s.flow_with([])
        self.assertEqual(classify(base, copy.deepcopy(base))["class"], "none")
        stricter = s.flow_with([s.check_step("migration")])
        result = classify(base, stricter, checks={"migration"})
        self.assertEqual(result["class"], "stricter")
        for change in result["changes"]:
            self.assertEqual(set(change), {"step", "change", "class", "why"})
        self.assertEqual(classify(base, s.flow_with([s.check_step("nope")]), checks={"migration"})["class"],
                         "forbidden")
        self.assertEqual(classify(stricter, base, checks={"migration"})["class"], "looser")
        adopt = copy.deepcopy(base)
        adopt["adopt"] = "stricter"
        self.assertEqual(classify(base, adopt)["class"], "looser")
        ticket = {"02-b.md": s.Run.ticket("B", "01")}
        self.assertEqual(classify(base, copy.deepcopy(base), tickets=ticket)["class"], "scope")
        both = classify(stricter, base, checks={"migration"}, tickets=ticket)
        self.assertEqual(both["class"], "looser")  # looser outranks scope outranks stricter
        edited = copy.deepcopy(base)
        s.step_of(edited, "build")["reason"] += " Edited."
        self.assertEqual(classify(base, edited)["class"], "forbidden")

    # `block_book.chapters()`, `page(page_id)`, `render_markdown()`: one source, rendered as `guides/flow-book.md`.
    def test_the_book_module_serves_and_renders_one_source(self):
        from feature_flow.plan import block_book

        chapters = block_book.chapters()
        self.assertEqual([chapter["id"] for chapter in chapters][:2], ["reading-a-flow", "doing-work"])
        page = block_book.page("decide")
        self.assertEqual(page["ratchet"], "stricter")
        self.assertEqual(block_book.render_markdown(),
                         (s.ROOT / "guides" / "flow-book.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
