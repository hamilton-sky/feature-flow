"""`blocks diff` and `pending`, and the MCP tools that need `--write`: save a draft, propose a change, decide."""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path

from helpers import ROOT, Repo, ticket_text

sys.path.insert(0, str(ROOT))

from feature_flow.plan.block_modes import mode_flow

HAS_MCP = importlib.util.find_spec("mcp") is not None
HAS_JSONSCHEMA = importlib.util.find_spec("jsonschema") is not None
FLOW = "plans/f/flow.json"
TICKET = "plans/f/tasks/01-a.md"
FAIL = "SPEC\n\n1. blocker work-01-a.txt: wrong - write it again\n\nREVIEW: FAIL\n"
WRITE_ONLY = {"blocks_diff", "blocks_pending", "blocks_save_draft", "blocks_propose", "blocks_decide"}
TWICE_FAILED = {"id": "twice-failed", "type": "when", "version": 2, "at": "on_fail",
                "inputs": {"condition": {"failures": {"at_least": 2}}, "then": ["next-move"]},
                "reason": "Two failed rounds usually mean the plan, not the code."}
NEXT_MOVE = {"id": "next-move", "type": "decide", "version": 2,
             "inputs": {"by": "flow-architect", "question": "This ticket failed twice. What next?",
                        "options": [{"id": "rebuild", "label": "Build again with the findings", "then": ["build"]},
                                    {"id": "halt", "label": "Stop for the user", "then": ["stop"]}],
                        "default": "halt", "max": 1},
             "reason": "A fresh architect reads the findings and picks the cheapest way on."}
CONFIRM = {"id": "confirm", "type": "ask_human", "version": 2, "at": "before_build",
           "inputs": {"question": "Build this ticket now?",
                      "options": [{"id": "go", "label": "Go on", "then": []},
                                  {"id": "hold", "label": "Hold the run", "then": ["stop"]}],
                      "default": "go", "max": 1},
           "reason": "A person may want to look before the build starts."}


def flow_with(*steps):
    flow = mode_flow("careful")
    flow["version"] = 2
    for step in steps:
        if "at" in step:
            next(item for item in flow["steps"] if item["id"] == "tickets")["inputs"]["steps"].append(step["id"])
        flow["steps"].append(json.loads(json.dumps(step)))
    return flow


