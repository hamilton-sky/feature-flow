"""The plan's width (lanes.plan_width, flow-status.py --width): how many tickets can build at once, worked out from
their Touches:, Level: and Blocked by: lines the way the lanes lease them, and why the others wait."""

import io
import os
import sys
import tempfile
import unittest
from itertools import combinations
from pathlib import Path
from unittest.mock import patch

import helpers

sys.path.insert(0, str(helpers.ROOT))
from feature_flow.conductor import lanes  # the modules under test, from this checkout
from feature_flow.plan import status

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


class Width(unittest.TestCase):
    def test_repeated_footprints_only_compete_once_per_wave(self):
        info = {n: (["src/%d.py" % (n % 3)], 1) for n in range(120)}
        with patch.object(lanes, "why_apart", wraps=lanes.why_apart) as compared:
            self.assertEqual(lanes.choose(list(info), info, [], 4), [0, 1, 2])
        self.assertLess(compared.call_count, 10)

    def test_first_and_subsequent_leases_match_exhaustive_search_on_five_tickets(self):
        # One shared filename per edge represents every possible five-ticket conflict graph.
        nodes = range(5)
        pairs = list(combinations(nodes, 2))
        for mask in range(1 << len(pairs)):
            conflicts = {pair for i, pair in enumerate(pairs) if mask & (1 << i)}
            info = {n: (["t%d" % n] + ["file%d_%d" % edge for edge in conflicts if n in edge], 2)
                    for n in nodes}
            for held in ((), (0,)):
                ready = [n for n in nodes if n not in held]
                running = [info[n] for n in held]
                for free in range(1, 5 - len(held)):
                    expected = next(list(group) for size in range(free, -1, -1)
                                    for group in combinations(ready, size)
                                    if all(pair not in conflicts for pair in combinations(held + group, 2)))
                    actual = lanes.choose(ready, info, [], free, running)
                    self.assertEqual(actual, expected, (mask, held, free))
                    if actual:
                        rest = [n for n in ready if n != actual[0]]
                        following = lanes.choose(rest, info, [], free - 1, running + [info[actual[0]]])
                        self.assertEqual(following, expected[1:], (mask, held, free))

    def test_level_3_tickets_in_one_folder_run_one_after_the_other(self):
        items = [(n, [t], lvl, [], False) for n, (_, lvl, t, _, _) in CSV.items()]
        wide, waits = lanes.plan_width(items)
        self.assertEqual(wide, 4)  # 01, 02, 03 and 05 first: 04 waits for 03, 06 for a free lane
        self.assertIn((4, 3, "level 3 shares the folder app/"), waits)

    def test_only_distinct_test_modules_may_share_the_top_level_test_folder(self):
        a = (["benchmarks/", "tests/py/test_launch.py"], 3)
        b = (["feature_flow/", "tests/py/test_health.py", "tests/dashboard.test.js"], 3)
        self.assertTrue(lanes.side_by_side(a, [b], []))
        self.assertEqual(lanes.why_apart(a, b, []), "")
        self.assertEqual(lanes.plan_width([(1, *a, [], False), (2, *b, [], False)]), (2, []))
        self.assertFalse(lanes.side_by_side(a, [b], ["tests/py/"]))
        for other in ("tests/", "tests/py/test_launch.py", "tests/py/test_LAUNCH.py", "tests/conftest.py",
                      "tests/py/helpers.py", "tests/*.py", "tests/test_*.py", "tests/../test_misc.py",
                      "tests/fixtures/data.json", "tests/sample.test.js/", "tests/py/test_other.py/"):
            with self.subTest(other=other):
                self.assertFalse(lanes.side_by_side(a, [([other], 2)], []))
                self.assertTrue(lanes.why_apart(a, ([other], 2), []))
        same_source = (["benchmarks/other.py", "tests/py/test_second.py"], 3)
        self.assertFalse(lanes.side_by_side(a, [same_source], []))
        self.assertEqual(lanes.why_apart(a, same_source, []), "both touch benchmarks/other.py")

    def test_blockers_overlaps_shared_and_no_touches_narrow_it(self):
        items = [(1, ["src/a.py"], 1, [], False), (2, ["src/a.py"], 1, [], False), (3, ["src/b.py"], 1, [1], False),
                 (4, None, 1, [], False), (5, ["docs/"], 1, [], True)]
        wide, waits = lanes.plan_width(items)
        self.assertEqual(wide, 2)  # then 02 beside 03, once 01 is done
        self.assertEqual(waits[0], (2, 1, "both touch src/a.py"))
        self.assertIn((4, 1, "it has no Touches: line"), waits)
        self.assertEqual(lanes.plan_width([(1, ["a/"], 1, [], False), (2, ["b/"], 1, [], False)], ["b/x"])[1],
                         [(2, 1, "it touches a Shared: path")])
        self.assertEqual(lanes.plan_width([(n, ["d%d/" % n], 1, [], False) for n in range(1, 8)])[0], 4)  # the cap
        self.assertEqual(lanes.plan_width([])[0], 0)


