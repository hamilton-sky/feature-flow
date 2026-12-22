"""Offline matrix and report verification. Only --run --output FILE starts paid sessions."""

import argparse
import contextlib
import hashlib
import json
import math
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

if __package__:
    from . import provider
else:
    import provider

HERE = Path(__file__).resolve().parent
VERSION = "0.65.0"
ENGINES = ("claude", "codex")
CONDITIONS = ("direct", "flow")
TEST = "python3 -m unittest test_public test_solution"
TRIAL_SECONDS = 900
DRIVE_ERRORS = {10: "ask-user", 11: "replan", 12: "stop", 13: "limit", 14: "timeout", 15: "handoff",
                16: "launcher", 17: "other"}


def fixture(task):
    return json.loads((HERE / "fixtures" / (task + ".json")).read_text(encoding="utf-8"))


def hidden(task):
    return fixture(task)["hidden"]


def public(task):
    spec = fixture(task)
    values, expected = spec["example"]
    text = ("Implement solve(values) in solution.py using only Python's standard library. "
            + spec["task"] + " Do not mutate the input.\n\n"
            "Add unit tests in test_solution.py. Change only these two project files. "
            "Run `" + TEST + "` and commit the solution and tests in Git. Do not push.\n")
    return {"TASK.md": text, "solution.py": "def solve(values):\n    raise NotImplementedError\n",
            "test_public.py": "import unittest\nfrom solution import solve\n\n\nclass Public(unittest.TestCase):\n"
                              "    def test_example(self):\n"
                              f"        self.assertEqual(solve({values!r}), {expected!r})\n",
            ".gitignore": "__pycache__/\n*.pyc\n"}


def plan(task):
    text = public(task)["TASK.md"]
    return {
        "spec.md": f"# {task.title()}\n\n## Goal and the bar\n\n{text}",
        "map.md": f"# Map\n\n## Destination\n\n{text}\n## Decisions so far\n\n## Open questions\n",
        "commands.md": f'# Commands\n\nMode: `small`\nLanes: `1`\nTest: `{TEST}`\nSmoke: `python3 -c "from solution import solve"`\n',
        "learnings.md": "# Learnings\n",
        "tasks/01-solve.md": (
            f"# Implement {task}\n\nType: task\nStatus: open\nBlocked by: —\nTest first: no\n"
            f"Touches: solution.py, test_solution.py\n\n{text}\n"
            "## Not in this ticket\n\n- Changing the supplied test or adding dependencies.\n\n"
            f"## Done when\n\n- `{TEST}` exits zero and prints OK.\n\n"
            f"```check\n$ {TEST}\nexit 0\nprints OK\n```\n\n## Reference\n\n- TASK.md\n\n## Answer\n"
        ),
    }


def matrix():
    trials = []
    for task, order in (("labels", CONDITIONS), ("ranges", CONDITIONS[::-1])):
        inputs = {"public": public(task), "hidden": hidden(task)}
        digest = hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
        for engine in ENGINES:
            for condition in order:
                trials.append(dict(task=task, engine=engine, condition=condition, fixture_digest=digest))
    return trials


