"""Inspect the same saved run through both public dashboard commands."""

import json
import os
from html.parser import HTMLParser
from pathlib import Path
import re
import subprocess
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tests/py"))
import helpers
import test_block_progress as progress
import test_block_views_v2 as v2
from test_view import data_of
from feature_flow.infra.block_evidence import KEY, encode

GRAPH = [sys.executable, ROOT / "scripts/flow-view.py", "f", "--no-open"]
COMPLETE = r"(?i)\b(feature|run|build) (?:is )?(?:complete[! .]?|done|successful)\b"


class Panel(HTMLParser):
    """Collect the Build panel's text independently of styling or layout."""

    def __init__(self, page):
        super().__init__()
        self.depth = 0
        self.words = []
        self.feed(page)

    def handle_starttag(self, tag, attrs):
        if tag == "section" and (self.depth or dict(attrs).get("data-step") == "Build"):
            self.depth += 1

    def handle_endtag(self, tag):
        if tag == "section" and self.depth:
            self.depth -= 1

    def handle_data(self, data):
        if self.depth:
            self.words.extend(data.split())


class Activity(unittest.TestCase):
    def setUp(self):
        self.repo = helpers.Repo(tickets=(("01-a", "Export rows", "—"), ("02-b", "Retry", "—")), local=False)
        self.addCleanup(self.repo.close)
        self.saved = progress.BlockProgress()
        self.saved.repo = self.repo
        self.saved.path = self.repo.path(".feature-flow/state/flow-f.state")
        self.graph = self.repo.path("graph.html")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("FLOW_")}
        self.env.update(PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1", FLOW_WATCH_SECONDS="0.5")

    def close_tickets(self):
        for slug in ("01-a", "02-b"):
            self.repo.resolve(f"plans/f/tasks/{slug}.md")

    def checkpoint(self, status):
        checkpoint = self.saved.checkpoint()
        check = checkpoint["checks"][0]
        check["status"] = status
        attempt = check["attempts"][0]
        attempt["status"] = status
        if status == "failed":
            check["evidence"]["exit_code"] = 1
        elif status in ("pending", "running"):
            check["evidence"] = attempt["evidence"] = None
            if status == "pending":
                check["attempts"] = []
        return checkpoint

    def complete(self):
        checkpoint = self.checkpoint("passed")
        checkpoint["next_action"] = "Feature complete."
        self.saved.record({KEY: encode(checkpoint), "phase": "", "owner": "", "done": "2"})

    def render(self, *args):
        result = subprocess.run(
            [*GRAPH, "--out", self.graph, *args], cwd=self.repo.dir, env=self.env,
            capture_output=True, text=True, timeout=20,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return data_of(self.graph)

    def assert_panel(self, page, activity):
        text = " ".join(Panel(page).words).casefold()
        for key in ("now", "why", "next"):
            self.assertRegex(text, rf"\b{key}\b")
            self.assertIn(" ".join(activity[key].split()).casefold(), text)
        for lane in activity["lanes"]:
            self.assertIn(" ".join(lane.split()).casefold(), text)

    def both(self):
        page = self.saved.page()
        activity = self.render().get("activity")
        self.assertIsInstance(activity, dict, "graph needs a live activity summary")
        for key in ("now", "why", "next"):
            self.assertIsInstance(activity.get(key), str)
            self.assertTrue(activity[key].strip())
        self.assertIsInstance(activity.get("lanes"), list)
        self.assertTrue(all(isinstance(line, str) and line.strip() for line in activity["lanes"]))
        self.assert_panel(page, activity)
        return activity

    # On an accepted plan the Build tab and graph show the same prominent current activity, reason and next action. They distinguish a builder, reviewer or final review, a human question, an outstanding decision or change, an active or failed check and completed work. Include ticket number and title when available and identify each active lane. Human attention or failure stays visible alongside routine activity.
    def test_local_build_server_and_graph_present_the_same_reviewer(self):
        self.saved.record({KEY: encode(self.checkpoint("passed")), "phase": "review", "num": "02"})
        output = self.repo.path("served")
        document = output / "index.html"
        command = [sys.executable, "-m", "feature_flow", "brainstorm-page", "f", "--serve", output, "--port", "0"]
        with subprocess.Popen(command, cwd=self.repo.dir, env=self.env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True) as server:
            try:
                deadline = time.monotonic() + 15
                while time.monotonic() < deadline and server.poll() is None and not document.is_file():
                    time.sleep(0.05)
                self.assertTrue(document.is_file(), "missing locally served Build page")
                activity = self.render().get("activity")
                self.assertIsInstance(activity, dict, "graph needs the current reviewer")
                self.assertRegex(activity["now"], r"(?i)review")
                self.assertIn("Retry", str(activity))
                self.assert_panel(document.read_text(encoding="utf-8"), activity)
            finally:
                if server.poll() is None:
                    server.terminate()
                    server.wait(timeout=5)

    # On an accepted plan the Build tab and graph show the same prominent current activity, reason and next action. They distinguish a builder, reviewer or final review, a human question, an outstanding decision or change, an active or failed check and completed work. Include ticket number and title when available and identify each active lane. Human attention or failure stays visible alongside routine activity.
    def test_builder_is_current_even_with_a_future_pending_check(self):
        checkpoint = self.checkpoint("pending")
        checkpoint["checks"][0]["ticket"] = "02"
        self.saved.record({KEY: encode(checkpoint), "phase": "build", "num": "01"})
        activity = self.both()
        self.assertRegex(activity["now"], r"(?i)build|implement")
        self.assertIn("01", str(activity))
        self.assertIn("Export rows", str(activity))

    # On an accepted plan the Build tab and graph show the same prominent current activity, reason and next action. They distinguish a builder, reviewer or final review, a human question, an outstanding decision or change, an active or failed check and completed work. Include ticket number and title when available and identify each active lane. Human attention or failure stays visible alongside routine activity.
    def test_lanes_identify_work_and_surface_a_human_question(self):
        run = {KEY: encode(self.checkpoint("passed")), "L1.phase": "build", "L1.num": "01",
               "L2.phase": "review", "L2.num": "02"}
        self.saved.record(run)
        lanes = self.both()["lanes"]
        for number, ticket, title, work in ((1, "01", "Export rows", "build"), (2, "02", "Retry", "review")):
            self.assertTrue(any(re.search(rf"(?i)\b(?:l(?:ane)?\s*)?{number}\b", line) and
                                ticket in line and title in line and work in line.lower() for line in lanes), lanes)
        self.saved.record({**run, "L2.block_wait_user": "1"})
        question = self.both()
        self.assertRegex(question["now"], r"(?i)user|human|question|answer|input|you")
        self.assertRegex(question["next"], r"(?i)answer|reply|respond|consult")
        self.assertIn("Retry", str(question))
        self.assertIn("Export rows", str(question))

    # On an accepted plan the Build tab and graph show the same prominent current activity, reason and next action. They distinguish a builder, reviewer or final review, a human question, an outstanding decision or change, an active or failed check and completed work. Include ticket number and title when available and identify each active lane. Human attention or failure stays visible alongside routine activity.
    def test_outstanding_decision_and_change(self):
        fixture = v2.Views()
        fixture.repo = self.repo
        record = fixture.checkpoint(2)
        change = record["changes"].pop()
        self.saved.record({KEY: encode(record)})
        decision = self.both()
        self.assertRegex(decision["now"], r"(?i)decid|decision|choice|choos")
        record["changes"].append(change)
        record["pending"] = []
        self.saved.record({KEY: encode(record)})
        approval = self.both()
        self.assertRegex(approval["now"], r"(?i)chang|approv|propos")
        self.assertRegex(approval["next"], r"(?i)approv|discard|review|inspect|decid")

    # On an accepted plan the Build tab and graph show the same prominent current activity, reason and next action. They distinguish a builder, reviewer or final review, a human question, an outstanding decision or change, an active or failed check and completed work. Include ticket number and title when available and identify each active lane. Human attention or failure stays visible alongside routine activity.
    def test_active_check_and_visible_failure_alongside_a_builder(self):
        self.saved.record({KEY: encode(self.checkpoint("running"))})
        self.assertRegex(self.both()["now"], r"(?i)check|compat|verif|running")
        self.saved.record({KEY: encode(self.checkpoint("failed")), "L1.phase": "build", "L1.num": "02"})
        activity = self.both()
        self.assertRegex(str(activity), r"(?i)fail|error|unsuccessful")
        self.assertIn("Retry", str(activity))
        self.assertNotIn("compatibility passed", str(activity))

    # Missing evidence gives a clear fallback using only available ticket facts. A legacy phase is labeled as recorded or unverified as appropriate. An invalid or stale manifest prompts inspection and cannot supply a success claim. A closed ticket count cannot hide outstanding verification.
    def test_missing_evidence_and_legacy_phase_are_distinguished(self):
        fallback = self.both()
        self.assertRegex(str(fallback), r"(?i)ticket|unavailable|no (?:saved|record|run)|ready|open")
        self.assertNotRegex(fallback["now"], r"(?i)building|reviewing|complete")
        run = {"phase": "review", "num": "02"}
        self.saved.record(run, manifest=False)
        unverified = self.both()
        self.assertRegex(str(unverified), r"(?i)unverified|not verified|unconfirmed")
        self.assertIn("Retry", str(unverified))
        self.saved.record(run)
        recorded = self.both()
        self.assertRegex(str(recorded), r"(?i)record|saved|last known|snapshot")
        self.assertRegex(str(recorded), r"(?i)review")

    # Missing evidence gives a clear fallback using only available ticket facts. A legacy phase is labeled as recorded or unverified as appropriate. An invalid or stale manifest prompts inspection and cannot supply a success claim. A closed ticket count cannot hide outstanding verification.
    def test_stale_and_invalid_manifest_never_claim_success(self):
        self.close_tickets()
        self.complete()
        manifest = self.saved.path.with_suffix(".trust")
        for contents in ('{"%s":"%s"}' % (self.saved.path.relative_to(self.repo.dir).as_posix(), "a" * 64), "{"):
            manifest.write_text(contents, encoding="utf-8")
            activity = self.both()
            self.assertNotRegex(str(activity), COMPLETE)
            self.assertNotRegex(activity["now"], r"(?i)pass|success")
            self.assertRegex(activity["next"], r"(?i)inspect|check|look|review|verify|examine|doctor")

    # Missing evidence gives a clear fallback using only available ticket facts. A legacy phase is labeled as recorded or unverified as appropriate. An invalid or stale manifest prompts inspection and cannot supply a success claim. A closed ticket count cannot hide outstanding verification.
    def test_closed_tickets_still_show_pending_checks_then_final_review_then_completion(self):
        self.close_tickets()
        self.saved.record({KEY: encode(self.checkpoint("pending"))})
        pending = self.both()
        self.assertNotRegex(pending["now"], COMPLETE)
        self.assertRegex(str(pending), r"(?i)pending|check|verif|compat")
        self.saved.record({KEY: encode(self.checkpoint("passed")), "phase": "final"})
        review = self.both()
        self.assertRegex(review["now"], r"(?i)review")
        self.assertRegex(str(review), r"(?i)final|feature")
        self.complete()
        self.assertRegex(self.both()["now"], r"(?i)complete|finished|done|success")

    # Watch refreshes through recorded active work after all tickets close, then writes a non-refreshing page on completion. Resolved legacy plans without a recorded run keep their existing watch exit. Replay shows historical ticket state without attributing today's activity to earlier frames. Now restores the live summary.
    def test_watch_exits_for_legacy_but_waits_for_recorded_final_review(self):
        self.close_tickets()
        self.render("--watch")
        self.assertNotIn("http-equiv", self.graph.read_text(encoding="utf-8"))
        self.graph.unlink()
        self.saved.record({KEY: encode(self.checkpoint("passed")), "phase": "final"})
        with subprocess.Popen([*GRAPH, "--out", self.graph, "--watch"], cwd=self.repo.dir,
                              env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as watch:
            try:
                deadline = time.monotonic() + 15
                while time.monotonic() < deadline and watch.poll() is None:
                    if self.graph.exists():
                        text = self.graph.read_text(encoding="utf-8")
                        if "http-equiv" in text and "activity" in data_of(self.graph):
                            break
                    time.sleep(0.05)
                self.assertIsNone(watch.poll(), "watch exited before final review finished")
                self.assertTrue(self.graph.is_file())
                self.assertRegex(self.graph.read_text(encoding="utf-8"), r'(?i)http-equiv=["\x27]refresh')
                self.assertRegex(data_of(self.graph).get("activity", {}).get("now", ""), r"(?i)review")
                self.complete()
                _, err = watch.communicate(timeout=15)
                self.assertEqual(watch.returncode, 0, err)
            finally:
                if watch.poll() is None:
                    watch.kill()
                    watch.wait(timeout=5)
        self.assertNotIn("http-equiv", self.graph.read_text(encoding="utf-8"))
        self.assertRegex(data_of(self.graph)["activity"]["now"], r"(?i)complete|finished|done|success")

    # The main status is visible without scrolling on a representative accepted plan at 390×844 and 1280×900. Navigation, keyboard access, reduced motion, ticket details, literal Flow evidence and replay controls remain usable. Hostile evidence stays inert. No raw session, owner, prompt, command output or trust data enters the summary.
    # Watch refreshes through recorded active work after all tickets close, then writes a non-refreshing page on completion. Resolved legacy plans without a recorded run keep their existing watch exit. Replay shows historical ticket state without attributing today's activity to earlier frames. Now restores the live summary.
    def test_visible_status_keyboard_navigation_inert_evidence_and_replay(self):
        self.repo.resolve("plans/f/tasks/01-a.md")
        self.saved.record({KEY: encode(self.checkpoint("passed")), "phase": "review", "num": "02",
                           "session": "private-session", "owner": "private-owner", "prompt": "private-prompt"})
        page = self.saved.page()
        graph = self.render()
        proc = subprocess.run(
            ["node", "-e", BROWSER, self.repo.path("readout.html").as_uri(), self.graph.as_uri()],
            cwd=ROOT, env=self.env, text=True, capture_output=True, timeout=50,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        activity = graph.get("activity")
        self.assertIsInstance(activity, dict)
        self.assertRegex(activity["now"], r"(?i)review")
        self.assertIn("Retry", str(activity))
        self.assert_panel(page, activity)
        trust = json.loads(self.saved.path.with_suffix(".trust").read_text(encoding="utf-8"))
        for secret in ("private-session", "private-owner", "private-prompt", "compatibility passed",
                       "<script id=unexpected>", *trust.values()):
            self.assertNotIn(secret, str(activity))


# Use the project's Playwright and the public controls of the two generated documents.
BROWSER = r"""
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const [build, graph] = process.argv.slice(1);
const normalized = s => s.replace(/\s+/g, " ").trim().toLowerCase();
const contents = async p => normalized(await p.locator("body").innerText());

async function inspect(browser, viewport) {
    const page = await browser.newPage({ viewport, reducedMotion: "reduce" });
    page.setDefaultTimeout(3500);
    await page.route(/^https?:/, route => route.abort());
    await page.goto(graph);
    const activity = JSON.parse(await page.locator("#flow-data").textContent()).activity;
    const ticket = page.getByRole("button", { name: /01 Export rows/i });
    const present = await ticket.getAttribute("aria-label");
    assert.match(present, /resolved/i);
    await page.keyboard.press("Home");
    const replay = await contents(page);
    assert.doesNotMatch(await ticket.getAttribute("aria-label"), /resolved/i);
    await page.getByRole("button", { name: /^Now$/i }).click();
    assert.equal(await ticket.getAttribute("aria-label"), present);
    const restored = await contents(page);
    await ticket.press("Enter");
    assert.match(await contents(page), /done when/);

    await page.goto(build);
    const tab = page.getByRole("tab", { name: /build/i });
    await tab.press("ArrowLeft");
    assert.equal(await page.getByRole("tab", { name: /plan/i }).getAttribute("aria-selected"), "true");
    await page.keyboard.press("ArrowRight");
    assert.equal(await tab.getAttribute("aria-selected"), "true");
    assert.equal(await page.locator("#unexpected").count(), 0);
    assert.equal(await page.locator('a[href="https://example.com"]').count(), 0);
    assert.ok((await contents(page)).includes("compatibility passed"));
    assert.ok((await contents(page)).includes("<script id=unexpected>"));

    assert.ok(activity, "the graph must expose the current activity");
    assert.ok(!replay.includes(normalized(activity.now)), "replay must not show today's activity");
    assert.ok(restored.includes(normalized(activity.now)), "Now must restore the current activity");
    for (const url of [build, graph]) {
        await page.goto(url);
        const text = await contents(page);
        for (const key of ["now", "why", "next"]) {
            assert.ok(text.includes(key) && text.includes(normalized(activity[key])), key + " missing from " + url);
        }
        const visible = await page.getByText(activity.now).evaluateAll(nodes => nodes.some(node => {
            const box = node.getBoundingClientRect();
            return box.width > 0 && box.height > 0 && box.top >= 0 && box.top + 15 < innerHeight
                && box.left >= 0 && box.left < innerWidth;
        }));
        assert.ok(visible, JSON.stringify(viewport) + " current status below the fold on " + url);
    }
    await page.close();
}
(async () => {
    const browser = await chromium.launch();
    try {
        for (const viewport of [{width:390,height:844}, {width:1280,height:900}]) await inspect(browser, viewport);
    } finally {
        await browser.close();
    }
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
