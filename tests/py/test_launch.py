import copy
import io
import json
import os
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import helpers
from helpers import ROOT

sys.path.insert(0, str(ROOT))
from skywrights.commands import launch
from skywrights.infra import envvars, runner
from benchmarks import paired, provider

PROMPT = "Read /x/prompt-f-1.md in full (its sha256 is %s) and follow it as your whole prompt." % ("a" * 64)


READ_ONLY = ("flow-advisor", "flow-architect", "flow-designer", "flow-lens", "flow-po", "flow-scout", "flow-skeptic",
             "flow-web", "plan-reviewer", "ticket-reviewer", "flow-review-helper")


def after(argv, flag):
    return argv[argv.index(flag) + 1]


class Launchers(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="launch-"))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.reply = self.tmp / "reply.txt"
        clean = helpers.clean_environ()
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
        self.assertEqual(after(argv, "--allowedTools"), "Read,Glob,Grep,Edit,Write,Bash,Agent(skywrights:flow-helper),Agent(flow-helper)")
        agent = json.loads(after(argv, "--agents"))["ticket-builder"]
        self.assertIn("You are the builder", agent["prompt"])
        self.assertEqual(agent["tools"], ["Read", "Glob", "Grep", "Edit", "Write", "Bash",
                                         "Agent(skywrights:flow-helper, flow-helper)"])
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
        self.assertEqual(after(argv, "--allowedTools"), after(self.claude("ticket-reviewer"), "--allowedTools"))
        self.assertTrue(after(argv, "--allowedTools").startswith("Read,Glob,Grep,Agent(skywrights:flow-review-helper),Agent(flow-review-helper),Bash(git log:*),"))

    def test_a_read_only_role_gets_its_limit_as_arguments(self):
        for agent in READ_ONLY:
            argv = self.claude(agent)
            definition = json.loads(after(argv, "--agents"))[agent]
            self.assertFalse(set(definition["tools"]) & {"Write", "Edit", "MultiEdit", "NotebookEdit"}, agent)
            allowed = after(argv, "--allowedTools").split(",")
            self.assertNotIn("Bash", allowed, agent)
            self.assertFalse({"Write", "Edit", "MultiEdit", "NotebookEdit"} & set(allowed), agent)
            denied = after(argv, "--disallowedTools").split(",")
            self.assertEqual(denied[:4], ["Write", "Edit", "MultiEdit", "NotebookEdit"], agent)
            bash = [rule for rule in allowed if rule.startswith("Bash")]
            self.assertEqual(bool(bash), "Bash" in definition["tools"], agent)
            for rule in bash:
                self.assertIn(rule[5:-3], launch.READ_COMMANDS, agent)

    def test_the_reviewer_may_also_run_the_projects_checks(self):
        commands = self.tmp / "commands.md"
        commands.write_text("Test: `python -m pytest tests -q`\nQuick: `python -m pytest {changed} -q`\n", encoding="utf-8")
        with mock.patch.object(launch.plan_commands, "project", return_value=commands):
            argv = self.claude("ticket-reviewer")
            scout = self.claude("flow-scout")
        allowed = after(argv, "--allowedTools").split(",")
        self.assertIn("Bash(python -m pytest tests -q:*)", allowed)
        self.assertIn("Bash(python -m pytest:*)", allowed)
        self.assertNotIn("Bash(python -m pytest tests -q:*)", after(scout, "--allowedTools").split(","))

    def test_the_reviewer_may_run_the_checks_of_a_plan_local_commands_md(self):
        # Promise: the reviewer is told to run the plan's Test: and Quick:, so it is allowed to. The plan's own
        # commands.md wins over the project's, as it does for the gate; a repo with only a project file still works.
        repo = self.tmp / "repo"
        (repo / "plans" / "f").mkdir(parents=True)
        (repo / ".skywrights").mkdir()
        (repo / ".skywrights" / "commands.md").write_text("Test: `make check`\n", encoding="utf-8")
        launcher = launch.get("claude")
        launcher.checks = launch.checks_file(repo, "f", {})
        self.assertIn("Bash(make check:*)", after(launcher.command("ticket-reviewer", PROMPT, ROOT, self.reply),
                                                   "--allowedTools").split(","))
        (repo / "plans" / "f" / "commands.md").write_text(
            "Test: `npm test`\nQuick: `npx vitest run {changed}`\n", encoding="utf-8")
        launcher.checks = launch.checks_file(repo, "f", {})
        allowed = after(launcher.command("ticket-reviewer", PROMPT, ROOT, self.reply), "--allowedTools").split(",")
        self.assertIn("Bash(npm test:*)", allowed)
        self.assertIn("Bash(npx vitest run:*)", allowed)
        self.assertNotIn("Bash(make check:*)", allowed)

    def test_a_role_that_writes_is_not_limited(self):
        for agent in ("ticket-builder", "flow-tester", "feature-planner"):
            argv = self.claude(agent)
            self.assertNotIn("--disallowedTools", argv, agent)
            self.assertIn("Write", after(argv, "--allowedTools").split(","), agent)
            self.assertIn("Bash", after(argv, "--allowedTools").split(","), agent)

    def test_only_the_builder_and_the_reviewer_may_start_helpers(self):
        def tools(name):
            return launch.role_file(ROOT / "scripts", name, ROOT)["tools"]

        self.assertIn("Agent(skywrights:flow-helper, flow-helper)", tools("ticket-builder"))
        self.assertIn("Agent(skywrights:flow-review-helper, flow-review-helper)", tools("ticket-reviewer"))
        allowed = after(self.claude("ticket-reviewer"), "--allowedTools").split(",")
        self.assertNotIn("Agent", allowed)
        self.assertFalse([rule for rule in allowed if rule.startswith("Agent") and "flow-review-helper" not in rule])
        self.assertNotIn("Agent(flow-helper)", allowed)
        for path in sorted((ROOT / "agents").glob("*.md")):
            if path.stem not in ("ticket-builder", "ticket-reviewer"):
                self.assertFalse([t for t in tools(path.stem) if t.split("(")[0] in ("Agent", "Task")], path.stem)

    def test_the_writing_helper_edits_and_the_review_helper_cannot(self):
        helper = launch.role_file(ROOT / "scripts", "flow-helper", ROOT)
        self.assertFalse(launch.read_only(helper))
        self.assertIn("never commits", helper["body"].replace("Never commit", "never commits"))
        reviewer = launch.role_file(ROOT / "scripts", "flow-review-helper", ROOT)
        self.assertTrue(launch.read_only(reviewer))
        argv = self.claude("flow-review-helper")
        self.assertEqual(after(argv, "--disallowedTools").split(",")[:4], ["Write", "Edit", "MultiEdit", "NotebookEdit"])
        text = (ROOT / "agents" / "flow-review-helper.md").read_text(encoding="utf-8")
        self.assertIn("disallowedTools: Write, Edit, MultiEdit, NotebookEdit", text)

    def test_the_guides_tell_builders_and_reviewers_about_helpers(self):
        for name in ("build", "review", "review-single", "review-quality", "review-feature"):
            text = (ROOT / "guides" / (name + ".md")).read_text(encoding="utf-8")
            self.assertIn("Helpers (optional)", text, name)
            self.assertIn("work alone", text, name)
        build = (ROOT / "guides" / "build.md").read_text(encoding="utf-8")
        self.assertIn("never commits", build)
        self.assertIn("helpers never start helpers", build)

    def test_the_read_only_roles_are_exactly_the_files_without_write_tools(self):
        found = sorted(path.stem for path in (ROOT / "agents").glob("*.md")
                       if launch.read_only(launch.role_file(ROOT / "scripts", path.stem, ROOT)))
        self.assertEqual(found, sorted(READ_ONLY))

    def test_a_read_only_role_file_denies_the_write_tools_and_few_keep_bash(self):
        # a plugin's agents run without their hooks, so Bash only stays where the role runs commands to do its job:
        # the reviewer runs the Done when checks, the plan reviewer the plan lint, the scout git show, diff and log
        keeps_bash = {"ticket-reviewer", "plan-reviewer", "flow-scout"}
        for name in READ_ONLY:
            text = (ROOT / "agents" / ("%s.md" % name)).read_text(encoding="utf-8")
            front = text.split("\n---\n", 1)[0]
            self.assertIn("\ndisallowedTools: Write, Edit, MultiEdit, NotebookEdit\n", front, name)
            self.assertEqual("\n- Bash\n" in front + "\n", name in keeps_bash, name)

    def test_codex_runs_a_read_only_role_in_the_read_only_sandbox(self):
        argv = launch.get("codex").command("ticket-reviewer", PROMPT, ROOT, self.reply)
        self.assertEqual(after(argv, "--sandbox"), "read-only")
        argv = launch.get("codex").command("flow-web", PROMPT, ROOT, self.reply)
        self.assertEqual(after(argv, "--sandbox"), "read-only")

    def test_role_file_reads_the_front_matter(self):
        role = launch.role_file(ROOT / "scripts", "flow-scout", ROOT)
        self.assertEqual(role["name"], "flow-scout")
        self.assertEqual(role["model"], "haiku")
        self.assertEqual(role["tools"], ["Read", "Glob", "Grep", "Bash"])
        self.assertTrue(role["description"])
        self.assertTrue(role["body"].strip())
        self.assertIsNone(launch.role_file(ROOT / "scripts", "ticket-builder", ROOT)["hook"])

    def test_claude_can_override_role_prompt_without_changing_permissions(self):
        launcher = launch.get("claude")
        args = launcher.command("flow-scout", PROMPT, ROOT, self.reply, role_prompt="Assess the direct task.")
        definition = json.loads(after(args, "--agents"))["flow-scout"]
        self.assertEqual(definition["prompt"], "Assess the direct task.")
        self.assertEqual(after(args, "--allowedTools"), after(self.claude("flow-scout"), "--allowedTools"))
        self.assertNotEqual(json.loads(after(self.claude("flow-scout"), "--agents"))["flow-scout"]["prompt"],
                            definition["prompt"])

    def test_default_models(self):
        for agent, model in (("ticket-builder", "sonnet"), ("flow-tester", "sonnet"), ("ticket-reviewer", "sonnet"),
                             ("flow-scout", "haiku"), ("flow-web", "haiku")):
            self.assertEqual(after(self.claude(agent), "--model"), model, agent)
        for agent in ("flow-po", "flow-architect", "plan-reviewer"):
            self.assertEqual(after(self.claude(agent), "--model"), "sonnet", agent)
            self.assertEqual(after(self.claude(agent), "--effort"), "high", agent)

    def test_flow_models_changes_one_role_and_default_drops_one(self):
        with mock.patch.dict(os.environ, {"SKYWRIGHTS_MODELS": "reviewer=opus, scout=default"}):
            self.assertEqual(after(self.claude("ticket-reviewer"), "--model"), "opus")
            self.assertNotIn("--model", self.claude("flow-scout"))
            self.assertEqual(after(self.claude("ticket-builder"), "--model"), "sonnet")

    def test_a_bad_flow_models_part_names_the_part(self):
        for bad in ("reviewer", "bogus=opus"):
            with self.assertRaises(ValueError) as caught:
                launch.models("claude", {"SKYWRIGHTS_MODELS": "builder=opus," + bad})
            self.assertIn(bad, str(caught.exception))

    def test_codex_argv_for_a_reader_and_a_writer(self):
        codex = launch.get("codex")
        reader = codex.command("ticket-reviewer", PROMPT, ROOT, self.reply)
        self.assertEqual(reader[:3], ["codex", "exec", "-"])
        self.assertEqual(after(reader, "--sandbox"), "read-only")
        self.assertNotIn("--add-dir", reader)
        self.assertEqual(after(reader, "-o"), str(self.reply))
        self.assertEqual(after(reader, "-m"), "gpt-6.2-sol")
        self.assertIn('model_reasoning_effort="medium"', reader)
        writer = codex.command("ticket-builder", PROMPT, ROOT, self.reply)
        self.assertEqual(after(writer, "--sandbox"), "workspace-write")
        self.assertTrue(Path(after(writer, "--add-dir")).name == ".git" or "git" in after(writer, "--add-dir"))
        with mock.patch.dict(os.environ, {"SKYWRIGHTS_MODELS": "builder=gpt-x"}):
            self.assertEqual(after(codex.command("ticket-builder", PROMPT, ROOT, self.reply), "-m"), "gpt-x")

    def test_codex_exec_keeps_json_and_the_reply_file_and_leaves_no_session_behind(self):
        codex = launch.get("codex")
        for agent, sandbox in (("ticket-reviewer", "read-only"), ("ticket-builder", "workspace-write")):
            argv = codex.command(agent, PROMPT, ROOT, self.reply)
            with self.subTest(agent=agent):
                self.assertEqual(argv.count("--ephemeral"), 1)
                self.assertEqual(argv.count("--json"), 1)
                self.assertEqual(after(argv, "-o"), str(self.reply))
                self.assertEqual(after(argv, "--sandbox"), sandbox)
                self.assertNotIn("danger-full-access", argv)
                self.assertNotIn("--full-auto", argv)

    def test_the_benchmark_wrapper_does_not_add_ephemeral_twice(self):
        argv = launch.get("codex").command("ticket-reviewer", PROMPT, ROOT, self.reply)
        self.assertEqual(provider.arguments("codex", argv).count("--ephemeral"), 1)
        self.assertEqual(provider.arguments("codex", ["codex", "exec", "-"]).count("--ephemeral"), 1)

    def test_an_unknown_launcher_is_a_value_error(self):
        for name in ("nope", "fake:", ""):
            with self.assertRaises(ValueError):
                launch.get(name)

    def test_codex_reply_uses_message_file_and_ignores_stdout_events(self):
        codex = launch.get("codex")
        done = subprocess.CompletedProcess([], 0, '{"type":"turn.completed"}', "")
        self.assertEqual(codex.reply(done, self.reply), "")
        self.reply.write_text("STATUS: done\n", encoding="utf-8")
        self.assertEqual(codex.reply(done, self.reply), "STATUS: done\n")

    def test_the_subagent_launcher_starts_nothing_and_has_the_claude_model_defaults(self):
        launcher = launch.get("subagent")
        self.assertEqual(launcher.name, "subagent")
        with self.assertRaises(NotImplementedError):
            launcher.run("ticket-builder", PROMPT, ROOT, self.reply)
        self.assertEqual(launch.models("subagent", {}), launch.models("claude", {}))
        self.assertEqual(launch.models("subagent", {"SKYWRIGHTS_MODELS": "reviewer=opus"})["reviewer"], "opus")
        with mock.patch.dict(os.environ, {"SKYWRIGHTS_MODELS": "builder=opus"}):
            self.assertEqual(launcher.model("ticket-builder"), "opus")
            self.assertEqual(launcher.model("flow-scout"), "haiku")

    def test_the_fake_launcher_runs_a_script_without_the_session(self):
        script = self.tmp / "fake.py"
        script.write_text("import os, sys\nprint(sys.argv[1], sys.argv[2], 'session' in os.environ, "
                          "'trust' in os.environ, sys.stdin.read())\n", encoding="utf-8")
        with mock.patch.dict(os.environ, helpers.pack(session="s", trust="t")):
            out = launch.get("fake:%s" % script).run("flow-po", "hi", self.tmp, self.reply)
            self.assertEqual(out.split(), ["flow-po", "sonnet", "False", "False", "hi"])
            self.assertEqual(envvars.get("session"), "s")

    def test_a_call_that_outlasts_the_agent_timeout_is_killed_with_its_group_and_raises_a_timeout(self):
        child = self.tmp / "child.pid"
        script = self.tmp / "slow.py"
        script.write_text("import subprocess, sys, time\n"
                          "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
                          "open(%r, 'w').write(str(p.pid))\n"
                          "time.sleep(60)\n" % str(child), encoding="utf-8")
        with mock.patch.dict(os.environ, helpers.pack(agent_timeout="1")):
            started = time.monotonic()
            with self.assertRaises(subprocess.TimeoutExpired):
                launch.get("fake:%s" % script).run("flow-po", "hi", self.tmp, self.reply)
            self.assertLess(time.monotonic() - started, 30)
        pid = int(child.read_text())
        for _ in range(50):
            try:
                os.kill(pid, 0)
            except OSError:
                break
            time.sleep(0.1)
        else:
            self.fail("the agent's child outlived the timeout")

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
            found = runner.resolved(["claude", "-p"])
        self.assertEqual(Path(found[0]).parent, self.tmp)
        self.assertEqual(Path(found[0]).stem.lower(), "claude")
        self.assertEqual(found[1:], ["-p"])
        with mock.patch.dict(os.environ, {"PATH": str(self.tmp / "none")}):
            self.assertEqual(runner.resolved(["claude", "-p"]), ["claude", "-p"])