def environment(engine):
    keys = ["PATH", "HOME", "USER", "LANG", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR"]
    env = {key: os.environ[key] for key in keys if key in os.environ}
    return dict(env, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, PYTHONDONTWRITEBYTECODE="1")


def process(command, repo, env, prompt, timeout, stdout=subprocess.DEVNULL):
    with subprocess.Popen(command, cwd=repo, env=env, stdin=subprocess.PIPE, stdout=stdout,
                          stderr=subprocess.DEVNULL, start_new_session=True) as proc:
        try:
            proc.communicate(prompt.encode() if prompt else b"", timeout=timeout)
        finally:
            if os.name == "posix":
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(proc.pid, signal.SIGKILL)
            elif proc.poll() is None:
                proc.kill()
        return proc.returncode


def sandbox(cwd):
    runtime = Path(sys.base_prefix).resolve()
    framework = runtime / "Resources/Python.app/Contents/MacOS/Python"
    python = framework if framework.is_file() else Path(sys.executable).resolve()
    profile = """(version 1)
(deny default)
(allow sysctl-read)
(allow process-exec (literal (param "PYTHON")))
(allow file-read* (literal "/") (subpath "/System/Library") (subpath "/usr/lib")
    (subpath (param "RUNTIME")) (literal (param "WORK"))
    (literal (string-append (param "WORK") "/solution.py"))
    (literal (string-append (param "WORK") "/test_public.py"))
    (literal (string-append (param "WORK") "/test_solution.py")))"""
    return ["/usr/bin/sandbox-exec", "-D", f"RUNTIME={runtime}", "-D", f"PYTHON={python}",
            "-D", f"WORK={cwd.resolve()}", "-p", profile, str(python)]


def check_python(root):
    folder = root / "checks"
    folder.mkdir()
    shim = folder / "python3"
    check = shlex.join(["/usr/bin/env", "-i", "PATH=" + os.defpath, *sandbox(root / "repo"), "-S", "-B"])
    status = root / "home/.skywrights/scripts/flow-status.py"
    trusted = shlex.join(["/usr/bin/env", "-i", "PATH=" + os.defpath, sys.executable, "-I", "-S", "-B", str(status)])
    shim.write_text(f'''#!/bin/sh
case "$1" in
  scripts/flow-status.py|{shlex.quote(str(status))})
    shift
    case "$*" in
      sample|"sample --next"|"sample --counts") exec {trusted} "$@" ;;
      *) exit 2 ;;
    esac ;;
  -m|-c|*.py) exec {check} "$@" ;;
esac
exec {shlex.quote(sys.executable)} -I "$@"
''', encoding="utf-8")
    shim.chmod(0o700)
    return folder


def isolated(files, code, timeout, expected=None):
    with tempfile.TemporaryDirectory() as folder:
        cwd = Path(folder)
        for name, contents in files.items():
            (cwd / name).write_bytes(contents)
        env = dict(PATH=os.defpath, HOME=folder)
        if os.name == "posix":
            code = ("import resource\nresource.setrlimit(resource.RLIMIT_FSIZE, (1048576, 1048576))\n" + code)
        with tempfile.TemporaryFile() as output:
            try:
                status = process([*sandbox(cwd), "-I", "-S", "-B", "-c", code], cwd, env, None, timeout, output)
            except FileNotFoundError as err:
                raise ValueError("checks require the macOS sandbox") from err
            except subprocess.TimeoutExpired:
                return False
            output.seek(0)
            return status == 0 and (expected is None or output.read(len(expected) + 1) == expected)


def score(task, source, timeout=2):
    if isinstance(source, Path):
        source = (source / "solution.py").read_bytes()
    cases = hidden(task)
    failed = 0
    for values, expected in cases:
        code = ("import contextlib, sys\n"
                "from runpy import run_path\n"
                f"values = {values!r}\n"
                "with contextlib.redirect_stdout(sys.stderr):\n"
                "    result = run_path('solution.py')['solve'](values)\n"
                "print(ascii((values, result)))\n")
        answer = (ascii((values, expected)) + os.linesep).encode()
        if not isolated({"solution.py": source}, code, timeout, answer):
            failed += 1
    return failed, len(cases)


def command(argv, cwd, env):
    done = subprocess.run(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True,
                          encoding="utf-8", errors="replace", check=True, timeout=30)
    return done.stdout.strip()


def git(repo, env, *args):
    return command(["git", *args], repo, env)


def install(flow, repo, env, engine):
    home = repo.parent / "home"
    command([flow, "install", "--user", "--agent", engine], repo, dict(env, HOME=str(home)))


def prepare(repo, env, cell, tools):
    repo.mkdir()
    git(repo, env, "init", "-q", "--template=")
    git(repo, env, "config", "user.name", "Benchmark")
    git(repo, env, "config", "user.email", "benchmark@example.invalid")
    files = public(cell["task"])
    if cell["condition"] == "flow":
        install(tools["skywrights"], repo, env, cell["engine"])
        files.update({"plans/sample/" + name: body for name, body in plan(cell["task"]).items()})
    for name, body in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        # Keep the starter identical to the hashed fixture, including LF on Windows.
        path.write_bytes(body.encode("utf-8"))
    git(repo, env, "add", ".")
    git(repo, env, "commit", "-qm", "Starter")
    return git(repo, env, "rev-parse", "HEAD")


def committed_files(repo, env, cell, base):
    """Inspect only the trial's loose HEAD, objects and index, never its hooks or Git configuration."""
    source = repo / ".git"
    if source.is_symlink() or not source.is_dir():
        return {}
    # Each fresh trial has one ordinary checkout. Refuse unusual layouts instead of asking
    # Git to discover and execute commands from a provider-writable repository.
    ref = (source / "HEAD").read_text(encoding="ascii").strip()
    if ref.startswith("ref: "):
        if not re.fullmatch(r"ref: refs/heads/[\w-]+", ref):
            return {}
        ref = (source / ref[5:]).read_text(encoding="ascii").strip()
    if not re.fullmatch(r"[0-9a-f]{40}", ref):
        return {}
    with tempfile.TemporaryDirectory() as folder:
        clean = Path(folder)
        settings = environment(cell["engine"])
        git(clean, settings, "init", "-q", "--template=")
        metadata = clean / ".git"
        (metadata / "HEAD").write_bytes((ref + "\n").encode("ascii"))
        settings.update(GIT_DIR=str(metadata), GIT_WORK_TREE=str(repo), GIT_INDEX_FILE=str(source / "index"),
                        GIT_OBJECT_DIRECTORY=str(source / "objects"), GIT_NO_REPLACE_OBJECTS="1", GIT_OPTIONAL_LOCKS="0")
        return inspect_tree(repo, settings, cell, base, ref)


def inspect_tree(repo, env, cell, base, head):
    diff = subprocess.run(["git", "diff", "--no-ext-diff", "--no-renames", "--name-only", "-z", base, head, "--"],
                          cwd=repo, env=env, stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=30)
    changed = {os.fsdecode(name) for name in diff.stdout.split(b"\0") if name}
    if cell["condition"] == "flow":
        changed -= {"plans/sample/" + name for name in ("map.md", "learnings.md", "tasks/01-solve.md")}
    if changed != {"solution.py", "test_solution.py"} or git(repo, env, "status", "--porcelain"):
        return {}
    names = {"solution.py", "test_public.py", "test_solution.py"}
    entries = git(repo, env, "ls-tree", "-l", head, "--", *sorted(names))
    files = {}
    for line in entries.splitlines():
        metadata, _, name = line.partition("\t")
        mode, kind, oid, size = metadata.split()
        if name not in names or mode not in ("100644", "100755") or kind != "blob" or int(size) > 1000000:
            return {}
        blob = subprocess.run(["git", "cat-file", "blob", oid], cwd=repo, env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, check=True, timeout=30).stdout
        path = repo / name
        if path.is_symlink() or not path.is_file() or path.stat().st_size != len(blob) or path.read_bytes() != blob:
            return {}
        files[name] = blob
    if files.keys() != names or files["test_public.py"] != public(cell["task"])["test_public.py"].encode():
        return {}
    return files


def deliverable(repo, env, cell, base, snapshot=None):
    files = committed_files(repo, env, cell, base)
    if not files:
        return "incomplete"
    if snapshot is not None:
        snapshot.update(files)
    code = """import contextlib, os, sys, unittest
sys.path.insert(0, os.getcwd())
passed = set()
class Result(unittest.TestResult):
    def addSuccess(self, test):
        passed.add(type(test).__module__)

with contextlib.redirect_stdout(sys.stderr):
    modules = ['test_public', 'test_solution']
    tests = unittest.defaultTestLoader.loadTestsFromNames(modules)
    result = tests.run(Result())
if result.wasSuccessful() and passed.issuperset(modules):
    print('passed', end='')
"""
    return "completed" if isolated(files, code, 10, b"passed") else "public-failed"


def launch(root, cell, tools, env):
    engine = cell["engine"]
    wrapper = root / engine
    shutil.copyfile(HERE / "provider.py", wrapper)
    wrapper.chmod(0o700)
    receipts = root / "calls"
    receipts.mkdir()
    home = root / "home"
    home.mkdir(exist_ok=True)
    env.update(PATH=os.pathsep.join((str(root), str(check_python(root)), env["PATH"])),
               HOME=str(home), BENCH_HOME=env.get("HOME", str(home)), BENCH_EXECUTABLE=tools[engine],
               BENCH_RECEIPTS=str(receipts))
    if cell["condition"] == "flow":
        env.update(SKYWRIGHTS_MODE="small", SKYWRIGHTS_INTERNAL=json.dumps({"lanes": "1", "scouts": "off", "gate_timeout": "1"}),
                   BENCH_STATUS=str(home / ".skywrights/scripts/flow-status.py"))
        if engine == "claude":
            env["SKYWRIGHTS_MODELS"] = ",".join(name + "=sonnet" for name in provider.ROLES[:-1] + ("decider",))
        return [tools["skywrights"], "run", "--plan", "plans/sample", "--launcher", engine], None
    env["BENCH_DIRECT"] = "1"
    prompt = public(cell["task"])["TASK.md"]
    if engine == "codex":
        return [str(wrapper), "exec", "-", "--sandbox", "workspace-write", "--add-dir", str(root / "repo/.git")], prompt
    return [str(wrapper), "-p", "--output-format", "json", "--permission-prompts", "none",
            "--allowedTools", "Read,Glob,Grep,Edit,Write,Bash"], prompt


def approval(argv, repo, env):
    """The plan digest `run --dry-run` prints for the committed sample plan: the benchmark's own yes is `--approve` with it."""
    done = subprocess.run(argv + ["--dry-run"], cwd=repo, env=env, stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, timeout=120)
    digest = json.loads(done.stdout).get("approval_digest")
    if not isinstance(digest, str) or not digest:
        raise ValueError("the dry run printed no approval digest")
    return digest


def session(argv, repo, env, prompt, timeout):
    return process(argv, repo, env, prompt, timeout)


def outcome(cell, code, calls):
    if code == 14:
        return "timeout"
    if code == 10 and cell["condition"] == "flow":
        return "ask-user"
    if not code and not calls:
        return "incomplete"
    if code or calls[-1]["outcome"] != "ok":
        if any(c["outcome"] == "permission" for c in calls):
            return "permission"
        return DRIVE_ERRORS.get(code, "launcher") if cell["condition"] == "flow" else "launcher"
    if cell["condition"] == "flow":
        built = reviewed = False
        for call in calls:
            if call["role"] == "builder":
                built, reviewed = call["outcome"] == "ok", False
            elif call["role"] == "reviewer":
                if not built:
                    return "incomplete"
                reviewed = call["outcome"] == "ok"
        if not reviewed:
            return "incomplete"
    return "completed"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=provider.unique)


