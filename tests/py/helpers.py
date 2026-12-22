"""A throwaway git repo with a four-ticket plan, like newrepo in tests/run.sh."""

import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from skywrights.infra import envvars  # noqa: E402

# A fixture run never calls a pyrepnix this machine has installed.
HERMETIC = {"health": "off"}
envvars.put("health", "off")


# The multi-process resume and restore variants: run on push to main, nightly and on demand, not on a pull request.
slow = unittest.skipUnless(os.environ.get("SKYWRIGHTS_SLOW_TESTS") == "1", "slow group: nightly and main")


def clean_environ():
    """The process environment without any FLOW_* or SKYWRIGHTS_* variable, the private channel included."""
    return {k: v for k, v in os.environ.items() if not k.startswith(("FLOW_", "SKYWRIGHTS_"))}


def pack(env=None, **settings):
    """A copy of env (the process environment by default) for a child process. The lower-case keys of env and
    settings are the private settings: they move into SKYWRIGHTS_INTERNAL with the hermetic switches, over
    whatever channel env already holds. Every other key stays as it is."""
    env = dict(os.environ if env is None else env)
    private = dict(HERMETIC, **envvars.private(env))
    for key in [k for k in env if k.islower()]:
        private[key] = str(env.pop(key))
    private.update({k: str(v) for k, v in settings.items()})
    envvars.store({k: v for k, v in private.items() if v != ""}, env)
    return env


def checkout_state():
    """The files under the source checkout's .skywrights, as a set. Compare before and after, never to empty:
    an old run may have left the folder behind, and only what a test adds is a leak."""
    folder = ROOT / ".skywrights"
    return {p.relative_to(ROOT).as_posix() for p in folder.rglob("*") if p.is_file()} if folder.is_dir() else set()


def insert_after_line(data, marker, line):
    """data (bytes) with line added after the line holding marker, using the file's own line end."""
    start = data.index(marker)
    end = data.index(b"\n", start) + 1
    eol = b"\r\n" if data[end - 2:end] == b"\r\n" else b"\n"
    return data[:end] + line + eol + data[end:]


