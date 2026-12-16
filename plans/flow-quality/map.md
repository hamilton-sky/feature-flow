# Map for flow-quality

## Destination

A green gate and code health report reflect the right files. Both dashboards surface the saved work and any blocker. The README introduces the basic workflow before advanced controls and links to paired measurements from two real CLIs.

**The bar.** Run from the checkout with Node 24, Playwright, Chromium and the operator's sanitized results available. The command exits zero and ends with `flow-quality checks passed`. Inspect the two browser views at desktop and phone sizes, check the README order and reconcile the report with the eight recorded attempts. Acceptance runs separately through the conductor.

```sh
python3 tests/shard.py only test_gate_skip.py test_health.py test_cwd.py test_layout.py test_conductor_package.py test_flow_plan.py test_flow_page.py test_block_progress.py test_block_views_v2.py test_view.py test_modes.py test_release_and_links.py test_launch.py && node tests/viewer-logic.test.js scripts/flow-view.html && ruff check . && python3 -m unittest discover -s packages/forkboard/tests && python3 benchmarks/paired.py --dry-run && python3 benchmarks/paired.py --check-report .feature-flow/state/benchmark-results.json && node --test tests/dashboard-browser.test.js && python3 -c "print('flow-quality checks passed')"
```

## Run outcome

Feature Flow 0.65.0 planned and reviewed the six tickets, wrote 20 initially failing acceptance tests, built the benchmark and stopped at its review limit on 01. The operator chose to finish directly on the same branch. The ticket answers record those changes and checks. The automatic run remains stopped.

The original measurements are tracked at `benchmarks/results-0.65.0.json`. Use that path in place of the local ignored copy in the command above on a fresh checkout. The report and reproducible instructions are in [the paired benchmark](../../docs/paired-benchmark.md).

## How to work this

- Inspect the graph with `python3 scripts/flow-status.py flow-quality`. Keep one lane. Use the lowest ready number.
- After the runner is reviewed, the operator starts the opt-in trials outside the checkout while the build-evidence story runs. Supply sanitized results in the ignored state folder before handing out the report.
- Keep commands frozen. Record each result in its ticket's Answer, append the decision here and put reusable lessons in learnings.md.

## Decisions so far

- Use the existing gate and audit fixtures. Git's `--name-only -z` preserves unquoted names with NUL separators. docs: https://git-scm.com/docs/git-diff
- Use the operator's validated local flags and preserve each role's restrictions. Codex emits JSONL including completed-turn usage and supports a separate last-message file. docs: https://learn.chatgpt.com/docs/non-interactive-mode
- Cached OpenAI input is a subset of input. docs: https://developers.openai.com/api/docs/guides/prompt-caching
- Claude Code can return JSON and restrict approved commands in headless mode. docs: https://code.claude.com/docs/en/headless
- Claude cache creation and reads are additional input. docs: https://platform.claude.com/docs/en/build-with-claude/prompt-caching
- Reuse Forkboard's pinned Playwright 1.63.0 and set browser context viewports for the two sizes. docs: https://playwright.dev/docs/emulation
- 01 — Run eight serial trials in fresh repos, alternate the first condition by task, and verify the published rows and totals from sanitized receipts.
- 01 — Keep Python bytecode out of benchmark tests so historical test runs cannot import later code through an ignored directory link.

- 01 — Require a working macOS sandbox before real trials and verify each result against the scoring fixtures and successful role order.
- 01 — Run Flow from a disposable home outside the workspace, score the committed files and publish each measurement snapshot atomically.
- 01 — Check a second label example in the Git index fixture so a constant answer fails before testing uncommitted edits.
- 01 — Keep diagnostic prints out of hidden scores and verify timeout receipts and trial labels against the runner's possible outcomes.

- 02 — Compare complete NUL-delimited Git paths and keep ignored descendants out of historical source trees.
- 03 and 04 — Project one saved activity summary into both surfaces. Refresh only read-only facts in the open page.
- 05 — Keep the original measurements available to verify the table without spending account usage.

- 06 — Verify the tracked results separately from the paid runner. Preserve the stopped self-hosted run as operational evidence.

## Open questions

None. The measurements are an operator input. Failed or partial runs belong in the results.
