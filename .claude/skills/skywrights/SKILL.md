---
name: skywrights
description: Use to plan a feature (from the conversation so far, with a fresh planner and plan reviewer subagent) or build its plan with `skywrights run`, which runs every ticket, builder, reviewer and check itself.
argument-hint: "[feature] [brainstorm [learn|map|quick|explore] [code=<level>] [web=<level>]] [fix [diagnose]] [small|feature|careful|explore] [auto|agent]"
disable-model-invocation: true
---

Plan or build the feature in `$ARGUMENTS`.

**Model routing.** Before planning, and again after approval or resume, run `skywrights retro [feature] --models --launcher claude` (omit the optional feature when unknown). Use the model and effort it gives for every spawn, retry and replacement, and `flow-advisor` for read-only tester or reviewer advice. Set the Agent model explicitly. For `--launcher subagent` also put `"model_provider":"claude"` in `SKYWRIGHTS_INTERNAL` on every `run` call. If a requested model is unavailable, stop and report it: never silently substitute.

For an explicit `run --task`, `--ticket`, `--plan` or `--resume`, use the installed `skywrights run` at the worktree root and pass task text as a single argument. Otherwise the first word is the **feature**. `fix` means a bug: follow `guides/fix.md` (reproduce it, find the cause without changing anything, and on the user's yes write a one-ticket plan with `flow-status.py <feature> --fix`, then build it as below); `fix diagnose` stops after the diagnosis. `brainstorm [learn|map|quick|explore] [code=<level>] [web=<level>]` means weigh ways to build it with the user, before the brief (`guides/brainstorm.md`). `auto` means ask nothing and go. `agent` means another agent, not a person, drives this session: it implies `auto`, and every `run` call carries `--ci`. For the mode words, the mode to infer and re-plans, read `${CLAUDE_SKILL_DIR}/modes.md` (next to this file). With no feature, plan the work the conversation describes and propose a name in the brief; otherwise list `plans/*/` and ask which one.

To plan (no `plans/<feature>/` yet, or planning from the conversation, a brainstorm or a fix diagnosis), read `${CLAUDE_SKILL_DIR}/planning.md` (next to this file). Planning ends with a committed plan; then build it with `run`.

## Calling the conductor

Planning calls the conductor, `python3 scripts/flow.py <feature> <command>`, always through `flow-trust.py`. Use the repo's own `scripts/flow.py` when the skywrights package is beside it (`.skywrights/skywrights/`, or `skywrights/` in a skywrights checkout; an unrelated `scripts/flow.py` does not count), else `python3 "${SKYWRIGHTS_HOME:-$HOME/.skywrights}/scripts/flow.py"` (`~/.skywrights/scripts/flow.py`). `<S>` is the folder of that `flow.py`, and the guides are in its sibling `guides/`. From the skywrights plugin, when `${CLAUDE_PLUGIN_ROOT}` reads as a real path and the repo has no install of its own, the conductor is `${CLAUDE_PLUGIN_ROOT}/scripts/flow.py` and `<S>` is `${CLAUDE_PLUGIN_ROOT}/scripts`. Put `SKYWRIGHTS_INTERNAL='{"trust":"<digest>","invoke":"/skywrights"}'` in front of this loader line, which checks `flow-trust.py` against the sha256 pinned here and runs those same bytes. Copy it exactly, replacing only `<S>`; the feature and the command follow the digest:

    python3 -I -c "import hashlib,sys;b=open(sys.argv[1],'rb').read().replace(b'\r\n',b'\n');sys.exit(exec(compile(b,'flow-trust','exec')) if hashlib.sha256(b).hexdigest()==sys.argv[2] else 'flow-trust.py does not match this skill')" <S>/flow-trust.py 9de2bb74e1e136ab964802ae00cd405fad9841d182b4a6da3941551390ea7742

- The first line of the output is `TRUST <digest>`: pass it as `trust` on the next call, and use `"trust":"new"` only on the first call. If you no longer have it, stop and say so: never guess it.
- If the first line is `STOP`, or the loader prints `flow-trust.py does not match this skill` (say to reinstall skywrights), report it, show the `python3 <S>/flow-status.py <feature>` table, and stop. Never act on the output after a `STOP`, never fix it and carry on, and never run the repo's flow code to look into it: the stop may be about that very code. The user can run `skywrights doctor <feature> --trust <digest>`. For the one `STOP` that has a way on, and for a trusted call that timed out or was interrupted, read `${CLAUDE_SKILL_DIR}/trust-recovery.md` (next to this file).

## Build: `skywrights run`

`run` is the one way to build a plan. It runs every ticket's scouts, builder, reviewers, checks and handoffs itself, one ticket at a time; you never call `next`, `prompt` or `verdict`. It needs `ticket-builder.md` and `ticket-reviewer.md` installed in `.claude/agents/` or `~/.claude/agents/` (from the plugin they are `skywrights:<role>`, such as `skywrights:ticket-builder`); if not, say to run `uvx skywrights install .` (or `--user`).

1. `skywrights run --plan plans/<feature> [--launcher <L>] --dry-run` changes nothing and prints the plan digest. Show the scope, the checks and the digest. For a plan you just made with the person, their plan approval is their yes. For an existing plan, summarize it and ask first, even with `auto`.
2. On that yes, run `skywrights run --plan plans/<feature> [--launcher <L>] --approve <digest>` in the background and wait for it to exit. Relay the latest `PROGRESS` line at least every 3 minutes. Then read the one result JSON (`status`, `reason`, `next_action`) and the exit code.
3. Act on the exit code. Every resume repeats the run's `--launcher <L>`, and `--ci` when it started with `--ci`: a bare resume is refused. The handoff file `.skywrights/state/handoff-<feature>.md` (read it after clearing your context) prints the exact resume line (`skywrights run [--ci] --resume <feature>` plus the launcher and settings flags it must repeat): run it as printed.

- `0`: done. Without `--ci`, run `skywrights retro <feature> --eval` and commit only `plans/<feature>/eval.json` and `eval-verdict.md` as `docs(<feature>): eval` (a `--ci` run evaluated itself: commit nothing). Feedback is optional: ask only on request. Finish in chat with what changed, which checks passed, any limitations and how to use the result.
- `10`: show the person the question or approval request, then `skywrights run --resume <feature> --answer "<their words>"`. For added or revised open tickets: `--resume <feature> --amend --dry-run`, show the digest and, only on their yes, `--resume <feature> --amend --approve <digest>`. A plan repair that changes approved inputs is not applied but saved in `.skywrights/state/repair-<feature>.patch`: show it, and only on their yes `git apply` it, commit it and amend as above. For an engineering approval, show the evidence, alternatives, risks and your recommendation and stop for the person's decision, even with `auto`.
- `11`: offer the re-plan (`modes.md`). On the person's yes, spawn the planner with the prompt `skywrights run --resume <feature> --replan-prompt` prints (read-only), have it change the open tickets and commit it, then `--resume <feature> --amend --dry-run`, show the digest and the diff and, only on their yes, `--resume <feature> --amend --approve <digest>`.
- `12`: report what stopped, why, what is safe to keep and the decision needed, with a recommended next step. A stop that says a ticket is unresolved after its attempts, or that the plan needs a repair (as `11` or `12`), is a plan gap: ask whether the planner may repair the plan. On their yes only, `skywrights run --resume <feature> --repair` (one repair, at most 3 a run, never relaxing a check). For a stuck ticket, a reset or where a run stands, read `${CLAUDE_SKILL_DIR}/recovery.md` (next to this file).
- `13`, `14`, `15`: tell the person (usage limit, time or ticket handoff), then `skywrights run --resume <feature>`.
- `16`: the launcher failed: report it and stop.
- `17`: `.skywrights/state/spawn-<feature>.json` names the roles to spawn. Spawn each as a subagent of that type, with the named model, all at once, with only its `Read <path> in full ...` line as its whole prompt. Wait for every final reply, save each whole reply with Bash into its reply file, record each one's tokens when your host reports them (`skywrights retro <feature> --usage <role> <tokens>`), then `skywrights run --resume <feature>`. On a host without an agent CLI, start with `--launcher subagent`.
- `18`: wait for the active worker, then `skywrights run --resume <feature>`.

## Rules while building

- Never run the gate, the floor guard or a review yourself, and never edit a ticket, the code or the plan, or commit, apart from the approved plan, a re-plan the person approved and the two evaluation files. `run` and its builders do that.
- Never approve a digest, answer a question, or say yes to a repair or a re-plan for the person.
- Report milestones, checks and decisions in plain language. Keep agent transcripts, routing and internal commands out of routine updates.