def receipts(directory, cell):
    calls = []
    damaged = any(directory.glob("*.tmp"))
    for path in directory.glob("*.json"):
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 4096:
                raise ValueError("invalid receipt file")
            call = read_json(path)
            if not valid_call(call, cell):
                raise ValueError("invalid receipt")
            calls.append((path.stat().st_mtime_ns, call))
        except (OSError, ValueError, RecursionError):
            damaged = True
    return [call for _, call in sorted(calls, key=lambda item: item[0])], damaged


def trial(cell, tools):
    record = dict(cell, wall_seconds=0.0, outcome="setup", calls=[], interventions=0, failed=0, evaluated=0)
    with tempfile.TemporaryDirectory(prefix="paired-") as folder:
        root = Path(folder).resolve()
        if root.is_relative_to(HERE.parent):
            raise ValueError("use a temporary directory outside the project")
        repo = root / "repo"
        env = environment(cell["engine"])
        try:
            base = prepare(repo, env, cell, tools)
            argv, prompt = launch(root, cell, tools, env)
            if cell["condition"] == "flow":
                argv += ["--approve", approval(argv, repo, env)]
        except (OSError, subprocess.SubprocessError, ValueError):
            return record
        start = time.monotonic()
        try:
            code = session(argv, repo, env, prompt, TRIAL_SECONDS)
        except subprocess.TimeoutExpired:
            code = 14
        except OSError:
            code = 16
        record["wall_seconds"] = round(time.monotonic() - start, 3)
        calls, damaged = receipts(root / "calls", cell)
        record.update(calls=calls, outcome="incomplete" if damaged and not code else outcome(cell, code, calls))
        record["interventions"] = int(record["outcome"] == "ask-user")
        if record["outcome"] == "completed":
            try:
                snapshot = {}
                record["outcome"] = deliverable(repo, env, cell, base, snapshot)
                if record["outcome"] == "incomplete" and any(c["denials"] for c in calls):
                    record["outcome"] = "permission"
                if record["outcome"] == "completed":
                    record["failed"], record["evaluated"] = score(cell["task"], snapshot["solution.py"])
            except (OSError, subprocess.SubprocessError):
                record["outcome"] = "check-error"
        return record


