"""Shared fixture for the thin-orchestrator acceptance tests: a throwaway git repo with a two-ticket
plan `f`, the conductor and the flow-trust runner, started through the release's own pinned loader.
Not a test file: unittest discovery only loads test_*.py."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "py"))

import helpers  # noqa: E402  (the project's own test helper: a throwaway git repo)
from feature_flow.commands import blocks  # noqa: E402

T1 = "plans/f/tasks/01-a.md"
T2 = "plans/f/tasks/02-b.md"
STATE = ".feature-flow/state"
HANDOFF = STATE + "/handoff-f.md"
PROGRESS_LOG = STATE + "/progress-f.log"
TRUST_RE = re.compile(r"^TRUST ([0-9a-f]{16}\.[0-9a-f]{16})$")
PYTHON = '"%s"' % sys.executable
COMMANDS = ("# Commands: f\n\n"
            "Build: `%s -c \"pass\"`\n"
            "Smoke: `%s -c \"pass\"`\n"
            "Test: `%s t.py`\n") % ((PYTHON,) * 3)

# The fake agent. It is started as `<python> <script> <agent name> <model or default>` with the prompt on
# stdin; its stdout is the reply. It records every call in calls.jsonl and acts from scenario.json.
FAKE = r'''
import json, os, re, subprocess, sys, time
from pathlib import Path
BASE = Path(__file__).resolve().parent
agent, model = sys.argv[1], sys.argv[2]
prompt = sys.stdin.read()
scenario = json.loads((BASE / "scenario.json").read_text())
counts_path = BASE / "counts.json"
counts = json.loads(counts_path.read_text()) if counts_path.exists() else {}
def bump(key):
    counts[key] = counts.get(key, 0) + 1
    counts_path.write_text(json.dumps(counts))
    return counts[key]
n = bump(agent)
import hashlib
found = re.search(r"(\S+\.md)\b.*?\b([0-9a-f]{64})", prompt, re.S)
file_ok = None
if found:
    try:
        file_ok = hashlib.sha256(Path(found.group(1)).read_bytes()).hexdigest() == found.group(2)
    except OSError:
        file_ok = False
with open(str(BASE / "calls.jsonl"), "a") as handle:
    handle.write(json.dumps({"agent": agent, "model": model, "prompt": prompt, "n": n, "cwd": os.getcwd(),
                             "prompt_file_ok": file_ok,
                             "has_session": "FLOW_SESSION" in os.environ,
                             "has_trust": "FLOW_TRUST" in os.environ}) + "\n")
def git(*a):
    subprocess.run(["git"] + list(a), check=True, stdout=subprocess.DEVNULL)
def open_ticket():
    for p in sorted(Path("plans/f/tasks").glob("*.md")):
        if "Status: resolved" not in p.read_text():
            return p
def resolve(p):
    text = p.read_text().replace("Status: open", "Status: resolved").replace("Status: in-progress", "Status: resolved")
    p.write_text(text)
    Path("work-%s.txt" % p.stem).write_text("work %d\n" % n)
    git("add", "-A"); git("commit", "-qm", "feat: " + p.stem)
if agent == "ticket-builder":
    time.sleep(scenario.get("builder_sleep", 0))
    p = open_ticket()
    nth = bump("build:" + p.name)
    if scenario.get("builder_noop"):
        print("did nothing\nSTATUS: done\nEVIDENCE: nothing")
    elif scenario.get("builder_tamper"):
        with open(".feature-flow/guides/build.md", "a") as handle:
            handle.write("\n# edited by the builder\n")
        resolve(p)
        print("built\nSTATUS: done\nEVIDENCE: wrote the work")
    elif nth == 1 and p.name in scenario.get("builder_asks", {}):
        role = scenario["builder_asks"][p.name]
        with open(str(p), "a") as handle:
            handle.write("\n## Ask: %s\n\nWhich way should this go?\n" % role)
        git("add", "-A"); git("commit", "-qm", "ask")
        print("asking\nSTATUS: ask\nASK: %s" % role)
    else:
        resolve(p)
        print("built\nSTATUS: done\nEVIDENCE: wrote the work")
elif agent == "ticket-reviewer":
    m = re.search(r"plans/f/tasks/(\d+)-", prompt)
    nth = bump("review")
    if nth in scenario.get("review_fails", []):
        print("not good\nREVIEW: FAIL")
    else:
        print("fine\nREVIEW: PASS")
elif agent == "flow-po" or agent.startswith("flow-"):
    if agent == "flow-po":
        print("## Answer\n\n%s\n\n%s" % (scenario.get("po_answer", "Go ahead."), scenario.get("po_last", "ANSWER: GIVEN")))
    elif agent == "flow-tester":
        print("tests written\nSTATUS: done")
    else:
        print("## Answer\n\nok\n\nANSWER: GIVEN")
else:
    print("ok")
'''


class Fixture:
    """The repo plus a way to run `drive` and the conductor like the orchestrating session does."""

    def __init__(self, test, scenario=None, tickets=None, env=None):
        self.test = test
        self.extra = dict(env or {})
        self.repo = helpers.Repo(**({"tickets": tickets} if tickets is not None else {}))
        test.addCleanup(self.repo.close)
        self.runner = self.repo.path("scripts/flow-trust.py")
        shutil.copy(str(ROOT / "scripts" / "flow-trust.py"), str(self.runner))
        for folder in ("guides", "agents"):
            shutil.copytree(str(ROOT / folder), str(self.repo.path(".feature-flow/" + folder)))
        self.repo.path(".claude/agents").mkdir(parents=True)
        for role in sorted((ROOT / "agents").glob("*.md")):
            shutil.copy(str(role), str(self.repo.path(".claude/agents/" + role.name)))
        shutil.copytree(str(ROOT / "skills" / "feature-flow"), str(self.repo.path(".claude/skills/feature-flow")))
        self.repo.path("plans/f/commands.md").write_text(COMMANDS, encoding="utf-8")
        self.repo.path("t.py").write_text("print('fine')\n", encoding="utf-8")
        self.repo.path(".gitignore").write_text(".feature-flow/state/\n__pycache__/\n", encoding="utf-8")
        self.fake_dir = Path(tempfile.mkdtemp(prefix="fake-agent-"))
        test.addCleanup(shutil.rmtree, str(self.fake_dir), True)
        self.script = self.fake_dir / "fake_agent.py"
        self.script.write_text(FAKE, encoding="utf-8")
        self.scenario(**(scenario or {}))
        # `claude` and `codex` first on PATH are shims that only note they were started: no real agent runs
        self.shims = self.fake_dir / "bin"
        self.shims.mkdir()
        self.cli_log = self.fake_dir / "cli_invoked.txt"
        for cli in ("claude", "codex"):
            shim = self.shims / cli
            shim.write_text("#!%s\nimport sys\nopen(%r, 'a').write(sys.argv[0] + ' ' + ' '.join(sys.argv[1:]) + '\\n')\n"
                            "print('{\"result\": \"shim\"}')\n" % (sys.executable, str(self.cli_log)), encoding="utf-8")
            shim.chmod(0o755)
        self.homes = {}
        for name in ("CLAUDE_HOME", "AGENTS_HOME", "FEATURE_FLOW_HOME"):
            folder = tempfile.TemporaryDirectory()
            test.addCleanup(folder.cleanup)
            self.homes[name] = folder.name
        self.repo.commit("layout")
        self.digest = "new"
        self.token = None

    def make_level_2(self):
        """Tickets of level 2 and two reviewers (set by hand, as the test suite may): a review is a `pair`."""
        for rel in (T1, T2):
            path = self.repo.path(rel)
            path.write_text(path.read_text(encoding="utf-8").replace("Test first: no", "Test first: no\nLevel: 2"),
                            encoding="utf-8")
        self.repo.commit("level 2")
        self.extra.update({"FLOW_INTERNAL": "1", "FLOW_REVIEWERS": "2"})

    def scenario(self, **values):
        (self.fake_dir / "scenario.json").write_text(json.dumps(values), encoding="utf-8")

    def counts(self):
        path = self.fake_dir / "counts.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def calls(self):
        path = self.fake_dir / "calls.jsonl"
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]

    def env(self, **extra):
        env = {k: v for k, v in os.environ.items() if not k.startswith("FLOW_")}
        env.update(self.homes)
        env["FLOW_INVOKE"] = "/feature-flow"
        env["PATH"] = str(self.shims) + os.pathsep + env.get("PATH", "")
        env.update(self.extra)
        env.update(extra)
        return env

    def conductor(self, *args):
        """One conductor call through the pinned loader; keeps the digest. Returns the lines after TRUST."""
        env = self.env(FLOW_TRUST=self.digest)
        if self.token:
            env["FLOW_SESSION"] = self.token
        done = subprocess.run([sys.executable, "-I", "-c", blocks._RUNNER_LOADER, str(self.runner.resolve()),
                               blocks._RUNNER_PIN, "f"] + list(args), cwd=str(self.repo.dir), env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        lines = done.stdout.splitlines()
        self.test.assertTrue(lines and TRUST_RE.match(lines[0]), (lines, done.stderr))
        self.digest = TRUST_RE.match(lines[0]).group(1)
        return lines[1:]

    def start(self):
        lines = self.conductor("start")
        self.test.assertTrue(lines[0].startswith("OK "), lines)
        self.token = lines[0].split()[1]

    def drive(self, *args, remove=(), **env):
        """feature-flow drive f ...; the digest and token of the last call, as the skill passes them."""
        full = self.env(FLOW_TRUST=self.digest, **env)
        if self.token:
            full.setdefault("FLOW_SESSION", self.token)
        for key in remove:
            full.pop(key, None)
        return subprocess.run([sys.executable, "-m", "feature_flow", "drive", "f"] + list(args),
                              cwd=str(self.repo.dir), env=full, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, timeout=300)

    def fake(self):
        return "fake:%s" % self.script

    def read(self, rel):
        return self.repo.path(rel).read_text(encoding="utf-8")

    def digest_of(self, out):
        """The digest on the TRUST line of drive's output, and keep it for the next call."""
        found = [TRUST_RE.match(l) for l in out.splitlines() if TRUST_RE.match(l)]
        self.test.assertTrue(found, out)
        self.digest = found[-1].group(1)
        return self.digest


def utc_now():
    import datetime
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


def wake_lines(out):
    return [l for l in out.splitlines() if l.startswith("WAKE ")]


def brief(done):
    """A finished drive, short enough to read in a failure message."""
    return "exit %s\nstdout tail: %s\nstderr head: %s" % (done.returncode, done.stdout[-900:], done.stderr[:400])
