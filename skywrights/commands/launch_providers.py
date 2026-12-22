"""The Claude Code and Codex launchers: each starts a role as a headless agent through its own CLI.

launch.get loads this module when one of them is asked for, so an install without it can still run
`subagent` and `fake:<script>`.
"""

import json
import subprocess
from pathlib import Path

from skywrights.commands import structured
from skywrights.commands.launch import WRITE_TOOLS, Launcher, limit_text, permissions
from skywrights.infra.usage import counts as usage_counts


class Claude(Launcher):
    name = "claude"

    def command(self, agent, prompt, repo, reply_file, *, role_prompt=None):
        role = self.role(agent, repo)
        choice = self.choice(agent)
        model = choice.model
        definition = {"description": role["description"], "tools": role["tools"],
                      "prompt": role["body"] if role_prompt is None else role_prompt}
        own = model or (role["model"] if role["model"] not in (None, "", "inherit") else None)
        if own:
            definition["model"] = own
        if role["hook"]:
            definition["hooks"] = {"PreToolUse": [{"matcher": "Bash",
                                                   "hooks": [{"type": "command", "command": role["hook"]}]}]}
        allowed, denied = permissions(role, repo, self.checks)
        argv = ["claude", "-p", "--agents", json.dumps({agent: definition}), "--agent", agent,
                "--output-format", "json", "--allowedTools", ",".join(allowed)]
        if denied:
            argv += ["--disallowedTools", ",".join(denied)]
        argv += ["--permission-prompts", "none"]
        if model:
            argv += ["--model", model]
        if choice.effort:
            argv += ["--effort", choice.effort]
        structured.configure(agent, definition, argv)
        return argv

    def reply(self, done, reply_file):
        args = getattr(done, "args", None) or []
        if isinstance(args, (tuple, list)) and "--json-schema" in args and "--agent" in args:
            agent = args[args.index("--agent")+1]
            if agent in structured.ROLES or agent == "flow-scout":
                return structured.decode(agent, done.stdout)
        try:
            data = json.loads(done.stdout)
        except ValueError:
            return done.stdout
        if isinstance(data, dict) and isinstance(data.get("result"), str):
            return data["result"]
        return done.stdout

    def usage(self, done):
        """`claude -p --output-format json` ends with one result object that holds `usage` and `modelUsage`."""
        try:
            data = json.loads(done.stdout)
        except ValueError:
            return None
        if not isinstance(data, dict) or not isinstance(data.get("usage"), dict):
            return None
        models = data.get("modelUsage")
        model = ",".join(sorted(models)) if isinstance(models, dict) and models else ""
        return model, usage_counts(data["usage"])

    def limit(self, done):
        """claude -p --output-format json reports an API error as a result with is_error true (and, in some
        versions, exit 0); a failed exit with no JSON is read as text."""
        try:
            data = json.loads(done.stdout)
        except ValueError:
            data = None
        if isinstance(data, dict):
            failed = data.get("is_error") is True or done.returncode != 0
            status = data.get("api_error_status")
            text = "%s\n%s" % (data.get("result") if isinstance(data.get("result"), str) else "", done.stderr or "")
            if failed and status == 429:
                return limit_text(text) or ((" ".join(text.split())[:300] or "rate limited (429)"), None)
            return limit_text(text) if failed else None
        return Launcher.limit(self, done)


class Codex(Launcher):
    name = "codex"

    def usage(self, done):
        counts, model = {}, ""
        for line in done.stdout.splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if not isinstance(event, dict):
                continue
            if event.get("type") in ("thread.started", "turn.started", "turn.completed"):
                if isinstance(event.get("model"), str):
                    model = event["model"]
                if event["type"] == "turn.completed" and isinstance(event.get("usage"), dict):
                    for key, count in usage_counts(event["usage"]).items():
                        counts[key] = counts.get(key, 0) + count
        return (model, counts) if counts or model else None

    def _git_dir(self, repo):
        done = subprocess.run(["git", "rev-parse", "--git-common-dir"], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, cwd=str(repo), universal_newlines=True, encoding="utf-8")
        if done.returncode != 0 or not done.stdout.strip():
            raise OSError("cannot find the git folder of %s: %s" % (repo, done.stderr.strip()))
        return str((Path(repo) / done.stdout.strip()).resolve())

    def command(self, agent, prompt, repo, reply_file, *, role_prompt=None):
        role = self.role(agent, repo)
        argv = ["codex", "exec", "-"]
        choice = self.choice(agent)
        model = choice.model
        if model:
            argv += ["-m", model]
        if choice.effort:
            argv += ["-c", 'model_reasoning_effort="%s"' % choice.effort]
        argv += ["--json", "--ephemeral"]
        argv += ["-o", str(reply_file)]
        if any(tool in role["tools"] for tool in WRITE_TOOLS):
            return argv + ["--sandbox", "workspace-write", "--add-dir", self._git_dir(repo)]
        return argv + ["--sandbox", "read-only"]

    def run(self, agent, prompt, repo, reply_file):
        argv = self.command(agent, prompt, repo, reply_file)
        reply_file = Path(reply_file)
        reply_file.parent.mkdir(parents=True, exist_ok=True)
        if reply_file.exists():
            reply_file.unlink()
        done = self._start(argv, prompt, repo)
        done.check_returncode()
        return self.reply(done, reply_file)

    def reply(self, done, reply_file):
        path = Path(reply_file)
        return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
