"""Story 8: the MCP write tools are off unless `--write`, and the run-changing ones need the run's session token."""

import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import dynflow_support as s
from dynflow_mcp import (BOOK_TOOLS, READ_TOOLS, WRITE_READ_ONLY, WRITE_TOOLS, McpCase, requires_mcp)

T1 = "plans/f/tasks/01-a.md"
FIRST_FAIL = "SPEC\n\n1. blocker work-01-a.txt: wrong - write it again\n\nREVIEW: FAIL\n"


def git_dir(holder):
    path = Path(holder.name).resolve()
    subprocess.run(["git", "init", "-q", str(path)], check=True, capture_output=True, timeout=30)
    return path


def fail_twice(run):
    run.next(0)
    run.build(T1)
    run.next(0)
    run.verdict(FIRST_FAIL)
    run.next(0)
    run.build(T1)
    run.next(0)
    run.verdict(FIRST_FAIL)
    return run.next(0)


@requires_mcp
@s.requires_blocks
class McpWriteTools(McpCase):
    # `feature-flow blocks mcp` lists the read tools only: the nine of 0.49.0 plus `blocks_book` and `blocks_page`,
    # all with `readOnlyHint` true; `blocks_diff` and `blocks_pending` are not listed and are `unknown_tool`.
    async def test_without_write_only_the_read_tools_are_listed(self):
        with tempfile.TemporaryDirectory() as cwd:
            async with self.client(Path(cwd)) as client:
                tools = await self.tools(client)
                self.assertEqual(set(tools), READ_TOOLS | BOOK_TOOLS)
                for tool in tools.values():
                    self.assertTrue(tool.annotations.readOnlyHint, tool.name)
                for name, arguments in (("blocks_diff", {"flow": {}}), ("blocks_pending", {"feature": "f"}),
                                        ("blocks_propose", {}), ("blocks_decide", {}), ("blocks_save_draft", {})):
                    result = await client.call_tool(name, arguments)
                    self.assertEqual(self.error_code(result), "unknown_tool", name)

    # `feature-flow blocks mcp --write` adds `blocks_diff` and `blocks_pending` (`readOnlyHint` true) and
    # `blocks_save_draft`, `blocks_propose` and `blocks_decide` (`readOnlyHint` false).
    async def test_with_write_the_five_tools_are_added(self):
        with tempfile.TemporaryDirectory() as cwd:
            async with self.client(Path(cwd), "--write") as client:
                tools = await self.tools(client)
                self.assertEqual(set(tools), READ_TOOLS | BOOK_TOOLS | WRITE_READ_ONLY | WRITE_TOOLS)
                for name in WRITE_READ_ONLY:
                    self.assertTrue(tools[name].annotations.readOnlyHint, name)
                for name in WRITE_TOOLS:
                    self.assertFalse(tools[name].annotations.readOnlyHint, name)
                self.assertFalse([name for name in tools if "approve" in name])

    # `blocks_save_draft` writes `.feature-flow/state/draft/<feature>/flow.json` only when the draft folder exists
    # and the flow validates (floor included); an invalid flow returns an error result with the issues and writes
    # nothing; it never writes under `plans/`.
    async def test_save_draft_writes_only_a_valid_flow_into_an_existing_draft_folder(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        repo = git_dir(holder)
        draft = repo / ".feature-flow" / "state" / "draft" / "f"
        draft.mkdir(parents=True)
        flow = s.example_flow()
        broken = s.mode_flow("careful")
        broken["steps"] = [step for step in broken["steps"] if step["id"] != "floor-guard"]
        s.step_of(broken, "tickets")["inputs"]["steps"].remove("floor-guard")
        s.step_of(broken, "footprint")["needs"] = ["ticket-gate"]
        async with self.client(repo, "--write", "--repo", str(repo)) as client:
            bad = await client.call_tool("blocks_save_draft", {"feature": "f", "flow": broken})
            self.assertEqual(self.error_code(bad), "invalid_flow")
            self.assertIn("floor", json.dumps(bad.structuredContent))
            self.assertFalse((draft / "flow.json").exists())
            good = await client.call_tool("blocks_save_draft", {"feature": "f", "flow": flow})
            self.assertFalse(good.isError, good.content)
            self.assertTrue(good.structuredContent["saved"])
            self.assertTrue(good.structuredContent["path"].endswith("flow.json"))
            self.assertEqual(json.loads((draft / "flow.json").read_text(encoding="utf-8")), flow)
            nowhere = await client.call_tool("blocks_save_draft", {"feature": "g", "flow": flow})
            self.assertEqual(self.error_code(nowhere), "no_draft")
            bad_name = await client.call_tool("blocks_save_draft", {"feature": "../f", "flow": flow})
            self.assertEqual(self.error_code(bad_name), "invalid_feature")
        self.assertFalse((repo / "plans").exists())
        self.assertFalse((repo / ".feature-flow" / "state" / "draft" / "g").exists())

    # `blocks_propose` and `blocks_decide` run the trusted runner with the `session` and `trust` they are given; a
    # wrong session returns an error result with code `session_refused` and changes nothing. Each result carries
    # the next `trust` token. `blocks_propose` returns the class, digest and outcome, and a scope or looser change
    # stays pending until the user approves it in the terminal or the chat by its digest.
    async def test_propose_needs_the_runs_session_and_never_approves(self):
        run = s.Run(self, tickets=(("01-a", "A", "—", ()),), checks=("migration",),
                    flow=s.flow_with([], adopt="stricter"))
        run.start()
        head = run.repo.head()
        stricter = s.flow_with([s.check_step("migration")], adopt="stricter")
        async with self.client(run.dir, "--write", env=run.homes) as client:
            wrong = await client.call_tool("blocks_propose", {
                "feature": "f", "proposal": {"reason": "more", "flow": stricter},
                "session": "0000000000000000", "trust": run.trust})
            self.assertEqual(self.error_code(wrong), "session_refused")
            self.assertEqual(run.repo.head(), head)
            self.assertEqual(run.read_flow(), s.flow_with([], adopt="stricter"))
            right = await client.call_tool("blocks_propose", {
                "feature": "f", "proposal": {"reason": "more", "flow": stricter},
                "session": run.token, "trust": run.trust})
            self.assertFalse(right.isError, right.content)
            data = right.structuredContent
            self.assertEqual((data["class"], data["outcome"]), ("stricter", "adopted"))
            self.assertRegex(data["digest"], r"^[0-9a-f]{64}$")
            self.assertRegex(data["trust"], r"^[0-9a-f]{16}\.[0-9a-f]{16}$")
            self.assertTrue(data["lines"])
            self.assertNotEqual(run.repo.head(), head)
            run.trust = data["trust"]
            head = run.repo.head()
            scope = await client.call_tool("blocks_propose", {
                "feature": "f", "session": run.token, "trust": run.trust,
                "proposal": {"reason": "one more ticket", "flow": stricter,
                             "tickets": {"02-b.md": s.Run.ticket("B", "01")}}})
            self.assertFalse(scope.isError, scope.content)
            self.assertEqual((scope.structuredContent["class"], scope.structuredContent["outcome"]),
                             ("scope", "pending"))
            self.assertEqual(run.repo.head(), head)
            run.trust = scope.structuredContent["trust"]
        code, out = run.next()
        self.assertEqual(code, 1, out)
        self.assertTrue(out.startswith("STOP"), out)

    # `blocks_decide` refuses an `ask_human` step (code `user_decision`) and a `role` other than the step's `by`
    # (code `wrong_role`).
    async def test_decide_refuses_the_users_step_and_the_wrong_role_and_records_the_right_one(self):
        run = s.Run(self, tickets=(("01-a", "A", "—", ()),),
                    flow=s.flow_with(s.EXAMPLE_STEPS + [s.confirm_step("before_build")]))
        run.start()
        code, out = run.next(0)
        self.assertRegex(out, r"^ASK-HUMAN \S*01\S* confirm$")
        async with self.client(run.dir, "--write", env=run.homes) as client:
            user = await client.call_tool("blocks_decide", {
                "feature": "f", "step": "confirm", "role": "flow-architect", "pick": "go", "reason": "ok",
                "session": run.token, "trust": run.trust})
            self.assertEqual(self.error_code(user), "user_decision")
        self.assertEqual(run.decide("confirm", "DECIDE: go the user agreed\n"), (0, "OK confirm go"))
        code, out = run.next(0)
        self.assertTrue(out.startswith("BUILD %s " % T1), out)
        run.build(T1)
        run.next(0)
        run.verdict(FIRST_FAIL)
        code, out = run.next(0)
        self.assertTrue(out.startswith("BUILD %s " % T1), out)
        run.build(T1)
        run.next(0)
        run.verdict(FIRST_FAIL)
        code, out = run.next(0)
        self.assertRegex(out, r"^DECIDE flow-architect \S*01\S* next-move$")
        async with self.client(run.dir, "--write", env=run.homes) as client:
            wrong = await client.call_tool("blocks_decide", {
                "feature": "f", "step": "next-move", "role": "flow-po", "pick": "rebuild", "reason": "x",
                "session": run.token, "trust": run.trust})
            self.assertEqual(self.error_code(wrong), "wrong_role")
            right = await client.call_tool("blocks_decide", {
                "feature": "f", "step": "next-move", "role": "flow-architect", "pick": "rebuild",
                "reason": "the plan is sound", "session": run.token, "trust": run.trust})
            self.assertFalse(right.isError, right.content)
            data = right.structuredContent
            self.assertEqual((data["step"], data["pick"]), ("next-move", "rebuild"))
            self.assertTrue(data["lines"])
            self.assertRegex(data["trust"], r"^[0-9a-f]{16}\.[0-9a-f]{16}$")
            run.trust = data["trust"]
        code, out = run.next(0)
        self.assertTrue(out.startswith("BUILD %s " % T1), out)

    # With `--write`, `blocks_diff` with an inline flow returns its mode, its overall class and each change from
    # the mode's template with its class; `blocks_pending` with a feature returns the decisions and the proposal
    # waiting, each with who may answer it.
    async def test_diff_and_pending(self):
        run = s.Run(self, tickets=(("01-a", "A", "—", ()),), flow=s.example_flow(adopt="stricter"))
        run.start()
        fail_twice(run)
        async with self.client(run.dir, "--write", env=run.homes) as client:
            diff = await client.call_tool("blocks_diff", {"flow": s.example_flow()})
            self.assertFalse(diff.isError, diff.content)
            self.assertEqual(diff.structuredContent["mode"], "careful")
            self.assertEqual(diff.structuredContent["class"], "stricter")
            changes = diff.structuredContent["changes"]
            self.assertTrue(changes)
            self.assertLessEqual({change["class"] for change in changes}, {"stricter", "none"})
            self.assertIn("next-move", {change["step"] for change in changes})
            pending = await client.call_tool("blocks_pending", {"feature": "f"})
            self.assertFalse(pending.isError, pending.content)
            decisions = pending.structuredContent["decisions"]
            self.assertEqual([d["step"] for d in decisions], ["next-move"])
            self.assertEqual(decisions[0]["by"], "flow-architect")
            self.assertEqual(decisions[0]["kind"], "decide")
            self.assertEqual(decisions[0]["default"], "halt")
            ids = {o["id"] if isinstance(o, dict) else o for o in decisions[0]["options"]}
            self.assertEqual(ids, {"rebuild", "consult", "halt"})
            self.assertIsNone(pending.structuredContent["change"])
            self.assertEqual(pending.structuredContent, json.loads(run.blocks("pending", "f")[1]))


if __name__ == "__main__":
    unittest.main()
