"""Settings: the run settings read once into a frozen dataclass, and MODE_RULES, the one table of which modes
may run together, each row a condition and the STOP text it raises (or none)."""

import dataclasses
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import helpers

sys.path.insert(0, str(helpers.ROOT))
from skywrights.infra import envvars
from skywrights.conductor.errors import Stop  # the package under test, from this checkout
from skywrights.conductor.settings import MAX_BATCH, MAX_LANES, MODE_RULES, Settings, mode_ok

TOP = Path("/repo")
GOOD = {"lanes": 1, "relay": False, "cwd": TOP, "top": TOP, "driver": "", "fast": "",
        "size": 3, "fast_mode": True, "gate_on": True}


class ModeRules(unittest.TestCase):
    # (rule, facts that differ from GOOD, the exact STOP text, or None for no STOP, or "" when the rule holds)
    ROWS = (
        ("lanes_range", {"lanes": 1}, ""),
        ("lanes_range", {"lanes": MAX_LANES}, ""),
        ("lanes_range", {"lanes": 9}, "lanes must be 1 to 4, not 9"),
        ("lanes_range", {"lanes": 0}, "lanes must be 1 to 4, not 0"),
        ("lanes_relay", {"lanes": 2, "relay": True},
         "relay hands off after every phase, which lanes cannot do. drop one of them"),
        ("lanes_relay", {"lanes": 1, "relay": True}, ""),
        ("lanes_relay", {"lanes": 2}, ""),
        ("lanes_top", {"lanes": 2, "cwd": TOP / "sub"},
         "run the conductor from the top of the repo (%s) to use lanes" % TOP),
        ("lanes_top", {"lanes": 1, "cwd": TOP / "sub"}, ""),
        ("lanes_top", {"lanes": 2}, ""),
        ("driver", {"driver": "robot"}, "driver must be person or agent, not robot"),
        ("driver", {"driver": ""}, ""),
        ("driver", {"driver": "person"}, ""),
        ("driver", {"driver": "agent"}, ""),
        ("fast", {"fast": "2"}, "fast must be 1 or 0, not 2"),
        ("fast", {"fast": ""}, ""),
        ("fast", {"fast": "0"}, ""),
        ("fast", {"fast": "1"}, ""),
        ("batch", {}, ""),
        ("batch", {"size": 1}, None),
        ("batch", {"fast_mode": False}, None),
        ("batch", {"gate_on": False}, None),
        ("batch", {"relay": True}, None),
        ("batch", {"lanes": 2}, None),
        ("stories_lanes", {"stories": True, "lanes": 2},
         "a single story needs one lane: commands.md's Lanes: above 1 cannot be "
         "used with it. drop the lanes or the Story: lines"),
        ("stories_lanes", {"stories": True, "lanes": 1}, ""),
        ("stories_lanes", {"stories": False, "lanes": 2}, ""),
        ("stories_lanes", {"lanes": 2}, ""),
        ("stories_relay", {"stories": True, "relay": True},
         "relay hands off after every phase, which a story's one build cannot do. drop relay or the "
         "Story: lines"),
        ("stories_relay", {"stories": False, "relay": True}, ""),
        ("stories_relay", {"stories": True}, ""),
    )

    def test_the_table_has_the_eight_rules(self):
        self.assertEqual([rule.name for rule in MODE_RULES],
                         ["lanes_range", "lanes_relay", "lanes_top", "driver", "fast", "batch", "stories_lanes",
                          "stories_relay"])
        self.assertEqual([rule.stop is None for rule in MODE_RULES], [False] * 5 + [True, False, False])

    def test_each_row_gives_its_condition_and_stop_text(self):
        for name, change, want in self.ROWS:
            facts = dict(GOOD, **change)
            with self.subTest(rule=name, facts=change):
                if want == "":
                    self.assertTrue(mode_ok(name, **facts))
                elif want is None:
                    self.assertFalse(mode_ok(name, **facts))
                else:
                    with self.assertRaises(Stop) as caught:
                        mode_ok(name, **facts)
                    self.assertEqual(str(caught.exception), want)

    def test_an_unknown_rule_is_a_programming_error(self):
        with self.assertRaises(KeyError):
            mode_ok("nope", **GOOD)


