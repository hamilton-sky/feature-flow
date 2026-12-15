# Trying feature-flow on your own repo

A run on your repo, with a feature you actually need, teaches more than another release. The field runs so far are why 0.19.0 to 0.23.0 exist (see [releases.md](releases.md)). This page is the checklist, and `feature-flow eval` and `feature-flow report` give you the numbers.

## What the add-check trial showed

A one-ticket run on Feature Flow's own operator guide used the built-in `docs` builder and `api-compatibility` reviewer. During the run, the operator added an already approved check that both guide files were tracked. The conductor displayed the flow change, adopted it after approval, dispatched the builder and reviewer, and ran the check against the documentation commit. Replay recorded the repair and the check's exit code of zero.

The reviewer passed the guide on its first attempt with no findings. This run demonstrated that the existing specialties could complete a real ticket. It provided no comparison with a general reviewer and no evidence that another profile or setting would improve the result.

## Published plugin install on macOS

The 0.47.1 release was installed from the project's GitHub marketplace into a fresh local Claude Code configuration. Claude Code listed the plugin as enabled at the published version. This trial covered installation and discovery. A complete feature built through that plugin remains an open field check.

## Two-ticket Codex pilot on a separate application

On macOS a Codex session used the published 0.47.1 installer and `small` mode to fix a packaging checker that silently skipped valid quoted entries. The operator delegated the brief and plan approvals. After the planner produced the two-ticket plan, the nested CLI could write the files but lacked permission to commit. A Git-capable Codex session committed the approved plan on the disposable branch and continued the run.

A fresh tester wrote five acceptance tests that failed on the original code. Each ticket had a separate Sol builder and a failing-test commit. One fresh reviewer inspected the completed feature. The conductor recorded a pass with zero review findings and reached `DONE`. A separate run verified all 11 parser and CLI tests, all five acceptance tests, and the repository's existing check of 17 commands. The feature stayed on a local branch. The operator was an agent, so first-time human usability and team merge approval remain unmeasured.

The 0.47.1 evaluation counted the acceptance-test stage and the final-review stage as tickets, reporting four for a two-ticket plan. The 0.48.0 correction keeps those stages in the run history and reports two tickets for the same log. Token usage was unavailable for the Codex session. The operator recorded the Git permission stop in the evaluation notes because it occurred outside the conductor.

## Release-candidate interruption drill

A separate checkout of a Python application on macOS upgraded from the published 0.47.1 Codex install to the 0.48.0 candidate. The installer updated 21 files and kept 178 current. The installed CLI validated the small-mode template.

The operator interrupted the calling process group while the trusted conductor was waiting inside a gate. The supervisor finished the application's packaging check against all 17 declared entry points. Diagnosis moved from `running` to `completed-step`. Recovery returned the original `REVIEW` handoff. A separate counter recorded one gate execution, the saved attempt contained its output, and the conductor log was byte-for-byte unchanged by recovery. This drill exercised a caller disconnect on macOS. Loss of the whole host and independent human onboarding remain separate checks.

## Git access during a Codex run

A separate 0.47.1 trial on macOS reached plan acceptance in a Codex CLI workspace that could write project files. A fresh plan reviewer found two issues and passed the revision. The approved plan then stopped at its first commit because the session could not create `.git/index.lock`. For a field trial, use a disposable branch in a session that can commit there. Keep the approved plan when switching sessions. Record this intervention in the evaluation.

## Independent rollout pilot

Ask a developer outside the Feature Flow project to try a disposable branch in a repository they maintain. Have them install the published package, record the package version, OS and agent, and choose a small code change with at least two dependent tickets. Use their normal branch protection and CI. The reviewer verdict is relayed by the driving session, so keep merge approval with the team.

1. Start from the published quick start. Record any step where the developer needs help from a maintainer.
2. Let a real acceptance check fail, retain its output, fix the cause and run it again. Check that the reviewer sees the correct change.
3. Interrupt the session during a long check. From a fresh session, use the recovery guide and verify whether the original check finished, failed, or needs operator attention.
4. Introduce a newly discovered prerequisite via an approved repair. Verify ticket order in the run record and inspect both review diffs.
5. Compare the resulting branch and CI result with the original brief. Record the number of interventions, any repeated commands and any lost work. Capture the package version and the outcome of each step alongside the eval. Keep session tokens and sensitive repository output local.

The pilot passes when the developer completes these tasks from the published instructions, both review diffs have the intended scope, and they can explain why the run accepted the result. Record any untested OS or agent combination separately.

## Before

1. A repo with a test command that runs in about a minute or less, or a slow suite plus a faster subset you can name with `Quick:` in `commands.md`.
2. A feature of 3 to 6 tickets that you can describe in a few sentences. If it has a behaviour a test can reach from outside, keep the planner's `Acceptance:` line, so a tester writes acceptance tests from the spec before the build.
3. Pick a mode: `feature` for a first run, `careful` where a wrong "done" is expensive, `small` for a small, low-risk change ([modes](modes.md)).
4. Install it so it stays out of your history: `feature-flow install . --private` (or `--user` once for every repo).
5. For Codex: `--agent codex`, and run it on your own machine.

## During

Talk the feature through, then `/feature-flow` (Codex: `$feature-flow`). Say yes twice. To try the brainstorm too, add `brainstorm` (`/feature-flow <feature> brainstorm`); [brainstorm.md](brainstorm.md) shows what to expect, and the review page and its diagram editor are worth a note of their own. Let it run, and write down anything you did not expect. To try the guided flow, start with `brainstorm` and no type: the session asks the start card's question, and the run should stop for you three times in all (the start card, the brainstorm's pick and the plan's yes). On the plan's yes, look at the width the card shows and try one choice (the lanes, a full review or a builder note); [guided-flow.md](guided-flow.md) shows each stop. If another agent drives the session for you, add `agent` (`/feature-flow <feature> agent`), so the eval does not count its stops as your time.

