// From the checkout, use Forkboard's browser dependencies and an installed Chromium.
const assert = require("node:assert/strict");
const { execFileSync, spawn } = require("node:child_process");
const { mkdtempSync, rmSync } = require("node:fs");
const { tmpdir } = require("node:os");
const { join, resolve } = require("node:path");
const { pathToFileURL } = require("node:url");
const { test } = require("node:test");
const { chromium } = require(require.resolve("playwright", { paths: [resolve("packages/forkboard/tests/browser")] }));

test("the graph and Build tab lead with the same question and preserve replay", async t => {
  const cwd = mkdtempSync(join(tmpdir(), "ff-dashboard-"));
  t.after(() => rmSync(cwd, { recursive: true, force: true }));
  const env = { ...process.env, PYTHONPATH: process.cwd() };
  for (const key in env) if (key.startsWith("FLOW_")) delete env[key];
  execFileSync("bash", [resolve("examples/demo.sh"), cwd], { env });
  const python = (...args) => execFileSync("python3", args, { cwd, env });
  const record = data => python("-c", `
from pathlib import Path
import json
from feature_flow.infra import state
from feature_flow.infra.block_evidence import digest
p = state.state_path(state.state_dir(Path.cwd()), "demo")
import sys
state.save(p, json.loads(sys.argv[1]))
p.with_suffix(".trust").write_text(json.dumps({p.relative_to(Path.cwd()).as_posix():digest(p.read_bytes())}))
`, JSON.stringify(data));
  record({"L1.phase":"build", "L1.num":"05", "L1.block_wait_user":"1",
          "L2.phase":"review", "L2.num":"07", "owner":"hidden-owner"});
  python(resolve("scripts/flow-view.py"), "demo", "--out", ".git/graph.html", "--no-open");
  python("-m", "feature_flow", "brainstorm-page", "demo", "--out", ".git/build.html");
  const browser = await chromium.launch();
  t.after(() => browser.close());
  for (const viewport of [{ width: 390, height: 844 }, { width: 1280, height: 900 }]) {
    const page = await browser.newPage({ viewport, reducedMotion: "reduce" });
    page.setDefaultTimeout(4000);
    await page.route(/^https?:/, route => route.abort());
    const errors = [];
    page.on("pageerror", err => errors.push(err.message));
    let last;
    for (const name of ["graph", "build"]) {
      await page.goto(pathToFileURL(join(cwd, ".git", name + ".html")).href);
      const card = page.getByRole("status", { name: "Build activity" });
      const text = await card.locator("dd,li").allTextContents();
      assert.match(text[0], /answer.*05.*Migrate/i);
      assert.match(text[4], /Lane 2.*Reviewing.*07/);
      assert.ok(!text.join(" ").includes("hidden-owner"));
      const box = await card.boundingBox();
      assert.ok(box.y >= 0 && box.y + box.height <= viewport.height);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      if (name === "graph") {
        last = text;
        const ticket = page.getByRole("button", { name: /05 Migrate.*Answer needed/ });
        const node = await ticket.boundingBox();
        assert.ok(node.x >= 0 && node.x + node.width <= viewport.width);
        await page.keyboard.press("Home");
        assert.equal(await card.count(), 0);
        await page.keyboard.press("End");
        assert.deepEqual(await card.locator("dd,li").allTextContents(), text);
        await ticket.press("Enter");
        assert.match(await page.locator("#detail").innerText(), /done when/i);
      } else {
        assert.deepEqual(text, last);
        await page.getByRole("tab", { name: /Build/ }).press("ArrowLeft");
        assert.equal(await card.count(), 0);
        await page.keyboard.press("ArrowRight");
        assert.ok(await card.isVisible());
      }
    }
    assert.deepEqual(errors, []);
    await page.close();
  }

  // Exercise the real revision poll. A status change must not replace the editor or the unsent form.
  const server = spawn("python3", ["-u", "-m", "feature_flow", "brainstorm-page", "demo",
                                  "--serve", ".git/live", "--port", "0"], { cwd, env });
  try {
    const base = await new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error("server did not start")), 15000);
      server.once("error", reject);
      server.once("exit", () => { clearTimeout(timer); reject(new Error("server stopped")); });
      let output = "";
      server.stdout.on("data", chunk => {
        output += chunk;
        const match = output.match(/serving (http:\/\/127\.0\.0\.1:\d+\/)/);
        if (match) { clearTimeout(timer); resolve(match[1]); }
      });
    });
    const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
    await page.route(/^https:/, route => route.abort());
    const first = page.waitForResponse(base + "api/page");
    await page.goto(base);
    await first;
    const draft = page.locator("#talk textarea");
    await draft.fill("Unsent question");
    record({phase:"review", num:"07", review_pass:"pair"});
    await page.locator(".activity dd").filter({hasText: /Reviewing · 07/}).waitFor({timeout: 15000});
    assert.equal(await draft.inputValue(), "Unsent question");
    assert.match(await page.locator("#flow").innerText(), /pair reviewer/);
    await page.close();
  } finally {
    server.kill();
  }
});