class Command(unittest.TestCase):
    def test_flow_status_width_prints_the_width_and_the_waits(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_plan(tmp, CSV)
            out, err = io.StringIO(), io.StringIO()
            self.assertEqual(status.run(["csv", "--width"], out, err, cwd=tmp), 0, err.getvalue())
            self.assertTrue(out.getvalue().startswith("up to 4 tickets can build at once\n"), out.getvalue())
            self.assertIn("  04 waits for 03: level 3 shares the folder app/\n", out.getvalue())

    def test_resolved_tickets_and_the_shared_line_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_plan(tmp, {1: ("a", 1, "src/a/", "", "resolved"), 2: ("b", 1, "src/b/", "", "open"),
                             3: ("c", 1, "lib/", "", "open")}, shared="lib/")
            out, err = io.StringIO(), io.StringIO()
            status.run(["csv", "--width"], out, err, cwd=tmp)
            self.assertEqual(out.getvalue(), "up to 1 ticket can build at once\n"
                             "2 ready, 1 compatible, 1 starting: 02 (no Lanes setting, default 1)\n"
                             "Plan conflicts at full width\n  03 waits for 02: it touches a Shared: path\n")

    def test_inter_story_level_three_wait_explains_file_independence_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_plan(tmp, {1: ("first", 3, "app/a.txt", "", "open"),
                             2: ("second", 3, "app/b.txt", "", "open")})
            folder = Path(tmp) / "plans/csv"
            (folder / "commands.md").write_text("Lanes: 2\nStory first: strict\nStory second: strict\n")
            for path in (folder / "tasks").iterdir():
                path.write_text(path.read_text().replace("Level:", "Story: %s\nLevel:" % path.stem[3:]))
            out = io.StringIO()
            self.assertEqual(status.run(["csv", "--width"], out, io.StringIO(), cwd=tmp), 0)
            self.assertIn("2 ready, 1 compatible, 1 starting", out.getvalue())
            self.assertIn("02 waits for 01: level 3 shares the folder app/", out.getvalue())
            self.assertIn("even when individual files differ", out.getvalue())

    def test_settings_and_occupied_lanes_are_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_plan(tmp, CSV)
            commands = Path(tmp) / "plans/csv/commands.md"
            commands.write_text("Lanes: auto\nMode: careful\n")

            def preview(**env):
                out = io.StringIO()
                with patch.dict(os.environ, env):
                    self.assertEqual(status.run(["csv", "--width"], out, io.StringIO(), cwd=tmp), 0)
                return out.getvalue()

            self.assertIn("2 starting: 01, 02 (auto, careful limit 2)", preview())
            self.assertIn("1 starting: 01 (relay mode)", preview(FLOW_RELAY="1"))
            self.assertIn("1 starting: 01 (FLOW_LANES=1)", preview(FLOW_LANES="1"))
            self.assertIn("0 starting: none (cannot start:", preview(FLOW_LANES="9"))
            self.assertFalse((Path(tmp) / ".feature-flow").exists())
            saved = Path(tmp) / ".feature-flow/state/flow-csv.state"
            saved.parent.mkdir(parents=True)
            held = "lanes=2\nL1.phase=review\nL1.num=01\n"
            saved.write_text(held)
            self.assertIn("5 ready, 4 compatible, 1 starting: 02 (resuming occupied lanes, 1 occupied)", preview())
            self.assertEqual(saved.read_text(), held)
            # Lane 1 can hold ticket 2. The preview must exclude that ticket, not the lane number.
            saved.write_text(held.replace("num=01", "num=02"))
            self.assertIn("1 starting: 01 (resuming occupied lanes, 1 occupied)", preview())

    def test_review_and_conversion_raise_footprints_just_like_the_lease(self):
        for header in ("Review: full", "Type: convert"):
            with self.subTest(header=header), tempfile.TemporaryDirectory() as tmp:
                write_plan(tmp, {n: CSV[n] for n in (1, 2)})
                path = Path(tmp) / "plans/csv/tasks/01-model.md"
                path.write_text(path.read_text().replace("Level: 2", "Level: 2\n" + header))
                out = io.StringIO()
                status.run(["csv", "--width"], out, io.StringIO(), cwd=tmp)
                self.assertIn("02 waits for 01: level 3 shares the folder src/", out.getvalue())


if __name__ == "__main__":
    unittest.main()