def cli(cwd, *args, stdin=b""):
    run = subprocess.run(
        [sys.executable, "-m", "feature_flow", "blocks", *args], cwd=cwd, input=stdin, capture_output=True,
        env=dict(os.environ, PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1", FLOW_DIR="plans"), timeout=90)
    return run.returncode, run.stdout.decode(), run.stderr.decode()


@unittest.skipUnless(HAS_MCP and HAS_JSONSCHEMA, "install the mcp extra")
class BlocksWriteTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.repo = Repo(tickets=(("01-a", "Sign in", "—"),))
        self.addCleanup(self.repo.close)
        self.homes = {}
        for name in ("CLAUDE_HOME", "AGENTS_HOME", "FEATURE_FLOW_HOME"):
            holder = tempfile.TemporaryDirectory()
            self.addCleanup(holder.cleanup)
            self.homes[name] = holder.name
        self.work = tempfile.TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        for folder in ("agents", "guides"):
            shutil.copytree(ROOT / folder, self.repo.path(folder))
        shutil.copy(ROOT / "scripts" / "flow-trust.py", self.repo.path("scripts"))
        self.repo.path("plans/f/commands.md").write_text(
            "# Commands\n\nMode: careful\nBuild: `\"%s\" -c pass`\nTest: `\"%s\" -c pass`\n"
            % (sys.executable, sys.executable), encoding="utf-8")
        self.repo.commit("approve the commands")
        self.token = None
        self.trust = "new"

    # ---- the harness ----------------------------------------------------

    def runner(self, *args, token=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith("FLOW_")}
        env.update(self.homes, FLOW_TRUST=self.trust, FLOW_SCOUTS="off", FLOW_CODEINTEL="off")
        if token or self.token:
            env["FLOW_SESSION"] = token or self.token
        run = subprocess.run([sys.executable, "-I", "scripts/flow-trust.py", "f", *args], cwd=self.repo.dir,
                             env=env, capture_output=True, text=True, timeout=90)
        lines = run.stdout.strip().splitlines()
        if lines and lines[0].startswith("TRUST "):
            self.trust = lines.pop(0).split()[1]
        return run.returncode, "\n".join(lines)

    def start(self, flow):
        self.repo.path(FLOW).write_text(json.dumps(flow, indent=2) + "\n", encoding="utf-8")
        self.repo.commit("plan(f): approve flow")
        code, out = self.runner("start")
        self.assertEqual(code, 0, out)
        self.token = out.split()[1]

    def reply(self, text):
        path = Path(self.work.name) / "reply.txt"
        path.write_text(text, encoding="utf-8")
        return str(path)

    def build(self, name):
        self.repo.path(name).write_text("work\n", encoding="utf-8")
        self.repo.resolve(TICKET)

    def fail_twice(self):
        for name in ("a.txt", "b.txt"):
            self.assertEqual(self.runner("next")[1].split()[0], "BUILD")
            self.build(name)
            self.assertEqual(self.runner("next")[1].split()[0], "REVIEW")
            self.assertEqual(self.runner("verdict", self.reply(FAIL))[0], 0)
        return self.runner("next")[1]

    @asynccontextmanager
    async def client(self, *options, cwd=None):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        env = {"PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1", "FLOW_DIR": "plans", **self.homes}
        if "PATH" in os.environ:
            env["PATH"] = os.environ["PATH"]
        params = StdioServerParameters(command=sys.executable, args=["-m", "feature_flow", "blocks", "mcp", *options],
                                       env=env, cwd=cwd or self.repo.dir)
        with tempfile.TemporaryFile(mode="w+") as stderr:
            async with stdio_client(params, errlog=stderr) as (read, write):
                async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=120)) as client:
                    await client.initialize()
                    yield client

    def code(self, result):
        self.assertTrue(result.isError, result.content)
        return result.structuredContent["error"]["code"]

    # ---- listing and gating -----------------------------------------------

    async def test_without_write_none_of_the_five_tools_is_listed_and_each_is_unknown(self):
        async with self.client() as client:
            names = {tool.name for tool in (await client.list_tools()).tools}
            self.assertFalse(names & WRITE_ONLY)
            for name in sorted(WRITE_ONLY):
                self.assertEqual(self.code(await client.call_tool(name, {})), "unknown_tool", name)

    async def test_with_write_the_read_pair_is_read_only_and_the_others_are_not(self):
        async with self.client("--write") as client:
            tools = {tool.name: tool for tool in (await client.list_tools()).tools}
            self.assertTrue(WRITE_ONLY <= set(tools))
            for name in ("blocks_diff", "blocks_pending"):
                self.assertTrue(tools[name].annotations.readOnlyHint, name)
            for name in ("blocks_save_draft", "blocks_propose", "blocks_decide"):
                note = tools[name].annotations
                self.assertEqual((note.readOnlyHint, note.destructiveHint, note.openWorldHint), (False, False, False))
            self.assertFalse([name for name in tools if "approve" in name or "discard" in name])

    # ---- diff and pending -------------------------------------------------

    async def test_diff_agrees_between_the_cli_and_mcp(self):
        template = mode_flow("careful")
        flow = flow_with(TWICE_FAILED, NEXT_MOVE)
        for given, exit_code in ((template, 0), (flow, 0)):
            code, out, err = cli(self.repo.dir, "diff", "-", stdin=json.dumps(given).encode())
            self.assertEqual((code, err), (exit_code, ""))
            expected = json.loads(out)
            self.assertEqual(expected["mode"], "careful")
            async with self.client("--write") as client:
                result = await client.call_tool("blocks_diff", {"flow": given})
                self.assertFalse(result.isError, result.content)
                self.assertEqual(result.structuredContent, expected)
        self.assertEqual(json.loads(cli(self.repo.dir, "diff", "-", stdin=json.dumps(template).encode())[1])["class"],
                         "none")
        self.assertEqual(expected["class"], "stricter")
        self.assertIn("next-move", {change["step"] for change in expected["changes"]})

    async def test_diff_of_a_flow_with_no_template_or_that_is_invalid(self):
        odd = dict(mode_flow("careful"), flow="homemade")
        code, out, err = cli(self.repo.dir, "diff", "-", stdin=json.dumps(odd).encode())
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(json.loads(err)["error"]["code"], "no_template")
        code, out, err = cli(self.repo.dir, "diff", "-", stdin=b"{}")
        self.assertEqual((code, json.loads(out)["valid"]), (1, False))
        async with self.client("--write") as client:
            self.assertEqual(self.code(await client.call_tool("blocks_diff", {"flow": odd})), "no_template")
            result = await client.call_tool("blocks_diff", {"flow": {}})
            self.assertEqual(result.structuredContent, json.loads(out))

    async def test_pending_agrees_between_the_cli_and_mcp(self):
        self.start(flow_with(TWICE_FAILED, NEXT_MOVE))
        self.assertRegex(self.fail_twice(), r"^DECIDE flow-architect \S*01\S* next-move$")
        code, out, err = cli(self.repo.dir, "pending", "f")
        self.assertEqual((code, err), (0, ""))
        expected = json.loads(out)
        self.assertEqual([item["step"] for item in expected["decisions"]], ["next-move"])
        self.assertEqual(expected["decisions"][0]["by"], "flow-architect")
        self.assertIsNone(expected["change"])
        async with self.client("--write") as client:
            result = await client.call_tool("blocks_pending", {"feature": "f"})
            self.assertEqual(result.structuredContent, expected)
            self.assertEqual(self.code(await client.call_tool("blocks_pending", {"feature": "../f"})),
                             "invalid_feature")

    # ---- save a draft -----------------------------------------------------

    async def test_save_draft_writes_a_valid_flow_and_refuses_the_rest_writing_nothing(self):
        draft = self.repo.path(".feature-flow/state/draft/f")
        draft.mkdir(parents=True)
        flow = flow_with(TWICE_FAILED, NEXT_MOVE)
        broken = mode_flow("careful")
        broken["steps"] = [step for step in broken["steps"] if step["id"] != "floor-guard"]
        async with self.client("--write") as client:
            bad = await client.call_tool("blocks_save_draft", {"feature": "f", "flow": broken})
            self.assertEqual(self.code(bad), "invalid_flow")
            self.assertFalse((draft / "flow.json").exists())
            good = await client.call_tool("blocks_save_draft", {"feature": "f", "flow": flow})
            self.assertFalse(good.isError, good.content)
            self.assertTrue(good.structuredContent["saved"])
            text = (draft / "flow.json").read_text(encoding="utf-8")
            self.assertEqual(json.loads(text), flow)
            self.assertTrue(text.endswith("\n"))
            self.assertEqual(self.code(await client.call_tool("blocks_save_draft", {"feature": "g", "flow": flow})),
                             "no_draft")
            for name in ("../f", "a/b", ""):
                result = await client.call_tool("blocks_save_draft", {"feature": name, "flow": flow})
                self.assertEqual(self.code(result), "invalid_feature", name)
        self.assertFalse(self.repo.path("plans/f/flow.json").exists())
        self.assertFalse(self.repo.path(".feature-flow/state/draft/g").exists())
        self.assertEqual(sorted(path.name for path in draft.parent.iterdir()), ["f"])

    # ---- propose ----------------------------------------------------------

    async def test_propose_needs_the_session_and_leaves_a_scope_change_waiting(self):
        self.start(flow_with())
        head = self.repo.head()
        proposal = {"reason": "one more ticket", "flow": flow_with(),
                    "tickets": {"02-b.md": ticket_text("B", "open", "01")}}
        async with self.client("--write") as client:
            wrong = await client.call_tool("blocks_propose", {
                "feature": "f", "proposal": proposal, "session": "0000000000000000", "trust": self.trust})
            self.assertEqual(self.code(wrong), "session_refused")
            self.assertEqual(self.repo.head(), head)
            self.assertFalse(self.repo.path("plans/f/tasks/02-b.md").exists())
            right = await client.call_tool("blocks_propose", {
                "feature": "f", "proposal": proposal, "session": self.token, "trust": self.trust})
            self.assertFalse(right.isError, right.content)
            data = right.structuredContent
            self.assertEqual((data["class"], data["outcome"]), ("scope", "pending"))
            self.assertRegex(data["digest"], r"^[0-9a-f]{64}$")
            self.assertRegex(data["trust"], r"^[0-9a-f]{16}\.[0-9a-f]{16}$")
            self.assertTrue(data["lines"])
            self.trust = data["trust"]
            self.assertEqual(self.repo.head(), head)
            pending = await client.call_tool("blocks_pending", {"feature": "f"})
            self.assertEqual(pending.structuredContent["change"]["digest"], data["digest"])
        self.assertTrue(self.repo.path(".feature-flow/state/propose-f.json").is_file())
        code, out = self.runner("next")
        self.assertEqual(code, 1, out)
        self.assertTrue(out.startswith("STOP"), out)

    # ---- decide -----------------------------------------------------------

    async def test_decide_refuses_the_users_step_and_the_wrong_role_and_records_a_valid_pick(self):
        self.start(flow_with(CONFIRM, TWICE_FAILED, NEXT_MOVE))
        self.assertRegex(self.runner("next")[1], r"^ASK-HUMAN \S*01\S* confirm$")
        args = {"feature": "f", "role": "flow-architect", "pick": "go", "reason": "ok", "session": self.token}
        async with self.client("--write") as client:
            user = await client.call_tool("blocks_decide", {**args, "step": "confirm", "trust": self.trust})
            self.assertEqual(self.code(user), "user_decision")
        self.assertEqual(self.runner("decide", "confirm", self.reply("DECIDE: go yes\n")), (0, "OK confirm go"))
        self.assertFalse(self.fail_twice() == "")
        async with self.client("--write") as client:
            wrong = await client.call_tool("blocks_decide", {
                **args, "step": "next-move", "role": "flow-po", "pick": "rebuild", "trust": self.trust})
            self.assertEqual(self.code(wrong), "wrong_role")
            gone = await client.call_tool("blocks_decide", {
                **args, "step": "nowhere", "pick": "rebuild", "trust": self.trust})
            self.assertEqual(self.code(gone), "no_decision")
            refused = await client.call_tool("blocks_decide", {
                **args, "step": "next-move", "pick": "rebuild", "session": "0000000000000000", "trust": self.trust})
            self.assertEqual(self.code(refused), "session_refused")
            right = await client.call_tool("blocks_decide", {
                **args, "step": "next-move", "pick": "rebuild", "reason": "the plan is sound", "trust": self.trust})
            self.assertFalse(right.isError, right.content)
            data = right.structuredContent
            self.assertEqual((data["step"], data["pick"]), ("next-move", "rebuild"))
            self.assertTrue(data["lines"])
            self.assertRegex(data["trust"], r"^[0-9a-f]{16}\.[0-9a-f]{16}$")
            self.trust = data["trust"]
        self.assertTrue(self.runner("next")[1].startswith("BUILD "))


if __name__ == "__main__":
    unittest.main()
