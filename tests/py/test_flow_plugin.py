"""The one plugin hook: an optional installed module `skywrights_flows` extends a mode's program. The core delivers
a feature the same without it."""

import importlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import helpers
from test_drive import Fixture

sys.path.insert(0, str(helpers.ROOT))
from skywrights.conductor import guards, interpreter
from skywrights.conductor.errors import Stop
from skywrights.plan import lint

STUB = '''
from dataclasses import replace
CALLS = []


def extend(program, mode):
    CALLS.append(mode)
    return replace(program, run_steps=program.run_steps + ({"id": "extra", "type": "command", "inputs": {}},))
'''


def conductor(mode="feature"):
    return SimpleNamespace(settings=SimpleNamespace(mode=mode))


class WithoutThePlugin(unittest.TestCase):
    def setUp(self):
        interpreter.plugin.cache_clear()
        self.addCleanup(interpreter.plugin.cache_clear)

    def test_a_full_fake_launcher_delivery_completes_with_no_plugin_installed(self):
        self.assertIsNone(importlib.util.find_spec(interpreter.PLUGIN))
        fx = Fixture(self)

        def run(*args):
            done = subprocess.run([sys.executable, "-m", "skywrights", "run", "--launcher", fx.fake(), *args],
                                  env=fx.env(), cwd=fx.repo.dir, stdin=subprocess.DEVNULL, capture_output=True,
                                  text=True, timeout=300)
            result = json.loads(done.stdout)
            self.assertEqual(result["exit_code"], done.returncode, done.stdout)
            return result

        digest = run("--plan", "plans/f", "--dry-run")["approval_digest"]
        done = run("--plan", "plans/f", "--approve", digest)
        self.assertEqual((done["exit_code"], done["status"], done["schema_version"]), (0, "completed", 1), done)

    def test_a_missing_module_is_looked_up_once(self):
        missing = ModuleNotFoundError("No module named 'skywrights_flows'", name="skywrights_flows")
        with mock.patch.object(interpreter.importlib, "import_module", side_effect=missing) as load:
            for _ in range(3):
                self.assertIsNone(interpreter.plugin())
                interpreter.program_for(conductor())
        load.assert_called_once_with("skywrights_flows")

    def test_a_failing_import_inside_the_plugin_is_not_hidden(self):
        broken = ModuleNotFoundError("No module named 'other'", name="other")
        with mock.patch.object(interpreter.importlib, "import_module", side_effect=broken):
            with self.assertRaises(ModuleNotFoundError):
                interpreter.program_for(conductor())


class WithAPlugin(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        Path(folder.name, interpreter.PLUGIN + ".py").write_text(STUB, encoding="utf-8")
        sys.path.insert(0, folder.name)
        self.addCleanup(sys.path.remove, folder.name)
        self.addCleanup(sys.modules.pop, interpreter.PLUGIN, None)
        interpreter.plugin.cache_clear()
        self.addCleanup(interpreter.plugin.cache_clear)

    def test_extend_gets_the_mode_program_and_its_result_is_the_program(self):
        plain = interpreter.compile_program(interpreter.block_modes_v3.mode_flow_v3("small"))
        program = interpreter.program_for(conductor("small"))
        self.assertEqual([s["id"] for s in program.run_steps], [s["id"] for s in plain.run_steps] + ["extra"])
        self.assertEqual(sys.modules[interpreter.PLUGIN].CALLS, ["small"])


class AFlowJsonIsNotRun(unittest.TestCase):
    def test_a_plan_with_a_flow_json_stops_the_conductor(self):
        with tempfile.TemporaryDirectory() as folder:
            plan = Path(folder) / "f"
            plan.mkdir()
            guards.refuse_flow_json(SimpleNamespace(plan=plan))
            (plan / "flow.json").write_text("{}", encoding="utf-8")
            with self.assertRaises(Stop) as err:
                guards.refuse_flow_json(SimpleNamespace(plan=plan))
        self.assertIn("flow.json is not run by the core", str(err.exception))

    def test_the_plan_lint_names_it(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(lint.flow_problems("plans/f", cwd=folder), ([], []))
            (Path(folder) / "plans" / "f").mkdir(parents=True)
            (Path(folder) / "plans" / "f" / "flow.json").write_text("{}", encoding="utf-8")
            errors, warnings = lint.flow_problems("plans/f", cwd=folder)
        self.assertEqual(warnings, [])
        self.assertIn("the core runs no user flow", errors[0])


if __name__ == "__main__":
    unittest.main()
