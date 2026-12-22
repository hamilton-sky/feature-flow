"""Run the unit tests in tests/py in shards: one shard (as CI's parallel jobs do), or every shard at once here.

usage: python tests/shard.py <k> <n> [-v]    run shard k of n
       python tests/shard.py group <k> <n> <workers> [-v]
                                             on runner k of n, run its share of the n * workers shards side by side
       python tests/shard.py all [n] [-v]    run all n shards (default: one per CPU, at least 4) side by side, each
                                             in its own process and its own temp folder; exit 1 when any shard fails
       python tests/shard.py only <file>...  run just those test files of tests/py (paths or file names) in one process
       python tests/shard.py time [n]        time every test file on its own, n at a time (default 4), and write the
                                             seconds to tests/py/timings.json

The test files are dealt into n shards by how long each takes (largest first, each to the lightest shard so far),
so the shards end at about the same time. A file's time comes from tests/py/timings.json; a file not in it (a new
one) is weighed by its size at the average seconds per byte of the timed files. Every file lands in exactly one
shard. For example, `group 1 3 2` runs shards 1 and 4 of 6. All three groups together run the same tests as `all 6`.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import time
import json
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent / "py"
# Individual modules must be able to import this checkout even when no other
# test has already added it to sys.path. Prefer it over an installed release.
sys.path.insert(0, str(HERE.parents[1]))
TIMINGS = HERE / "timings.json"


def _health_off():
    """No run calls the pyrepnix this machine has installed. Written into the private channel by hand, because
    the timing test copies this file to a folder that has no skywrights package."""
    try:
        data = json.loads(os.environ.get("SKYWRIGHTS_INTERNAL") or "{}")
    except ValueError:
        data = {}
    if isinstance(data, dict) and not data.get("health"):
        data["health"] = "off"
        os.environ["SKYWRIGHTS_INTERNAL"] = json.dumps(data)


_health_off()
DEFAULT_SHARDS = 4
TICK = 30  # seconds between the "still running" lines of `all`
TAIL = 60


def timings():
    """{test file stem: seconds} from tests/py/timings.json, {} when it is missing or unreadable."""
    try:
        data = json.loads(TIMINGS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: float(v) for k, v in data.items() if isinstance(v, (int, float))} if isinstance(data, dict) else {}


def weights():
    """{test file stem: weight}: its timed seconds, else its size at the timed files' seconds per byte."""
    files = sorted(HERE.glob("test_*.py"))
    size = {p.stem: p.stat().st_size for p in files}
    timed = {k: v for k, v in timings().items() if k in size}
    per_byte = sum(timed.values()) / sum(size[k] for k in timed) if timed else 1.0
    return {k: timed.get(k, size[k] * per_byte) for k in size}


def shards(n):
    weight_of = weights()
    names = sorted(weight_of, key=lambda k: (-weight_of[k], k))
    out = [[] for _ in range(n)]
    weight = [0.0] * n
    for name in names:
        k = weight.index(min(weight))
        out[k].append(name)
        weight[k] += weight_of[name]
    return out


def compile_package():
    """Byte-compile skywrights/ once, before any worker starts. helpers.Repo copies the package, .pyc files included,
    into every test repo (copytree keeps each file's mtime, so the copies stay valid) and the conductor never writes
    bytecode itself, so without this every conductor call in every repo would compile about 185 modules again."""
    package = HERE.parents[1] / "skywrights"
    if package.is_dir():
        subprocess.run([sys.executable, "-m", "compileall", "-q", str(package)], stdout=subprocess.DEVNULL)