class SettingsLoad(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.dir))

    def load(self, **settings):
        """Settings.load over an environment whose private channel holds settings; the SKYWRIGHTS_* names stay variables."""
        settings.setdefault("dir", str(self.dir))
        env = {k: settings.pop(k) for k in list(settings) if k.startswith("SKYWRIGHTS_")}
        envvars.store(settings, env)
        return Settings.load("f", env), env

    def test_settings_are_frozen(self):
        settings, _ = self.load()
        with self.assertRaises(dataclasses.FrozenInstanceError):
            settings.max_retries = 9
        with self.assertRaises(dataclasses.FrozenInstanceError):
            settings.per_session = 0

    def test_the_defaults(self):
        s, _ = self.load()
        self.assertEqual((s.root, s.profile, s.max_retries, s.max_rounds, s.gate_timeout, s.gate_on, s.per_session,
                          s.small_files, s.small_lines, s.batch_size, s.scouts_on, s.relay, s.invoke),
                         (self.dir, "", 2, 3, 30, True, 4, 3, 60, MAX_BATCH, True, False, "/skywrights"))
        self.assertEqual(Settings.load("f", {}).root, Path("plans"))

    def test_the_values_it_reads(self):
        s, _ = self.load(max_retries="5", max_review_rounds="6", gate_timeout="7",
                         tickets_per_session="2", small_files="1", small_lines="0", batch="9",
                         scouts="off", relay="1", invoke="$skywrights")
        self.assertEqual((s.max_retries, s.max_rounds, s.gate_timeout, s.gate_on, s.per_session, s.small_files,
                          s.small_lines, s.batch_size, s.scouts_on, s.relay, s.invoke),
                         (5, 6, 7, True, 2, 1, 0, MAX_BATCH, False, True, "$skywrights"))
        self.assertEqual(self.load(batch="3")[0].batch_size, 3)

    def test_the_profile_comes_from_commands_md_and_fills_the_environment(self):
        (self.dir / "f").mkdir()
        (self.dir / "f" / "commands.md").write_text("Profile: fast\n", encoding="utf-8")
        s, env = self.load()
        self.assertEqual(s.profile, "fast")
        self.assertEqual((s.per_session, s.scouts_on), (6, False))
        self.assertEqual(envvars.get("fast", environ=env), "1")  # filled for the code that reads it later, as before

    def test_the_agent_driver_has_no_session_limit_unless_it_set_one(self):
        self.assertEqual(self.load()[0].session_limit("person"), 4)
        self.assertEqual(self.load()[0].session_limit("agent"), 0)
        self.assertEqual(self.load(SKYWRIGHTS_MODE="small")[0].session_limit("agent"), 0)  # a profile's 6 does not count
        self.assertEqual(self.load(SKYWRIGHTS_MODE="small")[0].session_limit("person"), 6)
        self.assertEqual(self.load(tickets_per_session="2")[0].session_limit("agent"), 2)

    def test_a_bad_whole_number_stops_with_todays_text(self):
        with self.assertRaises(Stop) as caught:
            self.load(small_files="many")
        self.assertEqual(str(caught.exception), "the small_files setting must be a whole number, not many")

    def test_settings_does_not_read_flow_lanes(self):
        s, _ = self.load(lanes="x", driver="robot", fast="2")  # only start checks these
        self.assertEqual(s.max_retries, 2)

    def test_two_bad_values_give_the_first_stop_in_todays_order(self):
        cases = (
            ({"SKYWRIGHTS_MODE": "bogus", "max_retries": "x"}, "the mode must be fix, small, feature, careful, explore, not bogus"),
            ({"small_lines": "y", "max_retries": "x"}, "the max_retries setting must be a whole number, not x"),
            ({"small_lines": "y", "gate_timeout": "z"}, "the gate_timeout setting must be a whole number, not z"),
            ({"batch": "b", "tickets_per_session": "t"},
             "the tickets_per_session setting must be a whole number, not t"),
        )
        for env, want in cases:
            with self.subTest(env=env):
                with self.assertRaises(Stop) as caught:
                    self.load(**env)
                self.assertEqual(str(caught.exception), want)


if __name__ == "__main__":
    unittest.main()
