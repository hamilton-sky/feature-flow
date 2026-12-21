"""Capture normalized lifecycle traces, for a before/after diff across a refactor.

usage: python tests/trace_capture.py <outdir> [scenario ...]

Runs the synthetic, fully offline scenarios of tests/py/lifecycle_scenarios.py (the same ones
tests/py/test_lifecycle_trace.py asserts on) and writes, per scenario, a folder in <outdir>:

    <scenario>/NN-<step>.exit      the process exit code
    <scenario>/NN-<step>.stdout    stdout (JSON is re-dumped with sorted keys)
    <scenario>/NN-<step>.stderr    stderr
    <scenario>/files/<name>        private state a scenario read afterwards (delivery record, outcome.json,
                                   retro.json, retro.md, status.json, report.txt, ...)
    <scenario>/facts.json          the scenario's own facts (event names, agent roles, state inventory, ...)
    <scenario>/log.txt             the conductor log, without its timestamp column, where a scenario keeps it
    index.txt                      one line per scenario step: exit code and file

Only fields that differ from run to run are normalized: timestamps, durations, temp paths, the interpreter path,
commit SHAs, digests, delivery ids and session tokens. Each distinct value becomes a stable ordinal (<sha:1>,
<digest:2>, ...) numbered by first appearance, so equalities (this revision is that revision) survive the diff.
Counts such as agent_calls or event_cutoff are never masked: a count that moves is a behavior change.

Run it before and after a change, then `diff -r <before> <after>`. Two runs of the same checkout must be identical.
Offline: no network and no model; the fake launcher is a script in a temp folder.
"""

import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "py"))
sys.path.insert(0, str(HERE.parent))
from skywrights.infra import envvars  # noqa: E402

if not envvars.get("health"):
    envvars.put("health", "off")

import lifecycle_scenarios as scenarios  # noqa: E402

# the representative subset: every route family, both CLIs, receipts, pauses and stories (roughly 10 minutes)
DEFAULT = ("direct_quick", "direct_quick_command_line", "direct_routes", "direct_pause_and_block",
           "planned_preview_and_approval", "planned_small_run", "planned_careful_blocked", "planned_pause_resume",
           "stories_engine", "story_builder_cannot_resolve", "single_tickets_engine", "stories_cli",
           "planned_feature_run", "headless_planning", "engine_fix", "engine_explore", "engine_small",
           "engine_feature", "engine_careful")

WORKERS = 4  # scenarios run side by side; their records do not depend on it

# JSON keys whose numbers are wall-clock measurements
TIME_KEYS = re.compile(r"(?i)(^|_)(seconds|duration|duration_seconds|elapsed|ms)$|_seconds$|^seconds$")
# a hex run of 64 (digest), 40 (commit), 32 (delivery id) or 16 (token) characters; a "." before it means a float
HEX = re.compile(r"(?<![0-9A-Za-z.])(?:[0-9a-f]{64}|[0-9a-f]{40}|[0-9a-f]{32}|[0-9a-f]{16})(?![0-9A-Za-z])")
# a 12-character short commit (report.txt), but not the hash inside a feature name such as task-2aaed2eb4fe0
SHORT = re.compile(r"(?<![0-9A-Za-z.\-])[0-9a-f]{12}(?![0-9A-Za-z])")
# "0.212 s" in a Markdown table cell, and a seconds row of a metrics table
TIMED_CELL = re.compile(r"(?<![0-9A-Za-z.])\d+(?:\.\d+)? s(?![0-9A-Za-z])")
STAMP = re.compile(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:?\d\d)?")
TEMP = re.compile(r"(?:/private)?/(?:var/folders/[^/\s\"']+/[^/\s\"']+/T|tmp)/([A-Za-z0-9_.-]+)")
GATE_TIME = re.compile(r"(GATE-TIME [A-Za-z]+=)\d+")  # whole seconds of a gate run, in the log
SECONDS_ROW = re.compile(r"(?im)^(\|[^|\n]*(?:seconds|duration)[^|\n]*\|\s*)[0-9.]+")