def clock(seconds):
    seconds = int(round(seconds))
    return "%dm%02ds" % (seconds // 60, seconds % 60) if seconds >= 60 else "%ds" % seconds


def checkout_state():
    """The files under this checkout's .skywrights. Compared before and after a run, never to empty: an old run
    may have left the folder behind, and only what the tests add is a leak."""
    root = HERE.parents[1]
    folder = root / ".skywrights"
    return {p.relative_to(root).as_posix() for p in folder.rglob("*") if p.is_file()} if folder.is_dir() else set()


def run_guarded(suite, verbose):
    """Run suite; fail when it left new files in this checkout's .skywrights (tests must work in temp folders)."""
    before = checkout_state()
    result = unittest.TextTestRunner(verbosity=2 if verbose else 1).run(suite)
    leaked = sorted(checkout_state() - before)
    if leaked:
        print("tests wrote into the source checkout (run them in a temp folder):\n  " + "\n  ".join(leaked[:10]),
              file=sys.stderr)
    return 0 if result.wasSuccessful() and not leaked else 1


def one(k, n, verbose):
    names = shards(n)[k - 1]
    print("shard %s of %s: %s" % (k, n, " ".join(names)), flush=True)
    sys.path.insert(0, str(HERE))
    return run_guarded(unittest.defaultTestLoader.loadTestsFromNames(names), verbose)


def only(names, verbose):
    """Run just the named test files of tests/py (a path or a bare file name each) in this process."""
    modules = []
    for name in names:
        path = Path(name).resolve() if Path(name).is_file() else HERE / Path(name).name
        if path.parent != HERE or not path.name.startswith("test_") or path.suffix != ".py" or not path.is_file():
            print("only: %s is not a test_*.py file of tests/py" % name, file=sys.stderr)
            return 2
        modules.append(path.stem)
    sys.path.insert(0, str(HERE))
    return run_guarded(unittest.defaultTestLoader.loadTestsFromNames(modules), verbose)


def shard_command(k, n, verbose):
    return [sys.executable, str(Path(__file__).resolve()), str(k), str(n)] + (["-v"] if verbose else [])


def every(n, verbose, say=print, tick=TICK, command=shard_command):
    """Start all n shards at once, each in its own process with its own temp folder (TMPDIR, TMP and TEMP), so no
    two shards share a scratch path. Print each shard's result as it ends, with the whole output of a failed one
    (its last TAIL lines unless verbose). command(k, n, verbose) is the argv of shard k. Returns 0 when every shard
    passed, else 1."""
    scratch = Path(tempfile.mkdtemp(prefix="flow-shards-"))
    started = time.monotonic()
    running = {}
    try:
        for k in range(1, n + 1):
            tmp = scratch / ("tmp%d" % k)
            tmp.mkdir()
            env = dict(os.environ, TMPDIR=str(tmp), TMP=str(tmp), TEMP=str(tmp))
            log = open(str(scratch / ("shard%d.log" % k)), "w+b")
            running[k] = (subprocess.Popen(command(k, n, verbose), stdout=log, stderr=subprocess.STDOUT, env=env), log, time.monotonic())
        say("shards: %d started side by side, logs in %s" % (n, scratch))
        failed, last = [], started
        while running:
            time.sleep(0.2)
            for k in sorted(running):
                proc, log, began = running[k]
                if proc.poll() is None:
                    continue
                del running[k]
                log.seek(0)
                text = log.read().decode("utf-8", "replace")
                log.close()
                verdict = "passed" if proc.returncode == 0 else "FAILED"
                say("shard %d of %d %s in %s" % (k, n, verdict, clock(time.monotonic() - began)))
                if proc.returncode != 0:
                    failed.append(k)
                if verbose or proc.returncode != 0:
                    lines = text.rstrip("\n").split("\n")
                    say("\n".join(lines if verbose else lines[-TAIL:]))
            if running and time.monotonic() - last >= tick:
                last = time.monotonic()
                say("shards: %s running, %s so far" % (", ".join(str(k) for k in sorted(running)),
                                                       clock(last - started)))
        took = clock(time.monotonic() - started)
        if failed:
            say("shards: %s of %d failed (%s) in %s" % (len(failed), n, ", ".join(map(str, failed)), took))
            return 1
        say("shards: all %d passed in %s" % (n, took))
        return 0
    finally:
        for proc, log, _ in running.values():  # only on an interrupt: end what is still running
            proc.kill()
            proc.wait()
            log.close()
        shutil.rmtree(str(scratch), ignore_errors=True)


def time_files(n, say=print):
    """Run every test file on its own, n at a time, each in its own temp folder, and write how long each took
    to tests/py/timings.json. Keep the previous timings if a test fails."""
    names = sorted(p.stem for p in HERE.glob("test_*.py"))
    scratch = Path(tempfile.mkdtemp(prefix="flow-timings-"))
    took, failed, running = {}, [], {}
    try:
        while names or running:
            while names and len(running) < n:
                name = names.pop(0)
                tmp = scratch / name
                tmp.mkdir()
                env = dict(os.environ, TMPDIR=str(tmp), TMP=str(tmp), TEMP=str(tmp))
                # Use the same checkout and helper imports as an ordinary isolated test.
                proc = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "only", name + ".py"],
                                        cwd=str(HERE.parents[1]), env=env,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                running[name] = (proc, time.monotonic())
            time.sleep(0.2)
            for name in sorted(running):
                proc, began = running[name]
                if proc.poll() is None:
                    continue
                del running[name]
                took[name] = round(time.monotonic() - began, 1)
                if proc.returncode != 0:
                    failed.append(name)
    finally:
        for proc, _ in running.values():
            proc.kill()
            proc.wait()
        shutil.rmtree(str(scratch), ignore_errors=True)
    if failed:
        say("timings unchanged. Failed modules: %s" % " ".join(failed))
        return 1
    TIMINGS.write_text(json.dumps(dict(sorted(took.items())), indent=1) + "\n", encoding="utf-8")
    say("timings: %d files, %s in all, written to %s" % (len(took), clock(sum(took.values())), TIMINGS))
    return 0


