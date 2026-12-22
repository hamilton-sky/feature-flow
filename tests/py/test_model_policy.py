"""Exercise real role definitions, model command lines, handoff state and a repeated check failure."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import helpers
from helpers import ROOT
import test_story_drive
from test_drive import Fixture
import test_run_drive

sys.path.insert(0, str(ROOT))
from skywrights.commands import drive_spawn, launch, model_metrics, model_policy, retro
from skywrights.plan import commands


class Routing(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.top = Path(tmp.name)

    def test_all_bundled_roles_get_the_same_assignment_as_the_preview(self):
        agents = {p.stem for p in (ROOT / "agents").glob("*.md")}
        self.assertEqual(agents, set(model_policy.ROLES))
        for provider, flag in (("claude", "--model"), ("codex", "-m")):
            launcher = launch.get(provider)
            launcher.router = model_policy.Router(provider, {})
            assignments = launcher.router.describe()["agents"]
            for agent in agents:
                with self.subTest(provider=provider, agent=agent):
                    choice = assignments[agent]
                    argv = launcher.command(agent, "prompt", ROOT, self.top / "reply")
                    self.assertEqual(argv[argv.index(flag) + 1], choice["model"])
                    self.assertNotRegex(choice["model"], "opus|astra")
                    if agent in ("flow-scout", "flow-web"):
                        self.assertIn(choice["model"], ("haiku", "gpt-6-luna"))
                    elif agent in ("ticket-builder", "ticket-reviewer", "flow-tester", "flow-helper", "flow-review-helper"):
                        self.assertEqual(choice["effort"], "medium")
                    else:
                        self.assertEqual(choice["effort"], "high")
                    if provider == "codex":
                        self.assertIn('model_reasoning_effort="%s"' % choice["effort"], argv)
                    else:
                        self.assertEqual(json.loads(argv[argv.index("--agents")+1])[agent]["model"], choice["model"])

    def test_precedence_and_legacy_decider(self):
        shared = commands.project(self.top)
        shared.parent.mkdir()
        shared.write_text("Model policy: quality\n")
        local = self.top / "plans/f/commands.md"
        local.parent.mkdir(parents=True)
        choose = lambda env: model_policy.for_feature("claude", self.top, "f", helpers.pack(env))
        self.assertEqual(choose({}).choice("planner").model, "opus")
        local.write_text("Model policy: economy\n")
        self.assertEqual(choose({}).choice("builder").effort, "low")
        env = dict(model_policy="balanced", model_tiers="standard=s2,smart=s3",
                   SKYWRIGHTS_MODELS="reviewer=r,decider=d,planner=p")
        router = choose(env)
        self.assertEqual(router.policy, "balanced")
        self.assertEqual([router.choice(a).model for a in ("builder", "tester", "reviewer", "feature-planner",
                                                            "plan-reviewer", "flow-po")], ["s2", "s2", "r", "p", "d", "s3"])
        local.write_text("Model policy: quality\nModel policy: balanced\n")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            choose(env)

    def test_discovery_selects_latest_visible_supported_family_by_numeric_version(self):
        rows = [{"slug": "gpt-6-luna"}, {"slug": "gpt-7.9-sol"}, {"slug": "gpt-7.10-sol"},
                {"slug": "gpt-8-sol", "visibility": "hide"}, {"slug": "gpt-9-sol", "supported_in_api": False},
                {"slug": "gpt-10-sol", "supported_reasoning_levels": [{"effort": "low"}]}, {"slug": "gpt-8-astra"}]
        (self.top / "models_cache.json").write_text(json.dumps(dict(models=rows)))
        env = {"CODEX_HOME": str(self.top)}
        router = model_policy.for_feature("codex", self.top, None, helpers.pack(env))
        self.assertEqual(router.choice("flow-architect").model, "gpt-7.10-sol")
        self.assertEqual(router.inventory, "local catalog")
        env["model_policy"] = "quality"
        self.assertEqual(model_policy.for_feature("codex", self.top, None, helpers.pack(env)).choice("planner").model, "gpt-8-astra")
        env["available_models"] = "gpt-6-luna,gpt-7.9-sol"
        with self.assertRaisesRegex(ValueError, "astra"):
            model_policy.for_feature("codex", self.top, None, helpers.pack(env))

    def test_invalid_config_and_missing_models_fail_closed(self):
        for env in (dict(model_policy="invalid"), dict(model_escalation="always"),
                    dict(available_models="gpt-6-luna,gpt-6-astra"),
                    dict(model_tiers="smart=default"), dict(SKYWRIGHTS_MODELS="builder=--help"),
                    dict(SKYWRIGHTS_MODELS="builder=a,builder=b"), dict(SKYWRIGHTS_MODELS="builder=x\nINJECT"),
                    dict(available_models="gpt-6-luna,gpt-6.2-sol", SKYWRIGHTS_MODELS="tester=other")):
            with self.subTest(env=env), self.assertRaises(ValueError):
                model_policy.Router("codex", helpers.pack(env))
        (self.top / "models_cache.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "catalog"):
            model_policy.for_feature("codex", self.top, None, helpers.pack({"CODEX_HOME": str(self.top)}))

    def test_custom_provider_needs_explicit_models(self):
        env = {"model_provider": "other"}
        with self.assertRaises(ValueError):
            model_policy.Router("subagent", helpers.pack(env))
        env["model_tiers"] = "lightweight=small,standard=normal,smart=large"
        router = model_policy.Router("subagent", helpers.pack(env))
        self.assertEqual(router.choice("flow-architect").model, "large")
        self.assertEqual(router.choice("ticket-builder").model, "normal")

    def test_pending_spawn_records_provider_and_prevents_model_switch(self):
        agent = launch.get("subagent")
        agent.router = model_policy.Router("subagent", helpers.pack({"model_provider": "codex"}))
        text = drive_spawn.hand_out(self.top, "f", "digest", "build", "BUILD x 01 y",
                                    [("ticket-builder", "do this")], agent)
        self.assertIn("(model gpt-6.2-sol) (effort medium)", text)
        record = json.loads(drive_spawn.pending_path(self.top, "f").read_text())
        self.assertEqual(record["agents"][0]["tier"], "standard")
        agent.router = model_policy.Router("subagent", helpers.pack({}))
        with self.assertRaisesRegex(drive_spawn.Handback, "pending model assignment"):
            drive_spawn.pick_up(self.top, self.top, "f", "digest", lambda line: None, agent)

    def test_provider_usage_is_distinct_from_requested_and_redacted(self):
        records = []
        agent = launch.get("codex")
        agent.router = model_policy.Router("codex", helpers.pack({}))
        call = model_metrics.start(records, agent, "ticket-builder", "02")
        stdout = '{"type":"turn.completed","usage":{"input_tokens":120,"output_tokens":42}}\n'
        model_metrics.finish(call, agent, "ticket-builder", subprocess.CompletedProcess([], 0, stdout), self.top, "f", "drive")
        self.assertEqual(records[0]["tokens"], 162)
        self.assertEqual(records[0]["observed"], "unknown")
        agent = launch.get("claude")
        agent.router = model_policy.Router("claude", helpers.pack({}))
        call = model_metrics.start(records, agent, "flow-po")
        data = dict(total_cost_usd=0.05, modelUsage={"claude-sonnet-4-6": {}}, usage=dict(input_tokens=8))
        model_metrics.finish(call, agent, "flow-po", subprocess.CompletedProcess([], 0, json.dumps(data)), self.top, "f", "run")
        records.append(dict(records[0], provider="secret", requested="secret", observed="secret", private="secret"))
        report = retro.summary("f", {"model_usage": records})
        self.assertEqual(report["model_usage"][1]["cost_usd"], 0.05)
        self.assertIn("claude-sonnet-4-6", retro.render(report, "markdown"))
        self.assertNotIn("secret", retro.render(report, "json"))

    def test_models_command_is_read_only(self):
        env = helpers.clean_environ()
        env.update(PYTHONPATH=str(ROOT), available_models="gpt-6-luna,gpt-6.2-sol")
        out = subprocess.check_output([sys.executable, "-m", "skywrights", "retro", "demo", "--models",
                                       "--role", "planner", "--launcher", "codex"], env=helpers.pack(env), cwd=self.top)
        self.assertEqual(json.loads(out)["agents"]["planner"]["effort"], "high")
        self.assertFalse((self.top / ".skywrights").exists())


class Recovery(unittest.TestCase):
    invoke = test_run_drive.RunDrive.invoke

    def test_resume_preserves_approved_choices_and_metrics(self):
        fx = Fixture(self, tickets_per_session="1", scouts="off", model_policy="economy")
        plan = ("--plan", "plans/f")
        preview = self.invoke(fx, 0, *plan, "--dry-run")
        first = self.invoke(fx, 15, *plan, "--approve", preview["approval_digest"])
        self.assertEqual(first["model_usage"][0]["effort"], "low")
        calls = fx.counts()
        fx.extra["model_policy"] = "quality"
        self.assertIn("model policy", self.invoke(fx, 12, "--resume", "f")["reason"])
        self.assertEqual(fx.counts(), calls)
        fx.extra["model_policy"] = "economy"
        self.assertEqual(self.invoke(fx, 0, "--resume", "f")["status"], "completed")
        report = json.loads(fx.read(".skywrights/state/reports/f.json"))
        self.assertEqual(report["model_policy"], "economy")
        self.assertTrue(report["model_usage"])

    def test_second_failed_check_gets_advice_then_same_builder_role(self):
        d = test_story_drive.StoryDrive("setup")
        self.addCleanup(d.doCleanups)
        d.setup([("s1", [])] * 2, depths=[("s1", "light")], model_escalation="advisor")
        d.advance(1)
        d.finish(1, "quickbad.txt")
        d.advance(1)
        d.finish(1, "quickbad.txt")
        line = d.flow("next")[1]
        self.assertTrue(line.startswith("ASK tester "), line)
        self.assertIn("Diagnose repeated verification", d.flow("prompt")[1])
        d.reply.write_text("## Answer\n\nFix the writer.\n\nANSWER: GIVEN\n", encoding="utf-8")
        self.assertEqual(d.flow("verdict", str(d.reply))[0], 0)
        d.advance(1)
        self.assertEqual(d.repo.log().count("MODEL-ESCALATION"), 1)
        self.assertIn("Status: open", d.repo.path(d.paths[2]).read_text(encoding="utf-8"))