def natural(value):
    return type(value) is int and value >= 0


def valid_call(call, cell):
    if not isinstance(call, dict) or set(call) != {"role", "model", "outcome", "tokens", "denials"}:
        return False
    model = call["model"]
    roles = ("direct",) if cell["condition"] == "direct" else provider.ROLES
    return (call["role"] in roles and call["outcome"] in ("ok", "timeout", "permission", "error")
            and (call["tokens"] is None or natural(call["tokens"])) and natural(call["denials"])
            and (call["outcome"] != "timeout" or model == "default" and call["tokens"] is None and call["denials"] == 0)
            and (call["outcome"] != "error" or call["denials"] == 0)
            and (call["outcome"] != "permission" or call["denials"] > 0)
            and (model == "default" or isinstance(model, str) and provider.MODEL.fullmatch(model)
                 and model.startswith("gpt-" if cell["engine"] == "codex" else "claude-sonnet-")))


def consistent_models(trials):
    return len({c["model"] for t in trials for c in t["calls"] if c["model"] != "default"}) <= 1


def validate(trial, cell):
    keys = {"calls", "wall_seconds", "interventions", "outcome", "failed", "evaluated"}
    if (not isinstance(trial, dict) or set(trial) != keys | cell.keys()
            or any(trial[k] != v for k, v in cell.items())):
        raise ValueError("wrong cell or fixture digest")
    calls, wall, state = trial["calls"], trial["wall_seconds"], trial["outcome"]
    complete = state == "completed"
    states = ("completed", "setup", "incomplete", "public-failed", "check-error", "permission", "launcher", "timeout")
    if cell["condition"] == "flow":
        states += tuple(DRIVE_ERRORS.values())
    if (state not in states or type(wall) not in (int, float) or not 0 <= wall <= TRIAL_SECONDS + 60
            or not math.isfinite(wall) or round(wall, 3) != wall
            or not natural(trial["interventions"]) or trial["interventions"] != int(state == "ask-user")
            or not natural(trial["failed"]) or not natural(trial["evaluated"])
            or trial["evaluated"] != (len(hidden(cell["task"])) if complete else 0)
            or trial["failed"] > trial["evaluated"]):
        raise ValueError("invalid measurements")
    if (not isinstance(calls, list) or any(not valid_call(call, cell) for call in calls)
            or cell["condition"] == "direct" and len(calls) > 1
            or state == "setup" and (calls or wall)
            or not consistent_models([trial])
            or state in ("completed", "public-failed", "check-error") and outcome(cell, 0, calls) != "completed"):
        raise ValueError("invalid provider calls")
    if state == "permission" and not any(c["outcome"] == "permission" for c in calls):
        if not any(c["denials"] for c in calls) or outcome(cell, 0, calls) != "completed":
            raise ValueError("no permission failure or denied deliverable")
    for code, reason in DRIVE_ERRORS.items():
        if state == reason and outcome(cell, code, calls) != state:
            raise ValueError("outcome conflicts with provider calls")