def run_loader(line, runner, args, cwd, env):
    """A skill's loader line run through the platform shell the way the gate runs commands, with
    python3 as this interpreter (the Windows CI job has `python`, not `python3`) and <S>/flow-trust.py
    as runner. Returns the finished process, output as text."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from skywrights.verify import gate  # the package under test, from this checkout

    if not line.startswith("python3 "):
        raise AssertionError("the loader line does not start with python3: %s" % line)
    cmd = '"%s"' % sys.executable + line[len("python3"):]
    cmd = cmd.replace("<S>/flow-trust.py", '"%s"' % runner) + " " + " ".join(args)
    argv, use_shell = gate.shell(cmd)
    return subprocess.run(argv, shell=use_shell, cwd=str(cwd), env=pack(env),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)


def ticket_text(title, status, blocked):
    return ("# %s\n\nType: task\nStatus: %s\nBlocked by: %s\nTest first: no\n\n\nbody\n\n"
            "## Done when\n\n- x\n\n## Answer\n" % (title, status, blocked))


class Repo:
    def __init__(self, tickets=(("01-a", "A", "—"), ("02-b", "B", "01")), local=True):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.script = "scripts/flow.py"
        if local:
            (self.dir / "scripts").mkdir()
            shutil.copy(ROOT / "scripts" / "flow.py", self.dir / "scripts")
            shutil.copytree(ROOT / "skywrights", self.dir / "skywrights")  # with the .pyc files tests/shard.py compiled
        tasks = self.dir / "plans" / "f" / "tasks"
        tasks.mkdir(parents=True)
        for slug, title, blocked in tickets:
            (tasks / ("%s.md" % slug)).write_text(ticket_text(title, "open", blocked), encoding="utf-8")
        plan = self.dir / "plans" / "f"
        (plan / "map.md").write_text("# Map: f\n\n## Decisions so far\n\n<One line per resolved ticket.>\n", encoding="utf-8")
        (plan / "learnings.md").write_text("# Learnings: f\n\n- (NN) <what you found>\n", encoding="utf-8")
        (plan / "commands.md").write_text("# Commands: f\n\nBuild: `<command>`\nSmoke: `<the quickest command>`\n", encoding="utf-8")
        (plan / "spec.md").write_text("# Spec\n", encoding="utf-8")
        self.git("init", "-q")
        self.git("config", "user.email", "t@t")
        self.git("config", "user.name", "t")
        self.git("config", "gc.auto", "0")  # no background git while the folder is removed
        self.git("config", "maintenance.auto", "false")
        self.commit("init")

    def close(self):
        for attempt in range(5):  # a git process that is still finishing can refill .git/objects
            try:
                self.tmp.cleanup()
                return
            except OSError:
                time.sleep(0.2)
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(["git"] + list(args), cwd=str(self.dir), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, check=True).stdout.strip()

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-qm", message)

    def head(self):
        return self.git("rev-parse", "HEAD")

    def porcelain(self):
        return self.git("status", "--porcelain")

    def flow(self, *args, **env):
        full = clean_environ()
        full.update(env)
        full.setdefault("trusted", "1")
        full = pack(full)
        result = subprocess.run([sys.executable, self.script, "f"] + list(args), cwd=str(self.dir),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                                env=full)
        return result.returncode, result.stdout.strip()

    def review_each_ticket(self):
        """Make every later flow() call run with the per-ticket review cadence (review="ticket"). A run with no mode
        reviews at the end of the delivery, so a test that judges one ticket's review opts in here."""
        flow = self.flow
        self.flow = lambda *args, **env: flow(*args, **dict({"review": "ticket"}, **env))

    def path(self, rel):
        return self.dir / rel

    def set_status(self, rel, status):
        path = self.path(rel)
        lines = path.read_text(encoding="utf-8").splitlines(True)
        for i, line in enumerate(lines):
            if line.startswith("Status:"):
                lines[i] = "Status: %s\n" % status
                break
        path.write_text("".join(lines), encoding="utf-8")

    def resolve(self, rel, message="feat: work"):
        name = Path(rel).stem
        self.path("work-%s.txt" % name).write_text("work\n", encoding="utf-8")
        self.set_status(rel, "resolved")
        self.commit(message)

    def paired_replies(self, first, second):
        """Save one reply per job using the two paths issued by the current review."""
        _, a, b = self.state()["review_jobs"].split()
        paths = [self.path(".skywrights/state/prompt-f-%s.reply" % token) for token in (a, b)]
        for path, reply in zip(paths, (first, second)):
            path.write_text(reply, encoding="utf-8")
        return str(paths[0])

    def state(self):
        text = self.path(".skywrights/state/flow-f.state").read_text(encoding="utf-8")
        return dict(line.split("=", 1) for line in text.splitlines() if "=" in line)

    def log(self):
        path = self.path(".skywrights/state/flow-f.log")
        return path.read_text(encoding="utf-8") if path.exists() else ""


TICKET = "# %(n)s %(title)s\n\nStatus: %(status)s\nLevel: %(level)s\n%(touches)s%(blocked)s\n## Done when\n\n- it works\n"


def write_plan(root, tickets, shared=""):
    folder = Path(root) / "plans" / "csv" / "tasks"
    folder.mkdir(parents=True)
    (Path(root) / "plans" / "csv" / "commands.md").write_text("# Commands\n\nTest: `true`\n%s" % (
        "Shared: %s\n" % shared if shared else ""), encoding="utf-8")
    for n, (title, level, touches, blocked, st) in tickets.items():
        (folder / ("%02d-%s.md" % (n, title))).write_text(TICKET % {
            "n": "%02d" % n, "title": title, "status": st, "level": level,
            "touches": "Touches: %s\n" % touches if touches else "",
            "blocked": "Blocked by: %s\n" % blocked if blocked else ""}, encoding="utf-8")


CSV = {1: ("model", 2, "src/model/", "", "open"), 2: ("csv-writer", 1, "src/csv/", "", "open"),
       3: ("export-api", 3, "app/api/", "", "open"), 4: ("export-button", 3, "app/web/", "", "open"),
       5: ("docs", 1, "docs/export.md", "", "open"), 6: ("cli", 2, "src/cli/", "", "open")}
