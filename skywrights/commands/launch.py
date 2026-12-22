"""Start one role as a fresh headless agent and give back its reply: Claude Code, Codex, or a fake script.

A launcher reads the role's tools, hooks and body from the role file the conductor itself uses, and its model
comes from the resolved model policy. It runs nothing of the conductor.
"""

import hashlib
import os
import re
import subprocess
import sys
from importlib import import_module
from pathlib import Path

from skywrights.commands import drive_session, model_policy
from skywrights.conductor import prompts
from skywrights.infra import envvars, git, paths
from skywrights.infra import proc as proc_tree
from skywrights.infra.runner import failed, resolved
from skywrights.plan import commands as plan_commands
from skywrights.infra.runner import environment as _environment

WRITE_TOOLS = ("Edit", "Write")
# The oldest Claude Code that has every flag the Claude launcher passes to `claude -p`. The flag that sets it is
# `--permission-prompts none` (added in 2.1.259). The Manual default for -p, from 2.1.302, is not relied on: the
# launcher gives --allowedTools and --disallowedTools itself.
CLAUDE_MIN_VERSION = (2, 1, 259)
# A read-only role is one whose role file lists neither of WRITE_TOOLS. Claude Code gets that limit as arguments, not
# from the role file: plugin agent files ignore hooks, so the argv is what holds.
DENIED = ("Write", "Edit", "MultiEdit", "NotebookEdit", "Bash(find * -delete*)", "Bash(find * -exec*)",
          "Bash(find * -execdir*)", "Bash(find * -ok*)", "Bash(find * -fprint*)", "Bash(git diff * --output*)")
READ_COMMANDS = ("git log", "git show", "git diff", "git status", "ls", "cat", "grep", "rg", "find", "head", "tail", "wc")
TESTING_ROLES = ("ticket-reviewer",)  # these also run the project's own checks (commands.md Test: and Quick:)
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


def read_only(role):
    return not any(tool in role["tools"] for tool in WRITE_TOOLS)


def worktree(top):
    """What a read-only role must leave as it found it: HEAD, and the hash of every changed or untracked file except
    the engine's own state and reports folders."""
    top = Path(top)
    files = {}
    for name in git.changes(top):
        if not name.startswith((".skywrights/state/", ".skywrights/reports/")):
            path = top / name
            files[name] = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "-"
    return git.head(top), files


def dirtied(top, before):
    """The paths (and HEAD) a role changed since worktree() returned before; empty when it left everything as it was."""
    head, files = worktree(top)
    found = sorted(name for name in set(files) | set(before[1]) if files.get(name) != before[1].get(name))
    return (["HEAD"] if head != before[0] else []) + found


def read_only_role(agent, top):
    """True when agent's role file lists no write tool; False for a role with no file."""
    try:
        return read_only(role_file(paths.scripts_folder(Path(top)), agent, top))
    except (OSError, ValueError):
        return False


def checks_file(top, feature, environ=None):
    """The commands.md whose Test: and Quick: a run's checks use: the plan's own, else the project's."""
    plans = envvars.get("dir", environ=environ) or "plans"
    return plan_commands.resolve(Path(top).resolve() / plans / feature, top)


def permissions(role, repo, checks=None):
    """(allowed, denied) tool rules for `claude -p`. A role that may write gets its tools as listed and nothing denied;
    a read-only role keeps its file's tools except Bash, which narrows to READ_COMMANDS (and, for a role that runs the
    checks, the Test: and Quick: commands of `checks`, the run's commands.md, else the project's), and may never use
    DENIED."""
    tools = []
    for tool in role["tools"]:  # `Agent(a, b)` becomes `Agent(a)`, `Agent(b)`: the argument is comma separated
        found = re.fullmatch(r"(\w+)\((.*,.*)\)", tool)
        tools += ["%s(%s)" % (found[1], name.strip()) for name in found[2].split(",")] if found else [tool]
    if not read_only(role):
        return tools, []
    allowed = [tool for tool in tools if tool != "Bash"]
    if "Bash" in role["tools"]:
        commands = list(READ_COMMANDS)
        if role["name"] in TESTING_ROLES:
            document = plan_commands.optional(checks or plan_commands.project(repo))
            for key in ("Test", "Quick"):
                command = document.value(key).split("{")[0].strip()
                if command and command not in commands:
                    commands.append(command)
        allowed += ["Bash(%s:*)" % command for command in commands]
    return allowed, list(DENIED)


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


class Launcher:
    name = ""
    checks = None  # the run's commands.md (checks_file), for the reviewer's Test: and Quick: permissions

    def role(self, agent, repo):
        return role_file(paths.scripts_folder(Path(repo)), agent, repo)

    router = None

    def choice(self, agent):
        return (self.router or model_policy.Router(self.name, os.environ)).choice(agent)

    def model(self, agent):
        return self.choice(agent).model or None

    def command(self, agent, prompt, repo, reply_file, *, role_prompt=None):
        raise NotImplementedError

    def _start(self, argv, prompt, repo):
        """Run one agent call, ended with its whole process group when drive_session.agent_timeout runs out. A timeout
        raises subprocess.TimeoutExpired, which run and run --ci report as exit 14 (the time stop)."""
        limit = drive_session.agent_timeout(os.environ, repo)
        proc = subprocess.Popen(resolved(argv), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                cwd=str(repo), env=_environment(), universal_newlines=True, encoding="utf-8",
                                start_new_session=sys.platform != "win32")
        try:
            stdout, stderr = proc.communicate(prompt, timeout=limit)
        except BaseException:
            proc_tree.kill_tree(proc)
            proc.communicate()
            raise
        return subprocess.CompletedProcess(argv, proc.returncode, stdout, stderr)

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


class Subagent(Launcher):
    """Starts nothing: drive hands each agent step back to the orchestrator (drive_spawn.py), so run is never called."""

    name = "subagent"


class Fake(Launcher):
    name = "fake"

    def __init__(self, script):
        self.script = script

    def command(self, agent, prompt, repo, reply_file, *, role_prompt=None):
        return [sys.executable, self.script, agent, self.model(agent) or "default"]


def _providers(name):
    """The module with the Claude Code and Codex launchers, loaded when one is asked for."""
    try:
        launch_providers = import_module("skywrights.commands.launch_providers")
    except ModuleNotFoundError as err:
        if err.name != "skywrights.commands.launch_providers":
            raise
        raise ValueError("the %s launcher needs the full Skywrights install; use subagent or fake:<script>" % name) from err
    return launch_providers


def __getattr__(name):
    if name in ("Claude", "Codex"):
        return getattr(_providers(name.lower()), name)
    raise AttributeError("module %r has no attribute %r" % (__name__, name))


def claude_version():
    """The (major, minor, patch) that `claude --version` prints, or None when there is no claude or it does not say."""
    try:
        done = subprocess.run(resolved(["claude", "--version"]), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              env=_environment(), universal_newlines=True, encoding="utf-8", timeout=15)
    except (OSError, subprocess.SubprocessError):
        return None
    found = re.search(r"(\d+)\.(\d+)\.(\d+)", done.stdout or "") if done.returncode == 0 else None
    return tuple(int(part) for part in found.groups()) if found else None


def get(name):
    """The launcher for `claude`, `codex`, `subagent` or `fake:<script>`; anything else raises ValueError."""
    if name in ("claude", "codex"):
        return getattr(_providers(name), name.capitalize())()
    if name == "subagent":
        return Subagent()
    if name.startswith("fake:") and name[5:]:
        return Fake(name[5:])
    raise ValueError("unknown launcher %r: use claude, codex, subagent or fake:<script>" % name)