class Normalizer:
    """One per scenario: ordinals are numbered in the order values first appear, so the order must be fixed."""

    def __init__(self):
        self.seen = {}
        self.literals = []

    def ordinal(self, kind, value):
        table = self.seen.setdefault(kind, {})
        if value not in table:
            table[value] = len(table) + 1
        return "<%s:%d>" % (kind, table[value])

    def add_literal(self, value, label):
        for variant in {str(value), os.path.realpath(str(value))}:
            if variant and variant not in ("/", "."):
                self.literals.append((variant, label))
        self.literals.sort(key=lambda item: -len(item[0]))

    def hexed(self, match):
        text = match.group(0)
        kind = {64: "digest", 40: "sha", 32: "id", 16: "token"}[len(text)]
        return self.ordinal(kind, text)

    def text(self, value):
        for literal, label in self.literals:
            value = value.replace(literal, label)
        value = TEMP.sub(lambda m: self.ordinal("tmp", m.group(1)), value)
        value = STAMP.sub("<time>", value)
        value = GATE_TIME.sub(r"\1<seconds>", value)
        value = SECONDS_ROW.sub(lambda m: m.group(1) + "<seconds>", value)
        value = TIMED_CELL.sub("<seconds> s", value)
        value = HEX.sub(self.hexed, value)
        return SHORT.sub(lambda m: self.ordinal("short", m.group(0)), value)

    def data(self, value, key=""):
        if isinstance(value, dict):
            return {self.text(str(k)): self.data(v, str(k)) for k, v in value.items()}
        if isinstance(value, list):
            return [self.data(v, key) for v in value]
        if isinstance(value, bool) or value is None:
            return value
        if isinstance(value, (int, float)):
            return "<seconds>" if TIME_KEYS.search(key) else value
        return self.text(value)

    def jsonish(self, raw):
        """Normalized text of `raw`: sorted pretty JSON when it parses, else the text with the same substitutions."""
        try:
            return json.dumps(self.data(json.loads(raw)), indent=2, sort_keys=True) + "\n"
        except ValueError:
            return self.text(raw)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def log_without_time(text):
    return "".join(line.split(",", 1)[1] + "\n" if "," in line else line + "\n" for line in text.splitlines())


def dump(rec, outdir):
    norm = Normalizer()
    norm.add_literal(sys.executable, "<python>")
    norm.add_literal(scenarios.helpers.ROOT, "<root>")
    folder = outdir / rec.name
    index = []
    for number, step in enumerate(rec.steps, 1):
        stem = "%02d-%s" % (number, step["name"])
        argv = " ".join(norm.text(a) for a in step["argv"])
        write(folder / (stem + ".exit"), "%d\n" % step["code"])
        write(folder / (stem + ".stdout"), norm.jsonish(step["stdout"]) if step["stdout"] else "")
        write(folder / (stem + ".stderr"), norm.text(step["stderr"]))
        index.append("%s exit=%s argv=%s" % (stem, step["code"], argv))
    for name in sorted(rec.files):
        write(folder / "files" / name.replace("/", "__"), norm.jsonish(rec.files[name]))
    facts = dict(rec.facts)
    log = facts.pop("log", None)
    if log is not None:
        write(folder / "log.txt", norm.text(log_without_time(log)))
    write(folder / "facts.json", json.dumps(norm.data(facts), indent=2, sort_keys=True) + "\n")
    write(folder / "index.txt", "\n".join(index) + "\n")
    return ["%s/%s" % (rec.name, line) for line in index]


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    outdir = Path(argv[0]).resolve()
    names = argv[1:] or list(DEFAULT)
    unknown = [n for n in names if n not in scenarios.SCENARIOS]
    if unknown:
        print("unknown scenario: %s (known: %s)" % (", ".join(unknown), ", ".join(sorted(scenarios.SCENARIOS))))
        return 2
    if outdir.exists() and any(outdir.iterdir()):
        print("refusing to write into a non-empty folder: %s" % outdir)
        return 2
    staging = Path(tempfile.mkdtemp(prefix="trace-capture-"))
    lines = []
    try:
        print("running %d scenarios, %d at a time ..." % (len(names), WORKERS), flush=True)
        scenarios.prefetch(names, WORKERS)
        for name in names:
            print("capturing %s ..." % name, flush=True)
            lines += dump(scenarios.get(name), staging)
        write(staging / "index.txt", "\n".join(lines) + "\n")
        outdir.parent.mkdir(parents=True, exist_ok=True)
        outdir.mkdir(exist_ok=True)
        for item in staging.iterdir():
            shutil.move(str(item), str(outdir / item.name))
    finally:
        scenarios.close()
        shutil.rmtree(str(staging), True)
    print("wrote %d steps for %d scenarios to %s" % (len(lines), len(names), outdir))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
