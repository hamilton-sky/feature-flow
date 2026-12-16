"""Offline scheduling replay. Uses synthetic plans in a temporary folder and never starts workers."""
import json
import sys
import tempfile
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from feature_flow.plan import status, tickets

TASKS = (("benchmarks/run.py", ""), ("feature_flow/gate.py", ""), ("feature_flow/view.py", ""),
         ("ui/watch.js", "03"), ("README.md", "01"), ("verification/", "01, 02, 03, 04, 05"))
CASES = (("1", True), ("auto", True), ("auto", False), ("4", False))


def replay():
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        plan = Path(tmp) / "plans" / "replay"
        folder = plan / "tasks"
        folder.mkdir(parents=True)
        commands = plan / "commands.md"
        for count, story in CASES:
            commands.write_text("Mode: feature\nLanes: %s\nTest: true\n%s" %
                                (count, "Story ui: strict\n" if story else ""), encoding="utf-8")
            for i, (path, deps) in enumerate(TASKS, 1):
                (folder / ("%02d-work.md" % i)).write_text(
                    "# Ticket %02d\nStatus: open\nLevel: 3\nTouches: %s, tests/test_%d.py\nBlocked by: %s\n%s" %
                    (i, path, i, deps, "Story: ui\n" if story and 2 <= i <= 4 else ""), encoding="utf-8")
            graph = tickets.Graph(tickets.ticket_files(str(folder)))
            wide, waits = status.width_of(graph, commands)
            ready, compatible, starts, reason = status.schedule(graph, commands, tmp, wide, env={})
            rows.append(dict(lanes=count, story=story, ready=len(ready), compatible=len(compatible),
                             starts=[graph.lab[n] for n in starts], reason=reason,
                             waits=["%s waits for %s: %s" % (graph.lab[n], graph.lab[m], why)
                                    for n, m, why in waits]))
    return rows


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