## After

The skill records the run when it reaches `DONE`: `plans/<feature>/eval.json` and the form `plans/<feature>/eval-verdict.md`, which it fills in with your answers. If it did not (an old install, or a run that stopped), run it from the repo:

```bash
feature-flow eval <feature>          # writes eval.json and the form; fill the form, run it again
feature-flow report <feature>        # the same log, as a table
feature-flow eval <feature> --later  # a week or two later: fixes and reverts on the files the run touched
```

It reads `.feature-flow/state/flow-<feature>.log` and prints, per ticket, how many times it was built and reviewed, which checks failed, and the run's STOPs with their reasons, resets and handoffs. A ticket built more than once was reworked; a STOP is where the flow wanted you.

The report's **Acceptance decisions** section follows the run in order. For each ticket it shows the mapped command that passed, blocked progress, was skipped, or went to a reviewer after a product-owner ruling. When a mapped file is missing, the report names it and shows the advisory result from the feature suite if it ran. The final feature acceptance result has its own entry. Older logs show only the evidence they recorded.

It does not see the trust runner's own STOPs (`flow-trust.py does not match this skill`, `flow files changed since the last step`), because the runner stops before the conductor logs anything. Count those from the session by hand: they are how you tell whether the session copied the long loader line correctly.

Fill in `eval-verdict.md`, above all whether each catch was real or a false alarm: that count is the only way to tell whether the checks earn their cost. Then answer five questions:

1. Where did it stall?
2. Which STOPs did you not expect? eval sorts each STOP by its reason into `work` (the build kept failing its checks), `plan` (a gap in the plan), `budget`, `question` (an agent asked you) and `flow` (feature-flow's own friction: state, trust, install, bookkeeping). The `needed you` line shows them, and the aim is 0 `flow` stops. A stop eval calls `flow` that was really one of the others is worth an issue too.
3. Which tickets needed a rework round, and why?
4. Did the session ever mangle the loader line or lose a digest?
5. Was the plan right: did the tickets match what you wanted built?
6. For a guided run: did it stop more than three times (eval's `guided stops` line), was the start card's setup right, and did the helpers' ideas reach the pick (eval's `helpers' ideas` line)? Did `Lanes: auto` build as many tickets at once as the card said?

Keep `.feature-flow/state/` (the log and state files) and open an issue at https://github.com/hamilton-sky/feature-flow/issues with `eval.json` attached, the report output and your answers.

## Recording a run (eval)

Every finished run can leave a record of what it cost and what it caught, so a trial on your own repo gives an answer, not an impression. On `DONE` the skill runs `python3 scripts/flow-status.py <feature> --eval` (or run `feature-flow eval <feature>` yourself) and asks you a few questions.

- **`plans/<feature>/eval.json`**: tickets, builds, reviews and rework; tickets settled when the plan was approved and never built; every catch by the check that made it (gate, floor guard, Done when, test first, footprint, reviewer, feature review); the follow-ups in `followups.md` and the deferred checks; who drove the run (`driver`: `person` or `agent`); how often `drive` woke the orchestrator (`wakes`: the total and the count by reason, from `.feature-flow/state/progress-<feature>.log`; `null` when `drive` left no log); where the run needed its driver (stops, questions, handoffs, resets); active minutes; and tokens.
- **`plans/<feature>/followups.md`**: what the run left for later, committed as it goes: the `minor` findings of every passing review, the findings a level 2 ticket passed with after its full rounds, and each `needs` check (below) that could not pass on this host.
- **Tokens** come from Claude Code's own session transcripts (`~/.claude/projects/`, or `CLAUDE_CONFIG_DIR`), never from the agent: every message of the sessions and subagents that worked in this repo during the run, each counted once, by model and, without lanes, split per ticket by time. Codex sessions are not read yet.
- **codeintel**: when an agent asked [codeintel](helpers.md#codeintel-optional), `codeintel` in `eval.json` counts the queries by op and what the agents said of the answers (helped, no answer, wrong, and why), and the form below asks whether it helped.
- **`plans/<feature>/eval-verdict.md`**: a form for you. Was the plan right, how many fixes you made by hand, would you use it again, and for each catch whether it was real or a false alarm. Run `--eval` again and your answers land in `eval.json`. The false-alarm count is the only way to tell whether the checks are worth their cost.
- **Stories and checks**: the `eval` summary line gives three totals when a run has any: stories built, quick checks run, and full runs skipped as unchanged (`GATE-SKIP-UNCHANGED` in the log).
- **Timing**: `timing` in `eval.json` gives the wall clock, the minutes by phase, by ticket and by level, the slowest ticket and how many times the whole `Test` ran, the gate runs and their minutes, the test-first checks (`TESTFIRST-TIME` in the log), and finding-to-fix minutes: how long from a finding to the ticket being back at review, and to a pass. `feature-flow eval <feature> --compare <eval.json> ...` puts several runs side by side.
- **Later:** `feature-flow eval <feature> --later`, a week or two on, lists the commits since the run whose subject says fix, revert, bug or regression on the paths each ticket's `Touches:` names: the defects the run let through.

Both files sit in the plan folder, so they are committed with it and survive a cloud session. Nothing is sent anywhere; attach `eval.json` to a field-run issue if you want to share it. Run logs from before 0.15.0 have no dates, so they give no tokens. Where no Claude Code transcript can be read (a cloud session, or subagents that keep none in this repo), eval reads the tokens the run recorded itself in `.feature-flow/state/flow-<feature>.usage`: `drive` records each agent it starts, and an orchestrator records a subagent's total with `feature-flow usage <feature> <role> <tokens>`.
