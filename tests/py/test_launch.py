import json
import os
import shutil
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from helpers import ROOT

sys.path.insert(0, str(ROOT))
from feature_flow.commands import launch

PROMPT = "Read /x/prompt-f-1.md in full (its sha256 is %s) and follow it as your whole prompt." % ("a" * 64)


def after(argv, flag):
    return argv[argv.index(flag) + 1]


class Launchers(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="launch-"))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.reply = self.tmp / "reply.txt"
        clean = {k: v for k, v in os.environ.items() if not k.startswith("FLOW_")}
        patcher = mock.patch.dict(os.environ, clean, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def claude(self, agent):
        return launch.get("claude").command(agent, PROMPT, ROOT, self.reply)

    def test_claude_argv_for_the_builder(self):
        argv = self.claude("ticket-builder")
        self.assertEqual(argv[:2], ["claude", "-p"])
        self.assertEqual(after(argv, "--agent"), "ticket-builder")
        self.assertEqual(after(argv, "--model"), "sonnet")
        self.assertEqual(after(argv, "--output-format"), "json")
        self.assertEqual(after(argv, "--permission-prompts"), "none")
        self.assertEqual(after(argv, "--allowedTools"), "Read,Glob,Grep,Edit,Write,Bash")
        agent = json.loads(after(argv, "--agents"))["ticket-builder"]
        self.assertIn("You are the builder", agent["prompt"])
        self.assertEqual(agent["tools"], ["Read", "Glob", "Grep", "Edit", "Write", "Bash"])
        self.assertNotIn("hooks", agent)

    def test_claude_argv_for_the_reviewer_carries_the_role_files_hook(self):
        argv = self.claude("ticket-reviewer")
        agent = json.loads(after(argv, "--agents"))["ticket-reviewer"]
        entry = agent["hooks"]["PreToolUse"][0]
        self.assertEqual(entry["matcher"], "Bash")
        hook = entry["hooks"][0]
        self.assertEqual(hook["type"], "command")
        self.assertTrue(hook["command"].startswith("python3 -I -c '\n"))
        self.assertIn("it changes files", hook["command"])
        self.assertTrue(hook["command"].rstrip().endswith("'"))
        self.assertEqual(after(argv, "--allowedTools"), "Read,Glob,Grep,Bash")

    def test_role_file_reads_the_front_matter(self):
        role = launch.role_file(ROOT / "scripts", "flow-scout", ROOT)
        self.assertEqual(role["name"], "flow-scout")
        self.assertEqual(role["model"], "haiku")
        self.assertEqual(role["tools"], ["Read", "Glob", "Grep", "Bash"])
        self.assertTrue(role["description"])
        self.assertTrue(role["body"].strip())
        self.assertIsNone(launch.role_file(ROOT / "scripts", "ticket-builder", ROOT)["hook"])

    def test_default_models(self):
        for agent, model in (("ticket-builder", "sonnet"), ("flow-tester", "sonnet"), ("ticket-reviewer", "sonnet"),
                             ("flow-scout", "haiku"), ("flow-web", "haiku")):
            self.assertEqual(after(self.claude(agent), "--model"), model, agent)
        for agent in ("flow-po", "flow-architect", "plan-reviewer"):
            self.assertNotIn("--model", self.claude(agent), agent)

    def test_flow_models_changes_one_role_and_default_drops_one(self):
        with mock.patch.dict(os.environ, {"FLOW_MODELS": "reviewer=opus, scout=default"}):
            self.assertEqual(after(self.claude("ticket-reviewer"), "--model"), "opus")
            self.assertNotIn("--model", self.claude("flow-scout"))
            self.assertEqual(after(self.claude("ticket-builder"), "--model"), "sonnet")

    def test_a_bad_flow_models_part_names_the_part(self):
        for bad in ("reviewer", "bogus=opus"):
            with self.assertRaises(ValueError) as caught:
                launch.models("claude", {"FLOW_MODELS": "builder=opus," + bad})
            self.assertIn(bad, str(caught.exception))

    def test_codex_argv_for_a_reader_and_a_writer(self):
        codex = launch.get("codex")
        reader = codex.command("ticket-reviewer", PROMPT, ROOT, self.reply)
        self.assertEqual(reader[:3], ["codex", "exec", "-"])
        self.assertEqual(after(reader, "--sandbox"), "read-only")
        self.assertNotIn("--add-dir", reader)
        self.assertEqual(after(reader, "-o"), str(self.reply))
        self.assertNotIn("-m", reader)
        writer = codex.command("ticket-builder", PROMPT, ROOT, self.reply)
        self.assertEqual(after(writer, "--sandbox"), "workspace-write")
        self.assertTrue(Path(after(writer, "--add-dir")).name == ".git" or "git" in after(writer, "--add-dir"))
        with mock.patch.dict(os.environ, {"FLOW_MODELS": "builder=gpt-x"}):
            self.assertEqual(after(codex.command("ticket-builder", PROMPT, ROOT, self.reply), "-m"), "gpt-x")

    def test_an_unknown_launcher_is_a_value_error(self):
        for name in ("nope", "fake:", ""):
            with self.assertRaises(ValueError):
                launch.get(name)

    def test_the_subagent_launcher_starts_nothing_and_has_the_claude_model_defaults(self):
        launcher = launch.get("subagent")
        self.assertEqual(launcher.name, "subagent")
        with self.assertRaises(NotImplementedError):
            launcher.run("ticket-builder", PROMPT, ROOT, self.reply)
        self.assertEqual(launch.models("subagent", {}), launch.models("claude", {}))
        self.assertEqual(launch.models("subagent", {"FLOW_MODELS": "reviewer=opus"})["reviewer"], "opus")
        with mock.patch.dict(os.environ, {"FLOW_MODELS": "builder=opus"}):
            self.assertEqual(launcher.model("ticket-builder"), "opus")
            self.assertEqual(launcher.model("flow-scout"), "haiku")

    def test_the_fake_launcher_runs_a_script_without_the_session(self):
        script = self.tmp / "fake.py"
        script.write_text("import os, sys\nprint(sys.argv[1], sys.argv[2], 'FLOW_SESSION' in os.environ, "
                          "'FLOW_TRUST' in os.environ, sys.stdin.read())\n", encoding="utf-8")
        env = {"FLOW_SESSION": "s", "FLOW_TRUST": "t"}
        with mock.patch.dict(os.environ, env):
            out = launch.get("fake:%s" % script).run("flow-po", "hi", self.tmp, self.reply)
            self.assertEqual(out.split(), ["flow-po", "default", "False", "False", "hi"])
            self.assertIn("FLOW_SESSION", os.environ)

    def test_a_command_that_does_not_exist_raises_os_error(self):
        with mock.patch.dict(os.environ, {"PATH": str(self.tmp)}):
            with self.assertRaises(OSError):
                launch.get("claude").run("ticket-builder", PROMPT, ROOT, self.reply)

    def test_claude_reply_is_the_result_field_and_plain_output_passes_through(self):
        # the shim runs through this interpreter, so no shell or .cmd file stands between it and its arguments
        shim = self.tmp / "claude_shim.py"
        for out, want in (('{"result": "done it"}', "done it"), ("plain words", "plain words")):
            shim.write_text("import sys\nsys.stdin.read()\nprint(%r)\n" % out, encoding="utf-8")
            started = lambda argv: [sys.executable, str(shim)] + list(argv[1:])
            with mock.patch.object(launch, "resolved", started):
                self.assertEqual(launch.get("claude").run("ticket-builder", PROMPT, ROOT, self.reply).strip(), want)

    def test_a_program_is_started_by_its_full_path_on_path(self):
        program = self.tmp / "claude"
        program.write_text("#!/bin/sh\n", encoding="utf-8")
        program.chmod(program.stat().st_mode | stat.S_IEXEC)
        (self.tmp / "claude.cmd").write_text("@echo off\r\n", encoding="utf-8")
        with mock.patch.dict(os.environ, {"PATH": str(self.tmp)}):
            found = launch.resolved(["claude", "-p"])
        self.assertEqual(Path(found[0]).parent, self.tmp)
        self.assertEqual(Path(found[0]).stem.lower(), "claude")
        self.assertEqual(found[1:], ["-p"])
        with mock.patch.dict(os.environ, {"PATH": str(self.tmp / "none")}):
            self.assertEqual(launch.resolved(["claude", "-p"]), ["claude", "-p"])

if __name__ == "__main__":
    unittest.main()
