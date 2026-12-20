"""Start one role as a fresh headless agent and give back its reply: Claude Code, Codex, or a fake script.

A launcher reads the role's tools, hooks and body from the role file the conductor itself uses, and its model
comes from the resolved model policy. It runs nothing of the conductor.
"""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from feature_flow.commands import doctor, model_policy, structured
from feature_flow.conductor import prompts
from feature_flow.infra.usage import counts as usage_counts

SESSION_VARIABLES = ("FLOW_SESSION", "FLOW_TRUST")
WRITE_TOOLS = ("Edit", "Write")
# A launched agent that stopped on a usage or rate limit, as Claude Code and Codex word it (code.claude.com/docs/en/
# errors). Read only from a run that failed, so a builder whose reply talks about rate limits is never taken for one.
LIMIT = re.compile(r"you'?ve hit your [\w' -]*limit|usage limit|rate[ _-]?limit|request rejected \(429\)|"
                   r"server is temporarily limiting requests|\b429\b|too many requests", re.I)
RESETS = re.compile(r"\b(?:resets?|try again)(?: at| in)?\s+([^\n\u00b7|]+)", re.I)
OLD_RESET = re.compile(r"usage limit reached\|(\d{9,12})", re.I)  # older Claude Code: `...|<epoch seconds>`
_HOOK = re.compile(r"\n          command: \|-\n            python3 -I -c '\n(.*?)\n            '\n", re.S)


def models(launcher, environ):
    """Compatibility view for callers using the original role-to-model table."""
    router = model_policy.Router(launcher, environ)
    return {role: pick.model for role, pick in router.choices.items() if pick.model}


def role_file(scripts, agent, top="."):
    """The role file's name, description, tools, model, body and PreToolUse hook command (None without one)."""
    path = prompts.find_file(scripts, "agents", agent + ".md", top)
    text = path.read_text(encoding="utf-8")
    front, _, body = text.partition("\n---\n")
    if not front.startswith("---\n"):
        raise ValueError("%s has no front matter" % path)
    role = {"name": agent, "description": "", "tools": [], "model": None, "body": body.lstrip("\n"), "hook": None}
    key = None
    for line in front.split("\n")[1:]:
        match = re.match(r"^(\w+):\s*(.*)$", line)
        if match:
            key = match.group(1)
            if key in ("name", "description", "model"):
                role[key] = match.group(2).strip()
        elif key == "tools" and line.startswith("- "):
            role["tools"].append(line[2:].strip())
    found = _HOOK.search(front + "\n")
    if found:
        code = "\n".join(line[12:] for line in found.group(1).split("\n"))
        role["hook"] = "python3 -I -c '\n%s\n'" % code
    return role


def _environment():
    return {k: v for k, v in os.environ.items() if k not in SESSION_VARIABLES and k != "FLOW_PRIVATE_DIAGNOSTICS"}


def limit_text(text):
    """(the limit message, its reset time or None) when text says a usage or rate limit stopped the agent, else None."""
    if not text or not LIMIT.search(text):
        return None
    line = next((part.strip() for part in text.splitlines() if LIMIT.search(part)), text.strip())
    old = OLD_RESET.search(text)
    if old:
        from datetime import datetime, timezone

        reset = datetime.fromtimestamp(int(old.group(1)), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return line.split("|")[0].strip(), reset
    found = RESETS.search(line) or RESETS.search(text)
    reset = found.group(1).strip().rstrip(".") if found else None
    return " ".join(line.split())[:300], reset


def resolved(argv):
    """argv with its program found on PATH: Windows starts claude.cmd or codex.cmd only by its full path."""
    found = shutil.which(argv[0])
    return [found or argv[0]] + list(argv[1:])


def failed(launcher, done):
    if done.returncode:
        return True
    if launcher.name == "claude":
        try:
            data = json.loads(done.stdout)
        except ValueError:
            return False
        return isinstance(data, dict) and data.get("is_error") is True
    return False


class Launcher:
    name = ""

    def role(self, agent, repo):
        return role_file(doctor.scripts_folder(Path(repo)), agent, repo)

    router = None

    def choice(self, agent):
        return (self.router or model_policy.Router(self.name, os.environ)).choice(agent)

    def model(self, agent):
        return self.choice(agent).model or None

    def command(self, agent, prompt, repo, reply_file, *, role_prompt=None):
        raise NotImplementedError

    def _start(self, argv, prompt, repo):
        return subprocess.run(resolved(argv), input=prompt, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(repo),
                              env=_environment(), universal_newlines=True, encoding="utf-8")

    def run(self, agent, prompt, repo, reply_file):
        argv = self.command(agent, prompt, repo, reply_file)
        done = self._start(argv, prompt, repo)
        if failed(self, done):
            raise ValueError("%s launcher failed (exit %s)" % (self.name, done.returncode))
        return self.reply(done, reply_file)

    def reply(self, done, reply_file):
        return done.stdout

    def usage(self, done):
        """(model, counts) of the tokens the agent used, from its output; None when the launcher cannot tell."""
        return None

    def limit(self, done):
        """(message, reset or None) when the agent stopped on a usage or rate limit, else None. Only a run that
        failed is read: a non-zero exit."""
        if done.returncode == 0:
            return None
        return limit_text("%s\n%s" % (done.stdout or "", done.stderr or ""))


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
        argv = ["claude", "-p", "--agents", json.dumps({agent: definition}), "--agent", agent,
                "--output-format", "json", "--allowedTools", ",".join(role["tools"]),
                "--permission-prompts", "none"]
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
        argv.append("--json")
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


class Subagent(Launcher):
    """Starts nothing: drive hands each agent step back to the orchestrator (drive_spawn.py), so run is never called."""

    name = "subagent"


class Fake(Launcher):
    name = "fake"

    def __init__(self, script):
        self.script = script

    def command(self, agent, prompt, repo, reply_file, *, role_prompt=None):
        return [sys.executable, self.script, agent, self.model(agent) or "default"]


def get(name):
    """The launcher for `claude`, `codex`, `subagent` or `fake:<script>`; anything else raises ValueError."""
    if name == "claude":
        return Claude()
    if name == "codex":
        return Codex()
    if name == "subagent":
        return Subagent()
    if name.startswith("fake:") and name[5:]:
        return Fake(name[5:])
    raise ValueError("unknown launcher %r: use claude, codex, subagent or fake:<script>" % name)
