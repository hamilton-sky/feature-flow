"""Story 3: the launchers' commands, models and environments, read through feature_flow.commands.launch."""

import contextlib
import importlib
import json
import os
import re
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fixture import Fixture

PROMPT = "Read /x/prompt-f-1.md in full (its sha256 is %s) and follow it as your whole prompt." % ("a" * 64)


def values_after(argv, flag):
    """What follows `flag` up to the next `--option`: one value, or several."""
    at = argv.index(flag)
    found = []
    for item in argv[at + 1:]:
        if item.startswith("--"):
            break
        found.append(item)
    return found


class Launchers(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture(self)
        self.repo = self.fx.repo.dir
        self.reply = self.repo / ".feature-flow" / "state" / "reply.txt"

    def launch(self):
        try:
            return importlib.import_module("feature_flow.commands.launch")
        except ImportError as problem:
            self.fail("feature_flow.commands.launch is missing: %s" % problem)

    @contextlib.contextmanager
    def inside(self, **env):
        """From the fixture repo, with FLOW_MODELS (and others) as given and none of the session's."""
        clean = {k: v for k, v in os.environ.items() if not k.startswith("FLOW_")}
        clean.update(env)
        with mock.patch.dict(os.environ, clean, clear=True):
            old = os.getcwd()
            os.chdir(str(self.repo))
            try:
                yield
            finally:
                os.chdir(old)

    def argv(self, launcher, agent, **env):
        launch = self.launch()
        with self.inside(**env):
            return [str(a) for a in launch.get(launcher).command(agent, PROMPT, self.repo, self.reply)]

    def claude(self, agent, **env):
        return self.argv("claude", agent, **env)

    # - [ ] The Claude Code launcher's command for the builder is `claude -p` with `--agents` (the role defined
    #   from its role file: its prompt, tools, and any hooks), `--agent ticket-builder`, `--model sonnet`,
    #   `--output-format json`, `--allowedTools` with the role file's tools, and `--permission-prompts none`.
    def test_the_claude_command_for_the_builder(self):
        argv = self.claude("ticket-builder")
        self.assertEqual(os.path.basename(argv[0]), "claude", argv[:3])
        self.assertIn("-p", argv)
        agents = json.loads(values_after(argv, "--agents")[0])
        self.assertIn("ticket-builder", agents)
        self.assertIn("You are the builder", json.dumps(agents))  # the role file's prompt
        self.assertEqual(values_after(argv, "--agent"), ["ticket-builder"])
        self.assertEqual(values_after(argv, "--model"), ["sonnet"])
        self.assertEqual(values_after(argv, "--output-format"), ["json"])
        self.assertEqual(values_after(argv, "--permission-prompts"), ["none"])
        allowed = set(re.split(r"[ ,]+", " ".join(values_after(argv, "--allowedTools")).strip()))
        self.assertEqual(allowed, {"Read", "Glob", "Grep", "Edit", "Write", "Bash"})

    def test_the_claude_reply_is_the_results_field_of_the_json_and_no_session_reaches_the_agent(self):
        launch = self.launch()
        bin_dir = Path(tempfile.mkdtemp(prefix="shim-"))
        self.addCleanup(__import__("shutil").rmtree, str(bin_dir), True)
        seen = bin_dir / "seen.json"
        shim = bin_dir / "claude"
        shim.write_text("#!%s\nimport json, os, sys\nopen(%r, 'w').write(json.dumps(sorted(k for k in os.environ if k.startswith('FLOW_'))))\n"
                        "print(json.dumps({'result': 'hello from claude', 'is_error': False}))\n" % (sys.executable, str(seen)),
                        encoding="utf-8")
        shim.chmod(0o755)
        with self.inside(PATH=str(bin_dir) + os.pathsep + os.environ.get("PATH", ""),
                         FLOW_SESSION="secret-token", FLOW_TRUST="0" * 16 + "." + "0" * 16):
            reply = launch.get("claude").run("ticket-builder", PROMPT, self.repo, self.reply)
        self.assertEqual(reply.strip(), "hello from claude")
        self.assertEqual(json.loads(seen.read_text(encoding="utf-8")), [])

    # - [ ] For a read-only role (the reviewer, a consultant, a scout), the `--agents` definition carries the
    #   role file's `PreToolUse` hook.
    def test_a_read_only_role_carries_the_role_files_pretooluse_hook(self):
        for agent in ("ticket-reviewer", "flow-po", "flow-scout"):
            with self.subTest(agent=agent):
                argv = self.claude(agent)
                self.assertEqual(values_after(argv, "--agent"), [agent])
                agents = json.loads(values_after(argv, "--agents")[0])
                self.assertIn("PreToolUse", json.dumps(agents[agent]))
                self.assertIn("matcher", json.dumps(agents[agent]))

    # - [ ] By default the builder, tester and reviewer get `sonnet`, the scouts (`flow-scout`, `flow-web`) get
    #   `haiku`, and the other roles get no `--model` (the role file's own model applies).
    def test_default_models_per_role(self):
        for agent, model in (("ticket-builder", "sonnet"), ("flow-tester", "sonnet"), ("ticket-reviewer", "sonnet"),
                             ("flow-scout", "haiku"), ("flow-web", "haiku")):
            with self.subTest(agent=agent):
                self.assertEqual(values_after(self.claude(agent), "--model"), [model])
        for agent in ("flow-architect", "flow-designer", "flow-po", "flow-advisor"):
            with self.subTest(agent=agent):
                self.assertNotIn("--model", self.claude(agent))

    # - [ ] `FLOW_MODELS="reviewer=opus,scout=default"` changes the reviewer's model and drops the scouts'
    #   `--model`.
    def test_flow_models_changes_the_reviewer_and_drops_the_scouts_model(self):
        env = {"FLOW_MODELS": "reviewer=opus,scout=default"}
        self.assertEqual(values_after(self.claude("ticket-reviewer", **env), "--model"), ["opus"])
        self.assertNotIn("--model", self.claude("flow-scout", **env))
        self.assertEqual(values_after(self.claude("ticket-builder", **env), "--model"), ["sonnet"])

    def test_models_names_a_bad_part_in_a_value_error(self):
        launch = self.launch()
        for bad in ("bogus=opus", "reviewer"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError) as caught:
                    launch.models("claude", {"FLOW_MODELS": bad})
                self.assertIn(bad.split("=")[0], str(caught.exception))
        launch.models("claude", {"FLOW_MODELS": "reviewer=opus,scout=default"})  # a good one does not raise

    # - [ ] The Codex launcher's command is `codex exec` with `--sandbox read-only` for the read-only roles and
    #   `--sandbox workspace-write` with the repository's git folder added for the builder and tester, the
    #   model from the same table when one is set, and `-o <reply file>`.
    def test_the_codex_command_for_the_builder_and_tester(self):
        for agent in ("ticket-builder", "flow-tester"):
            with self.subTest(agent=agent):
                argv = self.argv("codex", agent)
                self.assertEqual(os.path.basename(argv[0]), "codex", argv[:3])
                self.assertEqual(argv[1], "exec")
                self.assertEqual(values_after(argv, "--sandbox"), ["workspace-write"])
                git_dir = [str(self.repo / ".git"), os.path.realpath(str(self.repo / ".git"))]
                self.assertTrue(set(git_dir) & set(values_after(argv, "--add-dir")), argv)
                self.assertEqual(argv[argv.index("-o") + 1], str(self.reply))
                self.assertNotIn("--model", argv)  # Codex's own configured model: none is set in the table

    def test_the_codex_command_for_read_only_roles(self):
        for agent in ("ticket-reviewer", "flow-po", "flow-scout"):
            with self.subTest(agent=agent):
                argv = self.argv("codex", agent)
                self.assertEqual(argv[1], "exec")
                self.assertEqual(values_after(argv, "--sandbox"), ["read-only"])
                self.assertEqual(argv[argv.index("-o") + 1], str(self.reply))
                self.assertNotIn("workspace-write", argv)

    def test_the_codex_reply_is_the_reply_file_and_no_session_reaches_the_agent(self):
        launch = self.launch()
        bin_dir = Path(tempfile.mkdtemp(prefix="shim-"))
        self.addCleanup(__import__("shutil").rmtree, str(bin_dir), True)
        seen = bin_dir / "seen.json"
        shim = bin_dir / "codex"
        shim.write_text("#!%s\nimport json, os, sys\nopen(%r, 'w').write(json.dumps(sorted(k for k in os.environ if k.startswith('FLOW_'))))\n"
                        "open(sys.argv[sys.argv.index('-o') + 1], 'w').write('hello from codex')\n" % (sys.executable, str(seen)),
                        encoding="utf-8")
        shim.chmod(0o755)
        self.reply.parent.mkdir(parents=True, exist_ok=True)
        with self.inside(PATH=str(bin_dir) + os.pathsep + os.environ.get("PATH", ""),
                         FLOW_SESSION="secret-token", FLOW_TRUST="0" * 16 + "." + "0" * 16):
            reply = launch.get("codex").run("ticket-builder", PROMPT, self.repo, self.reply)
        self.assertEqual(reply.strip(), "hello from codex")
        self.assertEqual(json.loads(seen.read_text(encoding="utf-8")), [])

    # `get(name)` returns the launcher for `claude`, `codex` or `fake:<script>`, else raises `ValueError`.
    def test_get_raises_value_error_for_an_unknown_launcher(self):
        launch = self.launch()
        with self.assertRaises(ValueError):
            launch.get("nope")

    def test_a_launcher_that_cannot_start_raises_os_error(self):
        launch = self.launch()
        empty = tempfile.mkdtemp(prefix="nopath-")
        self.addCleanup(__import__("shutil").rmtree, empty, True)
        with self.inside(PATH=empty):
            with self.assertRaises(OSError):
                launch.get("claude").run("ticket-builder", PROMPT, self.repo, self.reply)

    def test_the_fake_launcher_runs_the_script_with_the_agent_name_and_the_prompt_on_stdin(self):
        launch = self.launch()
        script = Path(tempfile.mkdtemp(prefix="fakescript-")) / "echo_agent.py"
        self.addCleanup(__import__("shutil").rmtree, str(script.parent), True)
        script.write_text("import os, sys\nprint('agent=%s model=%s session=%s' % (sys.argv[1], sys.argv[2], "
                          "'FLOW_SESSION' in os.environ))\nprint(sys.stdin.read())\n", encoding="utf-8")
        with self.inside(FLOW_SESSION="secret-token", FLOW_TRUST="x"):
            reply = launch.get("fake:%s" % script).run("ticket-reviewer", PROMPT, self.repo, self.reply)
        self.assertIn("agent=ticket-reviewer", reply)
        self.assertIn("session=False", reply)
        self.assertIn(PROMPT, reply)


if __name__ == "__main__":
    unittest.main()
