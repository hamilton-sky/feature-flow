# What did an extra review cost?

We ran two small Python tasks in ordinary Claude Code and Codex sessions and repeated the same tasks with Skywrights 0.65.0 in `small` mode. This pilot measured work after task approval. It found **no measurable reduction in defects** on the completed tasks.

- **Codex** finished both tasks in both conditions, with zero failures in 12 hidden checks per condition. Flow took 262.3 seconds versus 62.9 seconds direct, or **4.17×** as long. It used 521,238 versus 137,836 tokens, or **3.78×** as many. The separate review calls accounted for 200,341 tokens. The rest of the difference came from the builder sessions.
- **Claude Code** completed one task directly. Neither Flow attempt reached review. Both stopped after the builder, with three permission denials in each. The direct labels attempt also ended without a scorable submission. The available records show denials but do not establish which command caused each stop. There is no completed pair for a Claude quality comparison.

For these short tasks, direct Codex delivered the same observed behavior sooner. This sample cannot tell us whether independent review repays its cost on larger changes. A useful next comparison would include multi-file changes, repeated runs and a permission preflight covering an entire build and review.

## Measurements

Each row is one attempt in execution order. Totals include **all attempts**, even the incomplete ones. A hidden score of `0/0` means **unmeasured**. No human supplied answers, extra permissions or corrections during a trial. The runner counts a return requesting human input as an intervention. Automatic denials are counted separately.

| Engine | Condition | Trial | Outcome | Wall seconds | With usage / calls | Tokens | Hidden failed / evaluated | Denials | Interventions |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| claude | direct | 1 labels | permission | 18.496 | 1/1 | 45374 | 0/0 | 1 | 0 |
| claude | flow | 2 labels | stop | 47.272 | 1/1 | 199592 | 0/0 | 3 | 0 |
| codex | direct | 3 labels | completed | 27.887 | 1/1 | 57837 | 0/6 | 0 | 0 |
| codex | flow | 4 labels | completed | 92.600 | 2/2 | 273370 | 0/6 | 0 | 0 |
| claude | flow | 5 ranges | stop | 40.487 | 1/1 | 185560 | 0/0 | 3 | 0 |
| claude | direct | 6 ranges | completed | 24.564 | 1/1 | 85265 | 0/6 | 1 | 0 |
| codex | flow | 7 ranges | completed | 169.739 | 2/2 | 247868 | 0/6 | 0 | 0 |
| codex | direct | 8 ranges | completed | 35.011 | 1/1 | 79999 | 0/6 | 0 | 0 |
| claude | direct | Total | 1/2 completed | 43.060 | 2/2 | 130639 | 0/6 | 2 | 0 |
| claude | flow | Total | 0/2 completed | 87.759 | 2/2 | 385152 | 0/0 | 6 | 0 |
| codex | direct | Total | 2/2 completed | 62.898 | 2/2 | 137836 | 0/12 | 0 | 0 |
| codex | flow | Total | 2/2 completed | 262.339 | 4/4 | 521238 | 0/12 | 0 | 0 |

The [sanitized measurements](../benchmarks/results-0.65.0.json) include per-call usage, model labels, completion codes and fixture digests. They contain no session transcripts.

## Conditions

On December 16, 2026, the operator ran the eight trials sequentially on one Mac. Other development and test processes were active on that machine. Direct ran first for labels and Flow ran first for ranges. Each attempt started in a fresh local Git repository. Both conditions received the same task description, starter, public example and instructions to add tests, run them and commit. Only Flow received the corresponding approved one-ticket plan. The tasks were as follows.

- [Labels](../benchmarks/fixtures/labels.json) required trimming, Unicode case folding, removing blanks and stable deduplication.
- [Ranges](../benchmarks/fixtures/ranges.json) required merging overlapping closed integer intervals in order, including touching endpoints and chains.

The hidden cases were outside the agents' repositories. Each completed submission faced six checks covering the expected result and preservation of the input. A defect here means a failed hidden behavior. An incomplete submission or launcher failure never enters that denominator.

The direct condition used one noninteractive session. The Flow condition ran `feature-flow drive sample --start (0.75)` with one lane, scouts off, the same provider and a separate review on successful builds. Both conditions used the same restricted headless permissions per provider. Claude Code 2.1.346 used Sonnet (`claude-sonnet-5-5` in receipts). Codex CLI 0.172.0 used its configured default with user configuration ignored. Its receipts did not identify the resolved model. Writers had a disposable workspace and Git access. Reviewers had read-only roles. The restriction on shell commands and the absence of interactive prompts may affect completion compared with everyday chat.

Wall time includes CLI startup, tool calls, commits and Flow checks and review through exit. It excludes installation, plan preparation, fixture setup and independent scoring. The limit was 900 seconds per attempt. No attempt timed out. All 10 calls supplied usage. Codex totals add input and output once because input includes cached reads. Claude totals add input, cache creation, cache reads and output. Missing usage is reported as partial or unknown. Token accounting differs by provider. Compare conditions within a provider.

## Reproduce

From the source checkout, verify the recorded table and inspect the matrix offline.

```sh
python3 benchmarks/paired.py --dry-run
python3 benchmarks/paired.py --check-report benchmarks/results-0.65.0.json
```

To collect a new set, use macOS with `sandbox-exec`, Git, Python 3.13, a local filesystem supporting hard links, Skywrights 0.65.0 and both signed-in CLIs. This command consumes account usage and requires a new output file. Run it outside CI.

```sh
python3 benchmarks/paired.py --run --output /tmp/skywrights-new-results.json
```

The runner starts the Flow condition with `skywrights run --plan plans/sample --launcher <engine> --dry-run`, reads the `approval_digest` from its result, then runs the same command with `--approve <digest>` and scores the exit code and the receipts. The recorded trials predate that: they ran `feature-flow drive sample --start (0.75)`, a command that no longer exists, so a new set is not a like for like repeat of the recorded one in its driver. The original trials used the runner at commit `feb99e0`. Subsequent changes tightened receipt validation, isolated Git inspection, preserved whitespace and Unicode, and kept diagnostic prints out of scoring. The recorded table reconciles with the current runner. No trials were replaced. This is one observation per condition on two tasks, with no statistical significance claim. Setup cost, planning effort and defects beyond the hidden cases remain unmeasured.

The raw trial data and the 0.69.0 Baatra trial report are not in this repository; they are kept outside it.
