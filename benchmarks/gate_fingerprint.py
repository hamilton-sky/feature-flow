"""Measure gate fingerprint and clean candidate costs on generated repositories."""
import argparse
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import ModuleType, SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from feature_flow.conductor import gateskip


def git(folder, *args):
    return subprocess.check_output(["git", "-C", str(folder), *args])


def write_tree(folder, count):
    for first in range(0, count, 256):
        package = folder / ("package-%06d" % first)
        package.mkdir(parents=True)
        for index in range(first, min(first + 256, count)):
            (package / ("%06d.txt" % index)).write_bytes(b"input\n" * 128)


def compare(label, before, after, samples):
    expected = before()
    if expected != after():
        raise RuntimeError("Evidence changed for " + label)
    timings = [[], []]
    for index in range(samples):
        order = (0, 1) if index % 2 == 0 else (1, 0)
        for slot in order:
            start = time.perf_counter()
            (before, after)[slot]()
            timings[slot].append(1000 * (time.perf_counter() - start))
    baseline, current = map(statistics.median, timings)
    print(f"{label:47} {baseline:8.2f} ms  {current:8.2f} ms  {baseline/current:5.2f}x")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", default="0e2ba31")
    parser.add_argument("--tracked", type=int, default=30000)
    parser.add_argument("--ignored", type=int, default=100000)
    parser.add_argument("--samples", type=int, default=9)
    args = parser.parse_args()
    baseline = ModuleType("baseline_gateskip")
    exec(git(ROOT, "show", args.baseline + ":feature_flow/conductor/gateskip.py"), baseline.__dict__)
    print("                                                Baseline     Working tree    Ratio")
    with tempfile.TemporaryDirectory(prefix="flow-gate-benchmark-") as directory:
        root = Path(directory)
        git(root, "init", "-q")
        (root / ".gitignore").write_text("node_modules/\nlocal.cfg\n", encoding="utf-8")
        (root / "commands.md").write_text("Test: `true`\n", encoding="utf-8")
        write_tree(root / "src", args.tracked)
        git(root, "add", ".")
        git(root, "-c", "user.name=Benchmark", "-c", "user.email=benchmark@example.invalid",
            "-c", "commit.gpgsign=false", "commit", "-qm", "Benchmark inputs")
        (root / "local.cfg").write_text("mode=verify\n", encoding="utf-8")
        context = SimpleNamespace(folder=root, at=lambda path: root / path, commands="commands.md", all={})
        for label in ("tracked tree + 1 ignored", "tracked tree + large ignored tree"):
            if label.endswith("ignored tree"):
                write_tree(root / "node_modules", args.ignored)
            compare(label + " fingerprint", lambda: baseline.fingerprint(root),
                    lambda: gateskip.fingerprint(root), args.samples)
            compare(label + " candidate", lambda: baseline.candidate(context, None),
                    lambda: gateskip.candidate(context, None), args.samples)


if __name__ == "__main__":
    main()