def main(argv):
    verbose = "-v" in argv
    args = [a for a in argv if a != "-v"]
    if args[:1] == ["group"]:
        if len(args) != 4 or not all(x.isdecimal() and int(x) > 0 for x in args[1:]) or int(args[1]) > int(args[2]):
            print("usage: python tests/shard.py group <k> <n> <workers> [-v]  (1 <= k <= n, workers >= 1)", file=sys.stderr)
            return 2
        group, groups, workers = map(int, args[1:])
        compile_package()

        def command(worker, total, verbose):
            # Deal the longest files to different runners before assigning their second workers.
            return shard_command(group + (worker - 1) * groups, groups * total, verbose)

        return every(workers, verbose, command=command, say=lambda text: print(text, flush=True))
    if args[:1] in (["all"], ["time"]):
        if len(args) > 2 or (len(args) == 2 and not (args[1].isdigit() and int(args[1]) >= 1)):
            print("usage: python tests/shard.py %s [n]  (n >= 1)" % args[0], file=sys.stderr)
            return 2
        say = lambda text: print(text, flush=True)  # noqa: E731
        compile_package()
        if args[0] == "time":
            return time_files(int(args[1]) if len(args) == 2 else DEFAULT_SHARDS, say=say)
        return every(int(args[1]) if len(args) == 2 else max(DEFAULT_SHARDS, os.cpu_count() or 1), verbose, say=say)
    if args[:1] == ["only"]:
        if len(args) < 2:
            print("usage: python tests/shard.py only <test file>...", file=sys.stderr)
            return 2
        compile_package()
        return only(args[1:], verbose)
    if len(args) < 2 or not args[0].isdigit() or not args[1].isdigit() or not 1 <= int(args[0]) <= int(args[1]):
        print("usage: python tests/shard.py <k> <n>  (1 <= k <= n), or python tests/shard.py all [n], "
              "or python tests/shard.py time [n]", file=sys.stderr)
        return 2
    return one(int(args[0]), int(args[1]), verbose)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