def row(engine, condition, label, trials):
    calls = [c for t in trials for c in t["calls"]]
    known = [c["tokens"] for c in calls if c["tokens"] is not None]
    tokens = str(sum(known)) if known else "unknown"
    if known and len(known) < len(calls):
        tokens += " (partial)"
    completed = sum(t["outcome"] == "completed" for t in trials)
    status = trials[0]["outcome"] if len(trials) == 1 else f"{completed}/{len(trials)} completed"
    wall = sum(t["wall_seconds"] for t in trials)
    denials = sum(c["denials"] for c in calls)
    interventions = sum(t["interventions"] for t in trials)
    failed, evaluated = (sum(t[k] for t in trials) for k in ("failed", "evaluated"))
    return (f"| {engine} | {condition} | {label} | {status} | {wall:.3f} | {len(known)}/{len(calls)} | "
            f"{tokens} | {failed}/{evaluated} | {denials} | {interventions} |")


def table(data):
    if (not isinstance(data, dict) or set(data) != {"version", "tools", "trials"} or data["version"] != VERSION
            or not isinstance(data["tools"], dict) or set(data["tools"]) != set(ENGINES)
            or any(not isinstance(v, str) or not re.fullmatch(r"\d+\.\d+\.\d+|unknown", v)
                   for v in data["tools"].values())):
        raise ValueError("invalid tool metadata")
    trials = data["trials"]
    cells = matrix()
    if not isinstance(trials, list) or len(trials) != len(cells):
        raise ValueError("expected all eight trials")
    lines = ["| Engine | Condition | Trial | Outcome | Wall seconds | With usage / calls | Tokens | Hidden failed / evaluated | Denials | Interventions |",
             "| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for n, (trial, cell) in enumerate(zip(trials, cells), 1):
        validate(trial, cell)
        lines.append(row(cell["engine"], cell["condition"], f"{n} {cell['task']}", [trial]))
    for engine in ENGINES:
        if not consistent_models(t for t in trials if t["engine"] == engine):
            raise ValueError("inconsistent provider models")
        for condition in CONDITIONS:
            group = [t for t in trials if t["engine"] == engine and t["condition"] == condition]
            lines.append(row(engine, condition, "Total", group))
    return "\n".join(lines)


def check(recorded, report):
    expected = table(read_json(recorded))
    text = report.read_text(encoding="utf-8")
    if text.count(expected.splitlines()[0]) != 1 or expected not in text.strip("\n").split("\n\n"):
        raise ValueError("report differs from recorded trials")
    fence = ""
    for line in text.partition(expected)[0].splitlines():
        if fence:
            if re.fullmatch(r" {0,3}" + fence + fence[0] + r"*\s*", line):
                fence = ""
        elif opening := re.match(r" {0,3}(`{3,}|~{3,})", line):
            fence = opening[1]
        elif re.search(r"<[!/?a-zA-Z]", line):
            raise ValueError("use plain Markdown before the report table")
    if fence:
        raise ValueError("report table is inside a code block")


def preflight():
    if not isolated({}, "import unittest; print('ready')", 5, b"ready\n"):
        raise ValueError("macOS sandbox unavailable for checks")
    tools = {}
    for name in ("skywrights", *ENGINES):
        program = shutil.which(name)
        if not program:
            raise ValueError(f"{name} is required on PATH")
        tools[name] = os.path.abspath(program)
    versions = {}
    with tempfile.TemporaryDirectory() as cwd:
        if command([tools["skywrights"], "--version"], cwd, environment("claude")) != "skywrights " + VERSION:
            raise ValueError("install skywrights " + VERSION)
        for engine in ENGINES:
            version = command([tools[engine], "--version"], cwd, environment(engine))
            found = re.search(r"\b\d+\.\d+\.\d+\b", version)
            versions[engine] = found.group() if found else "unknown"
    return tools, versions


def publish(output, data, *, exclusive=False):
    handle = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, delete=False)
    staged = Path(handle.name)
    try:
        with handle:
            json.dump(data, handle, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        if exclusive:
            os.link(staged, output)
        else:
            staged.replace(output)
    finally:
        staged.unlink(missing_ok=True)


def paid(output):
    if any(key in os.environ for key in ("CI", "CONTINUOUS_INTEGRATION", "GITHUB_ACTIONS", "GITLAB_CI", "BUILDKITE",
                                        "JENKINS_URL", "TF_BUILD", "TEAMCITY_VERSION", "CIRCLECI", "TRAVIS")):
        raise ValueError("paid sessions are disabled in CI")
    if os.name != "posix":
        raise ValueError("paid sessions need POSIX process groups")
    if output.exists():
        raise ValueError("output must be a new file")
    tools, versions = preflight()
    data = dict(version=VERSION, tools=versions, trials=[])
    publish(output, data, exclusive=True)
    for cell in matrix():
        print(cell["engine"], cell["condition"], cell["task"], flush=True)
        result = trial(cell, tools)
        validate(result, cell)
        data["trials"].append(result)
        publish(output, data)
        print(result["outcome"], flush=True)
    print(table(data))


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--run", action="store_true")
    mode.add_argument("--check-report", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.run != bool(args.output):
        parser.error("paid execution requires both --run and --output FILE")
    try:
        if args.run:
            paid(args.output)
        elif args.check_report:
            check(args.check_report, HERE.parent / "docs/paired-benchmark.md")
            print("report matches")
        else:
            print(json.dumps({"trials": matrix()}, indent=2))
    except (OSError, ValueError, subprocess.SubprocessError) as err:
        parser.error(str(err) if isinstance(err, ValueError) else type(err).__name__)


if __name__ == "__main__":
    main()