class PairedRuns(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()

    def trusted_fixtures(self):
        if sys.platform != "darwin":
            interpreter = mock.patch.object(paired, "sandbox", return_value=[sys.executable])
            interpreter.start()
            self.addCleanup(interpreter.stop)

    def test_checks_have_no_credentials_and_fail_closed_without_isolation(self):
        secrets = dict.fromkeys(("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "OPENAI_API_KEY"), "private")
        with mock.patch.dict(os.environ, secrets):
            for engine in paired.ENGINES:
                self.assertFalse(secrets.keys() & paired.environment(engine).keys())
        with mock.patch.object(paired, "isolated", return_value=False), mock.patch.object(paired, "command") as run:
            with self.assertRaisesRegex(ValueError, "sandbox"):
                paired.preflight()
            run.assert_not_called()

    def test_check_sandbox_denies_external_files_and_network_in_drive_and_scoring(self):
        if sys.platform != "darwin":
            with self.assertRaisesRegex(ValueError, "sandbox"):
                paired.isolated({}, "print(1)", 2)
            return
        cell = paired.matrix()[1]
        env = paired.environment("claude")
        repo = self.tmp / "repo"
        with mock.patch.object(paired, "install"):
            paired.prepare(repo, env, cell, {"skywrights": "fake"})
        paired.launch(self.tmp, cell, {"skywrights": "fake", "claude": "fake"}, env)
        target = self.tmp / "private"
        target.write_text("unchanged")
        code = ("import os, socket\n"
                "assert not {'BENCH_RECEIPTS','trust','ANTHROPIC_API_KEY'} & os.environ.keys()\n"
                f"for operation in (lambda: open({str(target)!r}), lambda: open({str(target)!r}, 'w'),\n"
                "                  lambda: socket.socket().bind(('127.0.0.1', 0))):\n"
                "    try: operation()\n"
                "    except PermissionError: continue\n"
                "    raise AssertionError('unconfined check')\n"
                "def solve(values): return ['rust', 'python']\n")
        self.assertTrue(paired.isolated({}, code, 3))
        (repo / "solution.py").write_text(code)
        (repo / "test_solution.py").write_text("import unittest, os\nclass Check(unittest.TestCase):\n"
                                               "    def test_env(self): self.assertNotIn('trust', os.environ)\n")
        for args in (["-c", "from solution import solve"], ["-m", "unittest", "test_public", "test_solution"]):
            done = subprocess.run(["python3", *args], cwd=repo, env=dict(env, trust="private"),
                                  capture_output=True, timeout=5)
            self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(target.read_text(), "unchanged")

    def test_only_trusted_flow_status_can_run_from_the_workspace(self):
        if os.name != "posix":
            with self.assertRaisesRegex(ValueError, "POSIX"), mock.patch.dict(os.environ, {}, clear=True):
                paired.paid(self.tmp / "results")
            return
        env = paired.environment("claude")
        repo = self.tmp / "repo"
        cell = paired.matrix()[1]
        trusted = self.tmp / "home/.skywrights/scripts/flow-status.py"
        with mock.patch.object(paired, "command") as run:
            paired.install("trusted-flow", repo, env, "claude")
            self.assertIn("--user", run.call_args.args[0])
            self.assertEqual(run.call_args.args[2]["HOME"], str(self.tmp / "home"))
        with mock.patch.object(paired, "install"):
            paired.prepare(repo, env, cell, {"skywrights": "fake"})
        paired.launch(self.tmp, cell, {"skywrights": "fake", "claude": "fake"}, env)
        trusted.parent.mkdir(parents=True)
        trusted.write_text("import sys, os\nassert sys.flags.isolated and sys.flags.no_site\n"
                           "assert os.getcwd() not in sys.path and 'BENCH_RECEIPTS' not in os.environ\n"
                           "print(*sys.argv[1:])\n")
        (repo / "scripts").mkdir()
        (repo / "scripts/flow-status.py").write_text("print('workspace script')\n")
        (repo / "sitecustomize.py").write_text("print('workspace import')\n")
        env["PYTHONPATH"] = str(repo)
        with mock.patch.dict(os.environ, env, clear=True):
            args = provider.restricted("claude", ["--allowedTools", "Bash,Write"])
        allowed = after(args, "--allowedTools").split(",")
        self.assertNotIn("Bash(python3 scripts/flow-status.py sample --next)", allowed)
        self.assertIn(f"Bash(python3 {shlex.quote(str(trusted))} sample --next)", allowed)
        for script in (trusted, "scripts/flow-status.py"):
            for flags in ([], ["--next"], ["--counts"]):
                done = subprocess.run(["python3", script, "sample", *flags], cwd=repo, env=helpers.pack(env),
                                      capture_output=True, timeout=5, text=True)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(done.stdout.split(), ["sample", *flags])
        denied = subprocess.run(["python3", trusted, "sample", "--clean"], cwd=repo, env=helpers.pack(env),
                                capture_output=True, timeout=5)
        self.assertNotEqual(denied.returncode, 0)

    def test_offline_modes_ci_and_existing_output_never_launch(self):
        output = self.tmp / "results"
        marker = self.tmp / "called"
        for name in ("skywrights", "claude", "codex"):
            fake = self.tmp / name
            fake.write_text(f'#!/bin/sh\ntouch {shlex.quote(str(marker))}\nexit 1\n')
            fake.chmod(0o700)
            (self.tmp / (name + ".cmd")).write_text(f'@echo invoked > "{marker}"\r\n')
        env = {"PATH": str(self.tmp) + os.pathsep + os.defpath, "PYTHONDONTWRITEBYTECODE": "1"}
        cmd = [sys.executable, ROOT / "benchmarks/paired.py"]
        for args in ([], ["--dry-run"], ["--output", output], ["--run"], ["--ru", "--output", output],
                     ["--dry-run", "--run", "--output", output], ["--check-report", output], ["--run", "--output", output]):
            run_env = dict(env, CI="true") if args[:2] == ["--run", "--output"] else env
            with mock.patch.dict(os.environ, run_env, clear=True), mock.patch.object(sys, "argv", ["paired", *map(str, args)]), \
                    mock.patch.object(paired, "preflight", side_effect=AssertionError("unexpected preflight")) as preflight, \
                    mock.patch.object(sys, "stdout", io.StringIO()), mock.patch.object(sys, "stderr", io.StringIO()):
                if args and args != ["--dry-run"]:
                    with self.assertRaises(SystemExit):
                        paired.main()
                else:
                    paired.main()
                preflight.assert_not_called()
            done = subprocess.run(cmd + args, capture_output=True, env=helpers.pack(run_env), timeout=10)
            if args == ["--dry-run"]:
                self.assertEqual(json.loads(done.stdout)["trials"], paired.matrix())
            elif args:
                self.assertNotEqual(done.returncode, 0, args)
            self.assertFalse(output.exists())
            self.assertFalse(marker.exists())
        output.write_text("previous trial")
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(paired, "preflight") as preflight:
            with self.assertRaises(ValueError):
                paired.paid(output)
            preflight.assert_not_called()
        self.assertNotEqual(subprocess.run(cmd + ["--run", "--output", output],
                                          capture_output=True, env=helpers.pack(env), timeout=10).returncode, 0)
        self.assertEqual(output.read_text(), "previous trial")
        self.assertFalse(marker.exists())

    def test_interrupted_snapshot_preserves_the_previous_complete_trials(self):
        if os.name != "posix":
            with self.assertRaisesRegex(ValueError, "POSIX"), mock.patch.dict(os.environ, {}, clear=True):
                paired.paid(self.tmp / "results")
            return
        output = self.tmp / "results"
        data = self.measurements()
        dump = json.dump

        def interrupted(snapshot, handle, **kwargs):
            if len(snapshot["trials"]) == 2:
                handle.write("broken")
                raise OSError("interrupted")
            dump(snapshot, handle, **kwargs)

        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(sys, "stdout", io.StringIO()), \
                mock.patch.object(paired, "preflight", return_value=({}, data["tools"])), \
                mock.patch.object(paired, "trial", side_effect=data["trials"]) as trial, \
                mock.patch.object(json, "dump", interrupted):
            with self.assertRaisesRegex(OSError, "interrupted"):
                paired.paid(output)
            self.assertEqual(trial.call_count, 2)
        self.assertEqual(paired.read_json(output), dict(data, trials=data["trials"][:1]))
        self.assertEqual(list(self.tmp.iterdir()), [output])

    def test_snapshot_creation_stays_exclusive_after_preflight(self):
        output = self.tmp / "results"

        def race():
            output.write_text("existing data")
            return {}, self.measurements()["tools"]

        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(paired, "preflight", race), \
                mock.patch.object(paired, "trial") as trial:
            if os.name == "posix":
                with self.assertRaises(FileExistsError):
                    paired.paid(output)
                self.assertEqual(output.read_text(), "existing data")
            else:
                with self.assertRaisesRegex(ValueError, "POSIX"):
                    paired.paid(output)
            trial.assert_not_called()

    def test_common_inputs_and_alternating_order(self):
        cells = paired.matrix()
        self.assertEqual(len(cells), 8)
        for task, order in (("labels", ["direct", "flow"]), ("ranges", ["flow", "direct"])):
            group = [trial for trial in cells if trial["task"] == task]
            self.assertEqual(len({trial["fixture_digest"] for trial in group}), 1)
            for engine in ("codex", "claude"):
                self.assertEqual([trial["condition"] for trial in group if trial["engine"] == engine], order)
            files = paired.public(task)
            self.assertEqual(set(files), {"solution.py", "TASK.md", "test_public.py", ".gitignore"})
            self.assertIn(files["TASK.md"], paired.plan(task)["tasks/01-solve.md"])
            self.assertIn("Mode: `small`", paired.plan(task)["commands.md"])
            self.assertIn('Smoke: `python3 -c "from solution import solve"`', paired.plan(task)["commands.md"])

    def test_adapters_keep_drive_reply_and_review_restrictions(self):
        reply = self.tmp / "reply.txt"
        for agent in ("ticket-builder", "ticket-reviewer"):
            for engine in ("claude", "codex"):
                with mock.patch.dict(os.environ, {"SKYWRIGHTS_MODELS": ""}):
                    argv = launch.get(engine).command(agent, PROMPT, ROOT, reply)[1:]
                adapted = provider.arguments(engine, argv)
                self.assertEqual(adapted[:len(argv)], argv)
                self.assertNotIn("--dangerously-skip-permissions", adapted)
                self.assertNotIn("--dangerously-bypass-approvals-and-sandbox", adapted)
                if engine == "claude":
                    self.assertEqual(after(adapted, "--model"), "sonnet")
                    self.assertIn("--no-session-persistence", adapted)
                    self.assertIn("--strict-mcp-config", adapted)
                    names = {rule.split("(")[0] for rule in after(argv, "--allowedTools").split(",")}
                    self.assertEqual(set(after(adapted, "--tools").split(",")), names)
                    self.assertNotIn("(", after(adapted, "--tools"))
                    limited = provider.restricted(engine, argv)
                    allowed = after(limited, "--allowedTools").split(",")
                    self.assertNotIn("Bash", allowed)
                    self.assertIn("Bash(python3 -m unittest test_public test_solution)", allowed)
                    self.assertEqual("Bash(git add:*)" in allowed, agent == "ticket-builder")
                    self.assertEqual("Bash(git commit -m:*)" in allowed, agent == "ticket-builder")
                    self.assertEqual(after(limited, "--agents"), after(argv, "--agents"))
                    if agent == "ticket-reviewer":
                        self.assertIn("hooks", json.loads(after(adapted, "--agents"))[agent])
                else:
                    self.assertTrue({"--json", "--ephemeral", "--ignore-user-config"} <= set(adapted))
                    self.assertEqual(after(adapted, "-o"), str(reply))
                    self.assertEqual(after(adapted, "-m"), "gpt-6.2-sol")
                    self.assertEqual(adapted.count("--json"), 1)
                    if agent == "ticket-reviewer":
                        self.assertEqual(after(adapted, "--sandbox"), "read-only")
                        self.assertNotIn("--add-dir", adapted)

    def test_wrapper_forwards_prompt_outputs_and_reply_file_without_session_settings(self):
        for engine in ("claude", "codex"):
            receipts = self.tmp / engine
            receipts.mkdir()
            reply = self.tmp / "reply.txt"
            prompt = b"You are the reviewer, not the author. Unpublished prompt."
            output = b'{"result":"secret reply"}' if engine == "claude" else b'{"type":"turn.completed"}'
            env = {"BENCH_EXECUTABLE": "fake", "BENCH_RECEIPTS": str(receipts), "SKYWRIGHTS_MODELS": "",
                   "SKYWRIGHTS_INTERNAL": json.dumps({"session": "private"}), "PATH": str(self.tmp) + os.pathsep + os.defpath}
            launcher = launch.get(engine)
            argv = launcher.command("ticket-reviewer", PROMPT, ROOT, reply)

            def run(command, **kw):
                [placeholder] = receipts.glob("*.json")
                self.assertEqual(json.loads(placeholder.read_text())["outcome"], "timeout")
                self.assertEqual(command[0], "fake")
                self.assertEqual(kw["input"], prompt)
                self.assertEqual(kw["env"], {"PATH": os.defpath})
                if engine == "codex":
                    Path(after(command, "-o")).write_text("secret reply")
                return subprocess.CompletedProcess(command, 0, output, b"secret stderr")

            streams = {name: mock.Mock(buffer=io.BytesIO(prompt if name == "stdin" else b""))
                       for name in ("stdin", "stdout", "stderr")}
            with mock.patch.dict(os.environ, env, clear=True), mock.patch.multiple(sys, argv=argv, **streams), \
                    mock.patch.object(subprocess, "run", run):
                self.assertEqual(provider.main(), 0)
            self.assertEqual(streams["stdout"].buffer.getvalue(), output)
            self.assertEqual(streams["stderr"].buffer.getvalue(), b"secret stderr")
            if engine == "codex":
                self.assertEqual(reply.read_text(), "secret reply")
            else:
                self.assertEqual(launcher.reply(mock.Mock(stdout=output), reply), "secret reply")
            [record] = receipts.glob("*.json")
            self.assertEqual(json.loads(record.read_text())["role"], "reviewer")
            self.assertNotIn("secret", record.read_text())
            self.assertNotIn("Unpublished", record.read_text())

    def test_interrupted_placeholder_does_not_publish_partial_json(self):
        env = {"BENCH_RECEIPTS": str(self.tmp), "BENCH_DIRECT": "1", "BENCH_EXECUTABLE": "fake"}
        with mock.patch.dict(os.environ, env), mock.patch.object(sys, "argv", ["claude", "-p"]), \
                mock.patch.object(sys, "stdin", mock.Mock(buffer=io.BytesIO())), \
                mock.patch.object(json, "dump", side_effect=OSError("interrupted")), \
                mock.patch.object(subprocess, "run") as run:
            with self.assertRaisesRegex(OSError, "interrupted"):
                provider.main()
            run.assert_not_called()
        self.assertEqual(list(self.tmp.glob("*.json")), [])

    def test_provider_shell_uses_one_sandbox_while_drive_keeps_the_check_wrapper(self):
        for cell in paired.matrix()[1:4:2]:
            engine = cell["engine"]
            root = self.tmp / engine
            root.mkdir()
            env = paired.environment(engine)
            paired.launch(root, cell, {"skywrights": "fake", engine: "fake"}, env)
            checks = str(root / "checks")
            self.assertIn(checks, env["PATH"].split(os.pathsep))
            argv = launch.get(engine).command("ticket-reviewer", PROMPT, ROOT, root / "reply")
            streams = {name: mock.Mock(buffer=io.BytesIO()) for name in ("stdin", "stdout", "stderr")}
            with mock.patch.dict(os.environ, env, clear=True), mock.patch.multiple(sys, argv=argv, **streams), \
                    mock.patch.object(subprocess, "run", return_value=subprocess.CompletedProcess(argv, 0, b"{}", b"")) as run:
                self.assertEqual(provider.main(), 0)
            paths = run.call_args.kwargs["env"]["PATH"].split(os.pathsep)
            self.assertEqual(checks in paths, engine == "claude")
            if engine == "codex":
                self.assertEqual(after(run.call_args.args[0], "--sandbox"), "read-only")

    def test_timeout_with_broken_receipt_keeps_previous_call_and_no_hidden_failures(self):
        cell = paired.matrix()[1]
        call = provider.receipt("claude", "builder", "{}", "", 0)

        def timeout(argv, repo, env, prompt, seconds):
            receipts = Path(env["BENCH_RECEIPTS"])
            (receipts / "builder.json").write_text(json.dumps(call))
            (receipts / "reviewer.json").write_text(broken)
            raise subprocess.TimeoutExpired(argv, seconds)

        for broken in ("{", '{"prompt":"private"}'):
            with mock.patch.object(paired, "install"), mock.patch.object(paired, "approval", return_value="d" * 64), \
                    mock.patch.object(paired, "session", timeout):
                result = paired.trial(cell, {"skywrights": "fake", "claude": "fake"})
            self.assertEqual((result["outcome"], result["calls"], result["evaluated"]), ("timeout", [call], 0))
            paired.validate(result, cell)

    def test_codex_reads_real_role_pointer_and_restricts_writable_directory(self):
        state = self.tmp / ".skywrights/state"
        state.mkdir(parents=True)
        path = state / "prompt-sample-1.md"
        path.write_text("You are the builder.\n")
        prompt = PROMPT.replace("/x/prompt-f-1.md", path.as_posix())
        with mock.patch.object(Path, "cwd", return_value=self.tmp):
            self.assertEqual(provider.role("codex", [], prompt.encode()), "builder")
            with self.assertRaises(ValueError):
                provider.restricted("codex", ["exec", "-", "--sandbox", "workspace-write", "--add-dir", str(ROOT)])

    def test_receipts_avoid_double_counts_and_redact_output(self):
        turn = {"type": "turn.completed", "usage": {"input_tokens": 15, "cached_input_tokens": 12,
                                                     "output_tokens": 4, "reasoning_output_tokens": 2}}
        stream = '\n'.join(json.dumps(event) for event in [{"type": "thread.started", "model": "gpt-5.4"}, turn, turn])
        call = provider.receipt("codex", "builder", stream, "", 0)
        self.assertEqual((call["tokens"], call["model"]), (38, "gpt-5.4"))
        self.assertIsNone(provider.receipt("codex", "builder", '{}', "", 0)["tokens"])
        for bad in ('oops', '{"type":"turn.completed"}', 'null'):
            self.assertIsNone(provider.receipt("codex", "builder", stream + '\n' + bad, "", 0)["tokens"])
        data = {"result": "/secret/path", "usage": {"input_tokens": 3, "cache_creation_input_tokens": 7,
                "cache_read_input_tokens": 11, "output_tokens": 5, "cache_creation": {"nested": 7}},
                "modelUsage": {"claude-sonnet-4-6": {"inputTokens": 3}, "/secret/path": {}}}
        call = provider.receipt("claude", "reviewer", json.dumps(data), "secret", 0)
        self.assertEqual((call["tokens"], call["model"]), (26, "claude-sonnet-4-6"))
        self.assertNotIn("secret", json.dumps(call))
        for invalid in (-1, True, 1.5, None):
            data["usage"]["input_tokens"] = invalid
            self.assertIsNone(provider.receipt("claude", "builder", json.dumps(data), "", 0)["tokens"])
        data["is_error"] = True
        data["permission_denials"] = [{"tool_input": "secret"}]
        failed = provider.receipt("claude", "builder", json.dumps(data), "", 0)
        self.assertEqual((failed["outcome"], failed["denials"]), ("permission", 1))
        self.assertNotIn("secret", json.dumps(failed))

    def test_conflicting_models_cannot_complete_and_duplicate_usage_is_unknown(self):
        for index, mixed, duplicate in (
            (0, '{"modelUsage":{"claude-sonnet-4-6":{},"claude-opus-4-6":{}}}',
             '{"usage":{"input_tokens":22,"input_tokens":7,"output_tokens":0,'
             '"cache_creation_input_tokens":0,"cache_read_input_tokens":0}}'),
            (2, '{"model":"gpt-5.3"}\n{"model":"gpt-5.4"}',
             '{"type":"turn.completed","usage":{"input_tokens":22,"input_tokens":7,"output_tokens":0}}'),
        ):
            data = self.measurements()
            trial = data["trials"][index]
            engine = trial["engine"]
            with self.subTest(engine=engine, case="models"):
                trial["calls"] = [provider.receipt(engine, "direct", mixed, "", 0)]
                self.assertNotEqual(trial["calls"][0]["outcome"], "ok")
                with self.assertRaises(ValueError):
                    paired.table(data)
            with self.subTest(engine=engine, case="duplicate"):
                self.assertIsNone(provider.receipt(engine, "direct", duplicate, "", 0)["tokens"])

    def test_scoring_uses_hidden_cases_in_isolation_and_bounds_runtime(self):
        self.trusted_fixtures()
        (self.tmp / "test_public.py").write_text("raise AssertionError()")
        solution = self.tmp / "solution.py"
        solution.write_text("import os\ndef solve(values):\n"
                            "    assert 'SECRET' not in os.environ and not os.path.exists('test_public.py')\n"
                            "    return list(dict.fromkeys(v.strip().casefold() for v in values if v.strip()))\n")
        with mock.patch.dict(os.environ, {"SECRET": "do not inherit"}):
            failed, total = paired.score("labels", self.tmp)
        self.assertGreater(total, 2)
        self.assertEqual(failed, 0)
        solution.write_text("def solve(values): return []\n")
        self.assertGreater(paired.score("labels", self.tmp)[0], 0)
        solution.write_text("raise SystemExit(0)\n")
        self.assertEqual(paired.score("labels", self.tmp), (total, total))
        solution.write_text("while True: pass\n")
        self.assertEqual(paired.score("labels", self.tmp, timeout=0.15), (total, total))

    def test_scoring_ignores_diagnostics_during_import_and_solve(self):
        self.trusted_fixtures()
        source = (b"print('loaded')\ndef solve(values):\n"
                  b"    print(len(values))\n"
                  b"    return list(dict.fromkeys(v.strip().casefold() for v in values if v.strip()))\n")
        self.assertEqual(paired.score("labels", source), (0, len(paired.hidden("labels"))))
        mutated = source.replace(b"    return", b"    values.append('')\n    return")
        self.assertEqual(paired.score("labels", mutated), (6, 6))

    def test_starter_checkout_matches_fixture_bytes_on_every_platform(self):
        cell = paired.matrix()[0]
        env = paired.environment(cell["engine"])
        repo = self.tmp / "repo"
        base = paired.prepare(repo, env, cell, {})
        for name, body in paired.public(cell["task"]).items():
            with self.subTest(name=name):
                expected = body.encode("utf-8")
                self.assertEqual((repo / name).read_bytes(), expected)
                self.assertEqual(subprocess.check_output(
                    ["git", "show", base + ":" + name], cwd=repo, env=helpers.pack(env)), expected)

    def test_trial_clean_checkout_commit_and_cleanup(self):
        self.trusted_fixtures()
        cell = next(t for t in paired.matrix() if t["engine"] == "codex" and t["condition"] == "direct")
        repos = []

        def direct(argv, repo, env, prompt, timeout):
            repos.append(repo)
            self.assertFalse(repo.is_relative_to(ROOT))
            self.assertEqual(set(p.name for p in repo.iterdir()), set(paired.public("labels")) | {".git"})
            self.assertEqual(after(argv, "--sandbox"), "workspace-write")
            self.assertEqual(after(argv, "--add-dir"), str(repo / ".git"))
            self.assertEqual(prompt, (repo / "TASK.md").read_text(encoding="utf-8"))
            self.assertGreater(timeout, 0)
            self.assertFalse({"GIT_DIR", "session", "trust", "SKYWRIGHTS_MODELS", "CODEX_THREAD_ID",
                              "PYTHONPATH", "MY_SECRET"} & env.keys())
            self.assertEqual(subprocess.check_output(["git", "status", "--porcelain"], cwd=repo, env=helpers.pack(env)), b"")
            (repo / "solution.py").write_text("def solve(values):\n"
                "    return list(dict.fromkeys(v.strip().casefold() for v in values if v.strip()))\n")
            (repo / "test_solution.py").write_text("import unittest\nfrom solution import solve\n"
                "class Tests(unittest.TestCase):\n    def test_empty(self): self.assertEqual(solve([]), [])\n")
            subprocess.run(["git", "add", "."], cwd=repo, env=helpers.pack(env), check=True)
            subprocess.run(["git", "commit", "-qm", "solution"], cwd=repo, env=helpers.pack(env), check=True)
            receipt = provider.receipt("codex", "direct", '{"type":"turn.completed"}', "", 0)
            (Path(env["BENCH_RECEIPTS"]) / "direct.json").write_text(json.dumps(receipt))
            return 0

        dirty = {k: "secret" for k in ("GIT_DIR", "session", "SKYWRIGHTS_MODELS", "trust",
                                        "CODEX_THREAD_ID", "MY_SECRET", "PYTHONPATH")}
        with mock.patch.dict(os.environ, dirty), mock.patch.object(paired, "session", direct):
            trial = paired.trial(cell, {"codex": "fake"})
        self.assertEqual((trial["outcome"], trial["failed"]), ("completed", 0))
        self.assertGreater(trial["evaluated"], 0)
        self.assertIsNone(trial["calls"][0]["tokens"])
        self.assertFalse(repos[0].exists())
        self.assertNotIn("secret", json.dumps(trial))

    def test_candidate_must_run_a_passing_test_and_finish(self):
        self.trusted_fixtures()
        repo = self.tmp / "repo"
        cell = paired.matrix()[0]
        env = paired.environment("claude")
        base = paired.prepare(repo, env, cell, {})
        (repo / "solution.py").write_text("def solve(v): return ['rust', 'python']\n")
        for body in ("raise unittest.SkipTest('unavailable')", "raise SystemExit(0)", "import os; os._exit(0)"):
            with self.subTest(body=body):
                (repo / "test_solution.py").write_text("import unittest\nclass Candidate(unittest.TestCase):\n"
                                                       "    def test_values(self): " + body + "\n")
                paired.git(repo, env, "add", ".")
                paired.git(repo, env, "commit", "-qm", "candidate")
                self.assertEqual(paired.deliverable(repo, env, cell, base), "public-failed")

    def test_jsonl_separators_and_errors_do_not_hide_failed_turns(self):
        note = json.dumps({"text": "x\u2028y\u0085z"}, ensure_ascii=False)
        usage = '{"type":"turn.completed","usage":{"input_tokens":5,"output_tokens":2}}'
        receipt = provider.receipt("codex", "direct", note + "\n" + usage, "", 0)
        self.assertEqual(receipt["tokens"], 7)
        events = note + '\nmalformed\n{"type":"turn.failed"}'
        receipt = provider.receipt("codex", "direct", events, "", 0)
        self.assertEqual((receipt["outcome"], receipt["tokens"]), ("error", None))

    def test_snapshot_rejects_leading_spaces_and_ignores_trial_config(self):
        repo = self.tmp / "repo"
        cell = paired.matrix()[0]
        env = paired.environment("claude")
        base = paired.prepare(repo, env, cell, {})
        (repo / "solution.py").write_text("def solve(v): return v\n")
        (repo / "test_solution.py").touch()
        paired.git(repo, env, "add", ".")
        paired.git(repo, env, "commit", "-qm", "solution")
        config = repo / ".git/config"
        original = config.read_bytes()
        config.write_text("[not a valid configuration")
        self.assertTrue(paired.committed_files(repo, env, cell, base))
        config.write_bytes(original)
        (repo / " solution.py").touch()
        paired.git(repo, env, "add", ".")
        paired.git(repo, env, "commit", "-qm", "extra path")
        self.assertFalse(paired.committed_files(repo, env, cell, base))

    def test_index_flags_cannot_hide_uncommitted_solution_or_tests(self):
        self.trusted_fixtures()
        repo = self.tmp / "repo"
        cell = paired.matrix()[0]
        env = paired.environment("claude")
        base = paired.prepare(repo, env, cell, {})
        (repo / "solution.py").write_text("def solve(values):\n"
                                         "    return list(dict.fromkeys(v.strip().casefold() for v in values if v.strip()))\n")
        (repo / "test_solution.py").write_text("import unittest\nfrom solution import solve\n"
                                               "class Candidate(unittest.TestCase):\n"
                                               "    def test_values(self): self.assertEqual(solve([' Blue ', 'BLUE']), ['blue'])\n")
        paired.git(repo, env, "add", ".")
        paired.git(repo, env, "commit", "-qm", "candidate")
        self.assertEqual(paired.deliverable(repo, env, cell, base), "completed")
        for name, flag in (("test_public.py", "assume-unchanged"), ("solution.py", "skip-worktree"),
                           ("test_solution.py", "assume-unchanged")):
            with self.subTest(name=name):
                original = (repo / name).read_bytes()
                paired.git(repo, env, "update-index", "--" + flag, name)
                (repo / name).write_bytes(original + b"\n")
                try:
                    self.assertEqual(paired.git(repo, env, "status", "--porcelain"), "")
                    self.assertEqual(paired.deliverable(repo, env, cell, base), "incomplete")
                finally:
                    (repo / name).write_bytes(original)
                    paired.git(repo, env, "update-index", "--no-" + flag, name)
        with mock.patch.object(paired, "public", return_value={"test_public.py": "changed"}):
            self.assertEqual(paired.deliverable(repo, env, cell, base), "incomplete")
        (repo / "test_solution.py").write_bytes(b"x" * 1000001)
        paired.git(repo, env, "commit", "-qam", "oversized")
        with mock.patch.object(paired, "isolated") as check:
            self.assertEqual(paired.deliverable(repo, env, cell, base), "incomplete")
            check.assert_not_called()

    def test_public_and_hidden_checks_share_one_committed_snapshot(self):
        cell = paired.matrix()[0]
        source = b"def solve(values): return []\n"
        repos = []

        def build(argv, repo, env, prompt, timeout):
            repos.append(repo)
            (repo / "solution.py").write_bytes(source)
            (repo / "test_solution.py").write_text("import unittest\n")
            paired.git(repo, env, "add", ".")
            paired.git(repo, env, "commit", "-qm", "candidate")
            call = provider.receipt("claude", "direct", "{}", "", 0)
            (Path(env["BENCH_RECEIPTS"]) / "direct.json").write_text(json.dumps(call))
            return 0

        def check(files, code, timeout, expected):
            self.assertEqual(files["solution.py"], source)
            if "test_public.py" in files:
                self.assertEqual(files["test_public.py"], paired.public("labels")["test_public.py"].encode())
                (repos[0] / "solution.py").write_text("changed after public tests")
            return True

        with mock.patch.object(paired, "session", build), mock.patch.object(paired, "isolated", check):
            result = paired.trial(cell, {"claude": "fake"})
        self.assertEqual((result["outcome"], result["evaluated"]), ("completed", len(paired.hidden("labels"))))

    def test_flow_timeout_does_not_count_hidden_failures(self):
        cell = next(t for t in paired.matrix() if t["condition"] == "flow")

        def timeout(argv, repo, env, prompt, seconds):
            self.assertEqual(argv, ["fake-flow", "run", "--plan", "plans/sample", "--launcher", cell["engine"],
                                    "--approve", "d" * 64])
            self.assertEqual({k: json.loads(env["SKYWRIGHTS_INTERNAL"])[k] for k in ("lanes", "scouts")}, {"lanes": "1", "scouts": "off"})
            self.assertIsNone(prompt)
            self.assertGreater(seconds, 0)
            raise subprocess.TimeoutExpired(argv, seconds)

        with mock.patch.object(paired, "install"), mock.patch.object(paired, "approval", return_value="d" * 64), \
                mock.patch.object(paired, "session", timeout):
            trial = paired.trial(cell, {"skywrights": "fake-flow", cell["engine"]: "fake"})
        self.assertEqual((trial["outcome"], trial["evaluated"], trial["failed"]), ("timeout", 0, 0))

    def test_the_flow_condition_approves_the_digest_its_dry_run_printed(self):
        argv = ["fake-flow", "run", "--plan", "plans/sample", "--launcher", "claude"]
        digest = "a" * 64
        done = subprocess.CompletedProcess(argv, 0, json.dumps({"approval_digest": digest, "status": "preview"}), "")
        with mock.patch.object(subprocess, "run", return_value=done) as run:
            self.assertEqual(paired.approval(argv, Path("repo"), {}), digest)
        self.assertEqual(run.call_args.args[0], argv + ["--dry-run"])
        for printed in ("{}", json.dumps({"approval_digest": ""}), "not json"):
            with mock.patch.object(subprocess, "run", return_value=subprocess.CompletedProcess(argv, 0, printed, "")):
                with self.assertRaises(ValueError):
                    paired.approval(argv, Path("repo"), {})

    def test_flow_handoff_and_missing_review_are_distinct_from_hidden_failures(self):
        cell = next(t for t in paired.matrix() if t["condition"] == "flow")
        with mock.patch.object(paired, "install"), mock.patch.object(paired, "approval", return_value="d" * 64), \
                mock.patch.object(paired, "session", return_value=10):
            trial = paired.trial(cell, {"skywrights": "fake-flow", cell["engine"]: "fake"})
        self.assertEqual((trial["outcome"], trial["interventions"], trial["failed"]), ("ask-user", 1, 0))
        paired.validate(trial, cell)
        call = provider.receipt("claude", "builder", "{}", "", 0)
        self.assertEqual(paired.outcome(cell, 0, [call]), "incomplete")
        self.assertEqual(paired.outcome(cell, 16, []), "launcher")
        failed = provider.receipt("codex", "builder", "", "permission denied", 1)
        self.assertEqual(paired.outcome(cell, 12, [failed]), "permission")

    def measurements(self):
        data = {"version": "0.65.0", "tools": {"claude": "2.1.0", "codex": "0.99.0"}, "trials": paired.matrix()}
        for trial in data["trials"]:
            roles = ("direct",) if trial["condition"] == "direct" else ("builder", "reviewer")
            calls = [dict(role=role, outcome="ok", tokens=21, model="default", denials=0) for role in roles]
            trial.update(outcome="completed", calls=calls, wall_seconds=1.23, interventions=0,
                         failed=0, evaluated=len(paired.hidden(trial["task"])))
        data["trials"][0]["calls"][0]["tokens"] = None
        return data

    def test_post_build_results_require_successful_roles_in_order(self):
        direct, flow = paired.matrix()[:2]
        builder, reviewer = self.measurements()["trials"][1]["calls"]
        for state in ("completed", "public-failed", "check-error"):
            for cell, calls in ((direct, []), (flow, [reviewer, builder]), (flow, [dict(reviewer, outcome="timeout"), builder]),
                                (flow, [dict(builder, outcome="timeout"), reviewer]), (flow, [builder, reviewer, builder]),
                                (flow, [builder, dict(reviewer, outcome="error")])):
                trial = dict(cell, calls=calls, outcome=state, wall_seconds=1, interventions=0, failed=0,
                             evaluated=6 if state == "completed" else 0)
                with self.subTest(state=state, calls=calls), self.assertRaises(ValueError):
                    paired.validate(trial, cell)

    def test_timeout_placeholders_cannot_contribute_usage_denials_or_models(self):
        for index in (0, 1):
            data = self.measurements()
            trial = data["trials"][index]
            trial.update(outcome="timeout", wall_seconds=900, evaluated=0)
            call = trial["calls"][-1]
            call.update(outcome="timeout", tokens=None)
            expected = "0/1 | unknown" if index == 0 else "1/2 | 21 (partial)"
            self.assertIn(expected, paired.table(data).splitlines()[index + 2])
            for bad in ({"tokens": 987}, {"tokens": 0}, {"denials": 5}, {"model": "claude-sonnet-4-6"}):
                with self.subTest(index=index, bad=bad), mock.patch.dict(call, bad), self.assertRaises(ValueError):
                    paired.table(data)

    def test_report_outcomes_respect_permission_failures_and_drive_exit_codes(self):
        for index in (0, 1):
            data = self.measurements()
            trial = data["trials"][index]
            call = trial["calls"][-1]
            call.update(outcome="permission", denials=1)
            trial.update(outcome="permission", evaluated=0)
            self.assertIn("| permission |", paired.table(data).splitlines()[index + 2])
            for state in ("launcher", "stop", "limit", "replan", "handoff", "other"):
                with self.subTest(index=index, state=state), mock.patch.dict(trial, outcome=state), self.assertRaises(ValueError):
                    paired.table(data)
            call["outcome"] = "error"
            with self.assertRaises(ValueError):
                paired.table(data)
            call["outcome"] = "ok"
            self.assertIn("| permission |", paired.table(data).splitlines()[index + 2])

    def test_successful_builder_with_denials_needs_a_review_for_a_deliverable_failure(self):
        data = self.measurements()
        trial = data["trials"][1]
        builder, reviewer = trial["calls"]
        builder["denials"] = 1
        trial.update(calls=[builder], outcome="stop", evaluated=0)
        self.assertIn("| stop |", paired.table(data).splitlines()[3])
        trial["outcome"] = "permission"
        with self.assertRaises(ValueError):
            paired.table(data)
        trial["calls"].append(reviewer)
        self.assertIn("| permission |", paired.table(data).splitlines()[3])

    def test_known_models_must_match_within_and_across_conditions(self):
        for index, model in ((1, "claude-opus-4-6"), (1, "claude-sonnet-4-5"), (5, "claude-sonnet-4-5"), (3, "gpt-5.4")):
            data = self.measurements()
            data["trials"][1]["calls"][0]["model"] = "claude-sonnet-4-6"
            data["trials"][2]["calls"][0]["model"] = "gpt-5.3"
            data["trials"][index]["calls"][-1]["model"] = model
            with self.subTest(model=model), self.assertRaises(ValueError):
                paired.table(data)

    def test_same_count_different_scoring_answers_invalidates_report(self):
        data = self.measurements()
        cases = paired.hidden("labels")
        cases[0][1] = ["changed"]
        with mock.patch.object(paired, "hidden", return_value=cases), self.assertRaises(ValueError):
            paired.table(data)

    def test_duplicate_json_fields_and_invisible_tables_are_rejected(self):
        data = self.measurements()
        table = paired.table(data)
        recorded, report = self.tmp / "data.json", self.tmp / "report.md"
        report.write_text(table)
        raw = json.dumps(data)
        for bad in ('{"trials":[],' + raw[1:], raw.replace('"tokens":', '"tokens":10,"tokens":', 1)):
            recorded.write_text(bad)
            with self.subTest(bad=bad[:20]), self.assertRaises(ValueError):
                paired.check(recorded, report)
        recorded.write_text(raw)
        for start, end in (("<!--", "-->"), ("~~~text", "~~~"), ("```", "```"), ("<pre>", "</pre>")):
            report.write_text(start + "\n\n" + table + "\n\n" + end)
            with self.subTest(start=start), self.assertRaises(ValueError):
                paired.check(recorded, report)

    def test_report_requires_eight_valid_cells_and_exact_aggregates(self):
        data = self.measurements()
        table = paired.table(data)
        self.assertIn("partial", table)
        self.assertIn("84", table)
        self.assertIn("2.46", table)
        recorded = self.tmp / "data.json"
        report = self.tmp / "doc.md"
        recorded.write_text(json.dumps(data))
        report.write_text("# Measurements\n\n" + table + "\n")
        paired.check(recorded, report)
        report.write_text(table.replace("2.46", "2.45"))
        with self.assertRaises(ValueError):
            paired.check(recorded, report)
        for bad in ({"wall_seconds": float("nan")}, {"wall_seconds": -1}, {"interventions": True},
                    {"evaluated": 0}, {"failed": 99}, {"outcome": "mystery"}, {"calls": []},
                    {"fixture_digest": "old"}, {"prompt": "secret"}):
            broken = copy.deepcopy(data)
            broken["trials"][1].update(bad)
            with self.assertRaises(ValueError, msg=bad):
                paired.table(broken)
        data["trials"][0] = data["trials"][1]
        with self.assertRaises(ValueError):
            paired.table(data)
        data["trials"].pop()
        with self.assertRaises(ValueError):
            paired.table(data)


if __name__ == "__main__":
    unittest.main()


class StructuredClaude(unittest.TestCase):
    def setUp(self):
        self.row = dict(status="done", ask="", body="Findings", evidence="test passed",
                        engineering=[], verdict="PLAN-REVIEW: PASS")

    def test_planner_preserves_intro_and_requires_one_terminal_object(self):
        from skywrights.commands import structured
        data = dict(self.row, verdict="PLAN: READY")
        block = "```json\n" + json.dumps(data) + "\n```"
        intro = "The draft is written. Both checks pass.\n\n"

        def decode(text, role="feature-planner"):
            raw = json.dumps(dict(type="result", subtype="success", result=text, is_error=False))
            return structured.decode(role, raw)

        with mock.patch.object(structured, "capture") as capture:
            self.assertEqual(decode(intro + block), intro + structured.render(data, "planner"))
            self.assertEqual(capture.call_args.args[-1], "planner_introduction")
            for prefix in ("PLAN: REVISE", "STATUS: blocked", "The draft failed.", "ASK: tester",
                           "X" * 601, "{}", block, "ENGINEERING: {}", "Is it ready?"):
                with self.subTest(prefix=prefix), self.assertRaises(ValueError):
                    decode(prefix + "\n" + block)
            for bad in (block + "\nExtra", block.replace("done", "unknown"),
                        block.replace("{", '{"body": "other",'), block.replace("Findings", "PLAN: REVISE")):
                with self.assertRaises(ValueError):
                    decode(intro + bad)
            with self.assertRaises(ValueError):
                decode(intro + block, "plan-reviewer")

    def test_round_trip_named_roles(self):
        from skywrights.conductor import contract
        from skywrights.commands import structured
        for agent, verdict in [("plan-reviewer", "PLAN-REVIEW: PASS"), ("ticket-builder", ""),
                               ("ticket-reviewer", "REVIEW: PASS"), ("feature-planner", "PLAN: READY")]:
            with mock.patch.dict(os.environ, helpers.pack(claude_structured="1")):
                cli = launch.get("claude")
                args = cli.command(agent, PROMPT, ROOT, None)
            self.assertIn("--json-schema", args)
            data = dict(self.row, verdict=verdict)
            for envelope in (dict(structured_output=data), dict(type="result", subtype="success", result=json.dumps(data))):
                done = subprocess.CompletedProcess(args, 0, json.dumps(dict(envelope, is_error=False)))
                self.assertEqual(contract.parse(cli.reply(done, None), structured.ROLES[agent]).status, "done")

    def test_reject_contradictions_and_keep_private_diagnostics(self):
        from skywrights.commands import structured
        with tempfile.TemporaryDirectory() as directory, mock.patch.dict(os.environ, helpers.pack(private_diagnostics=directory)):
            for override in [dict(verdict="PLAN-REVIEW: FAIL"), dict(body="STATUS: done"),
                             dict(evidence="bad\nline"), dict(engineering=[dict(action="block")]),
                             dict(ask="user"), dict(status="blocked", verdict=""), dict(extra="bad")]:
                raw = json.dumps(dict(structured_output=dict(self.row, **override), is_error=False))
                with self.assertRaises(ValueError):
                    structured.decode("plan-reviewer", raw)
            files = list(Path(directory).glob("response-*.json"))
            self.assertEqual(len(files), 7)
            self.assertIn(raw, [json.loads(path.read_text())["response"] for path in files])
            self.assertNotIn("private_diagnostics", launch._environment())

    def test_correct_one_exact_terminal_echo_without_another_call(self):
        from skywrights.commands import structured
        cli = launch.get("claude")
        for agent, verdict, status, ask in [
                ("feature-planner", "PLAN: READY", "done", ""),
                ("plan-reviewer", "PLAN-REVIEW: PASS", "done", ""),
                ("ticket-reviewer", "REVIEW: FAIL", "fail", ""),
                ("ticket-reviewer", "REVIEW: ASK po", "ask", "po")]:
            with mock.patch.dict(os.environ, helpers.pack(claude_structured="1")):
                args = cli.command(agent, PROMPT, ROOT, None)
            expected = dict(self.row, verdict=verdict, status=status, ask=ask)
            data = dict(expected, body="Findings\r\n" + verdict + "\r\n")
            for envelope in (dict(structured_output=data), dict(type="result", subtype="success", result=json.dumps(data))):
                raw = json.dumps(dict(envelope, is_error=False))
                done = subprocess.CompletedProcess(args, 0, raw)
                with self.subTest(agent=agent, verdict=verdict), mock.patch.object(structured, "capture") as capture, \
                        mock.patch("subprocess.Popen") as launch_process:
                    self.assertEqual(cli.reply(done, None), structured.render(expected, structured.ROLES[agent]))
                    capture.assert_called_once_with(agent, raw, "corrected_duplicate_verdict")
                    launch_process.assert_not_called()

    def test_echo_correction_never_retries_or_weakens_validation(self):
        from skywrights.commands import structured
        echo = "Findings\nPLAN-REVIEW: PASS"
        for change in [dict(body="PLAN-REVIEW: FAIL"), dict(body=echo + "\nPLAN-REVIEW: PASS"),
                       dict(body=echo + "\nmore"), dict(body=echo + " "), dict(body="STATUS: done\n" + echo),
                       dict(body="ENGINEERING: {}\n" + echo), dict(status="fail"), dict(evidence=""),
                       dict(ask="po"), dict(extra="bad"), dict(engineering=[dict(action="block")])]:
            row = dict(self.row, body=echo)
            row.update(change)
            raw = json.dumps(dict(is_error=False, structured_output=row))
            with self.subTest(change=change), mock.patch.object(structured, "capture") as capture:
                with self.assertRaises(ValueError):
                    structured.decode("plan-reviewer", raw)
                capture.assert_called_once()
                self.assertFalse(capture.call_args.args[2].startswith("corrected_"))

    def test_empty_question_only_without_consult_and_preserve_raw_diagnostics(self):
        from skywrights.commands import structured
        facts = dict(route="quick", scope=["x"], risk="low", reason="one edit")
        with tempfile.TemporaryDirectory() as directory, mock.patch.dict(os.environ, helpers.pack(private_diagnostics=directory)):
            raw = json.dumps(dict(is_error=False, structured_output=dict(facts, question="")))
            self.assertEqual(json.loads(structured.decode("flow-scout", raw)), facts)
            saved, = Path(directory).glob("response-*.json")
            self.assertEqual(json.loads(saved.read_text()), dict(role="flow-scout", response=raw,
                                                                 reason="corrected_empty_question"))
            for change in [dict(question="", consult="po"), dict(question="", consult=""), dict(question=" "),
                           dict(question="why"), dict(question=False), dict(question="", risk="invalid")]:
                raw = json.dumps(dict(is_error=False, structured_output=dict(facts, **change)))
                with self.subTest(change=change), self.assertRaises(ValueError):
                    structured.decode("flow-scout", raw)

    def test_negative_review_and_stop_are_preserved(self):
        from skywrights.commands import structured
        from skywrights.conductor.policy import engineering
        negative = dict(self.row, status="fail", verdict="PLAN-REVIEW: FAIL")
        self.assertTrue(structured.render(negative, "plan-reviewer").endswith("PLAN-REVIEW: FAIL"))
        decision = dict(action="block", summary="Missing", reason="No tools", evidence="exit 127")
        blocked = dict(self.row, status="blocked", verdict="", engineering=[decision])
        self.assertEqual(engineering.reports(structured.render(blocked, "planner"), "planner")[0]["action"], "block")
        with self.assertRaises(ValueError):
            structured.payload('{"is_error":false,"structured_output":{},"structured_output":{}}')

    def test_routing_only_for_the_assessment(self):
        from skywrights.commands import routing, structured
        with mock.patch.dict(os.environ, helpers.pack(claude_structured="1")):
            cli = launch.get("claude")
            args = cli.command("flow-scout", PROMPT, ROOT, None, role_prompt=routing.ASSESS)
            self.assertIn("--json-schema", args)
            self.assertNotIn("--json-schema", cli.command("flow-scout", PROMPT, ROOT, None))
        facts = dict(route="feature", scope=["a.py"], risk="normal", reason="Features")
        body = chr(96)*3+"json\n"+json.dumps(dict(facts, question=None))+"\n"+chr(96)*3
        raw = json.dumps(dict(type="result", subtype="success", is_error=False, result=body))
        self.assertEqual(routing.assessment(structured.decode("flow-scout", raw)), facts)
        for update in [dict(consult=["po"], question="why"), dict(consult="po"), dict(scope="x"),
                       dict(route="auto"), dict(risk="medium"), dict(question="why"), dict(extra=3)]:
            with self.assertRaises(ValueError):
                structured.assessment(dict(facts, **update))

    def test_named_agent_returns_original_role_contract(self):
        from skywrights.commands import structured
        from skywrights.conductor.policy import engineering
        decision = dict(action="inform", summary="One lane", reason="Shared files")
        body = "Findings\nENGINEERING: " + json.dumps(decision)
        for agent, role, status, verdict in [
                ("feature-planner", "planner", "done", "PLAN: READY"),
                ("plan-reviewer", "plan-reviewer", "fail", "PLAN-REVIEW: FAIL"),
                ("ticket-builder", "builder", "done", ""),
                ("ticket-reviewer", "reviewer", "fail", "REVIEW: FAIL")]:
            text = (body + "\nSTATUS: " + status + "\nEVIDENCE: inspected\n" + verdict).strip()
            raw = json.dumps(dict(type="result", subtype="success", is_error=False, result=text))
            self.assertEqual(structured.decode(agent, raw), text)
            self.assertEqual(engineering.reports(text, role)[0]["summary"], "One lane")

    def test_interleaved_decisions_preserve_findings_order_and_negative_verdict(self):
        from skywrights.commands import structured
        from skywrights.conductor import contract
        from skywrights.conductor.policy import engineering
        records = ["ENGINEERING: " + json.dumps(dict(action="inform", summary=key, reason="Observed"))
                   for key in ("first", "second", "third")]
        for agent, status, verdict in (("plan-reviewer", "fail", "PLAN-REVIEW: FAIL"),
                                       ("ticket-reviewer", "fail", "REVIEW: FAIL"),
                                       ("feature-planner", "done", "PLAN: READY"),
                                       ("ticket-builder", "done", "")):
            body = "\n".join(["Overview", *records[:2], "Finding A", "Finding B", records[2],
                              "STATUS: " + status, "EVIDENCE: verified", verdict])
            raw = json.dumps(dict(type="result", subtype="success", is_error=False, result=body))
            with self.subTest(agent=agent), mock.patch.object(structured, "capture") as saved:
                output = structured.decode(agent, raw)
                saved.assert_called_once_with(agent, raw, "interleaved_engineering")
                role = structured.ROLES[agent]
                self.assertEqual(contract.parse(output, role), contract.parse(body, role))
                self.assertEqual(engineering.reports(output, role), engineering.reports(body, role))
                self.assertTrue(output.startswith("Overview\nFinding A\nFinding B\n"))
                self.assertEqual(output.count("ENGINEERING: "), 3)

    def test_interleaved_records_cannot_hide_controls_or_reassign_a_decision(self):
        from skywrights.commands import structured
        row = 'ENGINEERING: {"action":"inform","summary":"first","reason":"checked"}'
        end = "STATUS: fail\nEVIDENCE: checked\nPLAN-REVIEW: FAIL"
        for prefix in ("~~~\n" + row + "\n~~~", " " + row, row + "\n" + row, row + "\nSTATUS: done",
                       row + "\nPLAN-REVIEW: PASS", row + "\nASK: user", row + "\nEVIDENCE: other",
                       row.replace("inform", "block"), row.replace("inform", "ask"),
                       row.replace('"action":', '"action":"ask","action":'), "ENGINEERING: broken"):
            body = "Review\n" + prefix + "\nFinding\n" + end
            with self.subTest(prefix=prefix), self.assertRaises(ValueError):
                structured.decode("plan-reviewer", json.dumps(dict(
                    type="result", subtype="success", is_error=False, result=body)))
        for body in (end + "\n" + row, end.replace("EVIDENCE", row + "\nEVIDENCE")):
            with self.assertRaises(ValueError):
                structured.decode("plan-reviewer", json.dumps(dict(
                    type="result", subtype="success", is_error=False, result=body)))

    def test_no_downgrade_or_ambiguous_text_footer(self):
        from skywrights.commands import structured
        text = "Report\nSTATUS: done\nEVIDENCE: inspected\nPLAN: READY"
        for body in ["PLAN: READY", "prose", text + "\nmore", text + "\nPLAN: READY",
                     "STATUS: fail\n" + text, text.replace("done", "fail"), "{broken\n" + text,
                     "ENGINEERING: {}\n" + text, text.replace("EVIDENCE: inspected", "")]:
            with self.subTest(body=body), self.assertRaises(ValueError):
                structured.decode("feature-planner", json.dumps(dict(
                    type="result", subtype="success", is_error=False, result=body)))
        for extra in [dict(structured_output=None), dict(is_error=True), dict(subtype="error")]:
            envelope = dict(type="result", subtype="success", is_error=False, result=text)
            envelope.update(extra)
            with self.assertRaises(ValueError):
                structured.decode("feature-planner", json.dumps(envelope))


    def test_preserve_complete_inform_explanation_with_short_notice(self):
        from skywrights.commands import structured
        from skywrights.conductor.policy import engineering
        first = "This change uses an existing hook."
        long = first + " " + "a" * (443 - len(first) - 1)
        row = dict(action="inform", summary="Reuse", reason=long)
        data = dict(self.row, engineering=[row])
        raw = json.dumps(dict(is_error=False, structured_output=data))
        with mock.patch.object(structured, "capture") as capture:
            text = structured.decode("plan-reviewer", raw)
            capture.assert_called_once_with("plan-reviewer", raw, "corrected_inform_reason")
        self.assertIn(long, text)
        self.assertTrue(text.endswith("PLAN-REVIEW: PASS"))
        notice, = engineering.reports(text, "plan-reviewer")
        self.assertEqual(notice["action"], "inform")
        self.assertTrue(notice["reason"].startswith(first))
        self.assertLessEqual(len(notice["reason"]), 400)
        self.assertEqual(data["engineering"][0]["reason"], long)
        for other in [dict(row, reason="x" * 401), dict(row, reason=long + "\n"),
                      dict(row, action="block", evidence="stop"), dict(row, action="defer", kind="debt"),
                      dict(row, reason=long * 10)]:
            self.assertIsNone(structured.correct_format(dict(data, engineering=[other]), "plan-reviewer")[1])
        for invalid in [dict(data, engineering=[row, row]), dict(data, body="PLAN-REVIEW: PASS"),
                        dict(data, status="fail")]:
            with self.assertRaises(ValueError):
                structured.decode("plan-reviewer", json.dumps(dict(is_error=False, structured_output=invalid)))
