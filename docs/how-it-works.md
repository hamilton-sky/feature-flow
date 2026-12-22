# How it works

[← README](../README.md) · [Docs index](README.md)

Follow a request from planning to the last review, including the checks, agent roles and the graph.

The [managed delivery diagram](managed-delivery.md) connects the skill and conductor described here to the CLI, private checkpoints, final reports and optional GitHub draft. Use [the CI guide](ci.md) when a job needs to persist across runners.

## What is in the box

The skywrights skill drives one Python conductor on Linux, macOS and Windows. The base installation uses the standard library. The optional `blocks` extra supplies JSON Schema validation.

### How the layers fit together

| Layer | Responsibility |
|---|---|
| Managed CLI | Routes requests, checks approval, resumes the saved delivery and persists one decision per attempt. |
| Block catalog | Supplies versioned input and result schemas, scaffolds, and templates for the five modes. |
| Approved plan | Stores the feature promise, the ticket graph, command bindings, optional flow definition and specialty selections in Git. |
| Conductor | Admits a supported template, schedules tickets in the configured mode, composes role prompts from approved selections, runs verification and decides the next handoff. |
| Agent roles | Build, test, review or advise within the permissions of their assigned role. A specialty adds focus topics to that role. |
| CI controller | Restores Git and private state, retains the producing exit and JSON, supplies approved inputs and isolates publication credentials. |
| Evidence readers | The CLI exposes recorded progress. Replay reads check attempts and accepted flow repairs without dispatching work. |

An agent may propose a plan or request advice mid-run. The conductor checks an executable flow before work starts. Between steps, the orchestrator can propose changes to a running flow, including editing a single step in version 3. The conductor validates the whole proposal. Only a stricter change with prior authorization can be adopted automatically. Changes to reviewer context or scope need your approval. Ticket and feature acceptance remain the conductor’s responsibility. [Lifecycle diagram](block-flow-lifecycle.md) · [Block authoring and execution](block-flow.md)

## Planning

The same command plans when `plans/csv-export/` does not exist yet and builds when it does. Approval commits only the new plan folder and starts the build. You can ask to stop after planning.

**A clear request needs one plan approval.** Skywrights prepares a brief from your conversation, then a fresh `feature-planner` reads the code and drafts the plan. A separate reviewer checks the draft unless the selected mode skips plan review. You see the scope, assumptions, checks, review result and any risks together in chat. Approve, edit or cancel. For a bug or an unsettled design, expect a diagnosis or design decision first.

## How a ticket flows

```
 tester subagent (once, before the first ticket, when commands.md
   has Acceptance:): writes acceptance tests from spec.md only
        │
        ▼
 smoke command (script): is the base healthy?   no ─► stop, spend nothing
        │ yes
        ▼
 pick ticket ─► builder subagent: claim, build, prove it (run fresh, read the output), commit
                                              │
                                              ▼
 gate (script):  Build, Test, Lint from commands.md           fail ─┐
                                              │ pass                │
                                              ▼                     │
 floor guard (script, no AI):                                       │
   tests skipped or deleted? checks silenced? empty catches?        │
   thresholds lowered? lint/test/CI config edited?             fail ─┤
   plan touched beyond own Status + Answer + appended lines?        │
                                              │ clean               │
                                              ▼                     │
 footprint (script): only the paths on the ticket's Touches:  fail ─┤
                                              │ pass                │
                                              ▼                     │
 Done when checks (script): runs every ```check block          fail ─┤
 test-first check (script): Test first: yes needs a red test commit  │
   the script ran and saw fail before the code, unchanged      fail ─┤
                                              │ pass                │
                                              ▼                     │
 review, when the mode says so (careful: every ticket; feature: per  │
 story and once at the end; fix and small: once at the end): fresh   │
 reviewers see only the tickets + diff: the spec checklist and the   │
 code's quality, the design, missed cases and cross-ticket effects  FAIL ─┤
                                              │ PASS                ▼
                                              ▼        findings written into the ticket,
                                     next ticket       reopened, built again (rounds by level);
                                                       the builder's prompt then carries
                                                       a root-cause debugging guide

 every ticket judged ─► run acceptance ─► confirm verification and reviews
                             │
                             └─ failure ─► classify the cause and check repair authority
```

See [completion, verification and resume](completion.md) for the checks before success and the rules for authorizing repairs.

`scripts/flow.py` is the conductor. The session asks it `next`, and it answers with one line: `TEST`, `BUILD`, `REVIEW`, `ASK`, `DONE`, `STOP` or `HANDOFF`. It prints the full prompt for each subagent from runtime-neutral guides, so the session never writes one itself.

**What the script checks and what it trusts.** The conductor verifies the build from the repo: the ticket file must say `resolved`, the tree must be clean and committed, and it runs the gate and the floor guard itself. It also runs the `check` block under each ticket's Done when and compares the exit code and printed text (a check with a `needs <what>` line, such as `needs network`, that fails is deferred instead: the reviewer is told it is not met, and it goes to `followups.md`), and for a `Test first: yes` ticket it proves the red test commit itself: the builder is called first to commit only the failing test, the conductor checks that commit holds one new commit of test files, runs the test once in the working copy (the `Quick:` command filled with the new test files when it has a placeholder, else Test), and requires it to fail; only then is the builder called to write the code, and the ticket is refused if the red commit's test files change after it. A failure of either goes back to the builder before any reviewer is started. It also checks that the reviewer changed no tracked file and made no commit (an edit is put back and the review given to a fresh reviewer, see Read only roles below). The review verdicts are different: each reviewer's reply is relayed by the session, which saves it to a file and hands it to `flow.py verdict`. The script reads `REVIEW: PASS` or `REVIEW: FAIL` from that reply; it cannot prove the session passed it on unedited. A paired review requires a separate file with one valid verdict from each assigned job for the same revision. A single-review ticket moves on after one PASS verdict. The size is measured from the repo (`git diff` against the commit the ticket started from), never taken from the builder.

**The gate: full or quick.** A full gate runs Build, Test and Lint. The plan sets when it runs. With an optional `Quick:` line in `commands.md` (a faster subset of `Test`), it runs Build, Quick and Lint after the tickets in the middle of a plan, and the full Build, Test and Lint after the last ticket, before a handoff, and in `careful` mode (every ticket). Without `Quick:`, each scheduled gate uses the full suite. A `Gate: batch N` or `Gate: end` line moves the full gate to checkpoints instead (see [When the gate runs](speed.md#when-the-gate-runs-checkpoints)).

**Test-first evidence.** The conductor tries `Quick` first when configured. A missing runner, setup error or timeout cannot establish a failing test. Test discovery uses the same approved test patterns as the floor guard. For an ordinary nonzero exit without a recognizable assertion, the conductor checks that the test files stayed unchanged and looks for a passing run of the same command in an isolated checkout of the implementation or, for a silent check, the baseline. Use a test runner available in the isolated checkout. Dependency copies omit symbolic links, including linked virtual environment interpreters.

**Ticket levels.** The planner writes `Level: 1`, `2` or `3` in each ticket, the plan reviewer checks it against written rules, and you approve it with the plan.

| | Level 1 (light) | Level 2 (standard) | Level 3 (boundary) |
|---|---|---|---|
| For | tests, docs, prompt text, spikes, the acceptance ticket | ordinary feature code | auth, tokens, permissions, money and run limits, data loss, the flow's own code, anything a hostile caller reaches |
| Reviews | one combined review | one combined review, spec checklist first | one combined review that also probes every input as a hostile caller |
| Rework rounds | 1, then the run stops for you | 2; from round 3 only a `blocker` sends it back, majors go to `plans/<feature>/followups.md` and the ticket passes | the review-round limit (3), then the run stops for you |

The gate does not depend on the level: it still runs Quick mid-plan and the full Test on the last ticket and before a handoff. Nobody but you can lower a level. The conductor reads `Level:` from the ticket as it was at the base commit, so a builder's edit does nothing (and the floor guard fails it). It raises the level from what it measures, never lowers it: `Review: full` and `Type: convert` make a ticket level 3, so does a diff that touches a path on the optional `Sensitive:` line of `commands.md` (frozen by the floor guard; `Floor: allow flow-edit` still allows the edit but no longer raises the level, so put the flow's own files on `Sensitive:`), and a level 1 diff over the small limits becomes level 2. A reviewer can raise it with a line `LEVEL: 3` above the verdict. The log records `LEVEL-1`, `LEVEL-2` or `LEVEL-3` for each review round, and `skywrights retro <feature> --report` shows it.

**Paired reviews.** For levels 1 and 2 a pair may defer major and minor findings from the first round. Blockers, unmet requirements, scope violations and missing required test evidence still require rework.

**When reviewers run (the mode's `review` setting).** One value per mode decides it, in `skywrights/plan/modes.py`. `fix` and `small` have one reviewer, once, after the last ticket. `feature` and `explore` have one reviewer per [story](speed.md#stories) (a story's tickets, 3 to 5 as the planner groups them; a plan without stories is reviewed at each `Gate: batch 3` checkpoint), then one reviewer of the whole delivery. `careful` has two reviewers side by side on every ticket. A ticket's level no longer adds reviews: it sets the rework rounds and, for a story, the checklist. With the gate off (`Gate: off unsafe`) nothing else checks a ticket, so each one keeps its own review. Every reviewer, of a ticket, a story or the whole delivery, is also asked for the design, the missed cases and the effects across tickets.

**One review, not two passes.** A ticket review does the spec checklist (marking bullets the conductor's check block covered as `MET (conductor)` instead of running them again) and then the quality review, with the hostile caller probe at level 3. The separate spec pass and quality pass of earlier releases are gone: in the first field run (two features, 19 separate spec reviews), every real catch came from the quality review.

**A small ticket (no level).** A ticket whose built diff is 3 files and 60 changed lines at most (the plan folder left out), whose `check` block ran and passed, is told it is small, in a run that reviews tickets one by one with the gate on.

## The skill and the roles

| Skill | What it does |
|---|---|
| `skywrights` | Turns the request into a brief, coordinates planning and review, then asks you to approve the plan. After approval it commits the plan, coordinates builders and reviewers, runs checks and reports the result. |
| `architect-review` | Architecture review of a file, diff or feature, with severity rated findings. Reads `CLAUDE.md` or `AGENTS.md` for the project's own rules. |
| `automation-design` | Blueprint for an automation pipeline. Hands off to `skywrights` for the plan. |

| Role | Tools | Job |
|---|---|---|
| `ticket-builder` | Read, Glob, Grep, Edit, Write, Bash | Builds one ticket (or, in fast mode, a batch of small ones) by the build guide in its prompt and ends with the contract lines (`STATUS: done`, `ask` or `blocked`). |
| `ticket-reviewer` | Read, Glob, Grep, Bash (no Edit, no Write) | Reviews one ticket, or the whole feature on the fast path, by the review guide in its prompt and ends with the contract lines, then `REVIEW: PASS`, `REVIEW: FAIL` or `REVIEW: ASK <role>`. |
| `feature-planner` | Read, Glob, Grep, Bash, Write, WebSearch, WebFetch | Plans one feature from the feature brief by the plan guide, writes only the draft, cites outside sources, and ends with the contract lines, then `PLAN: READY` or `PLAN: QUESTIONS`. Also folds open tickets on a re-plan. |
| `plan-reviewer` | Read, Glob, Grep, Bash (no Edit, no Write) | Checks the draft against the brief by the plan review guide and ends with the contract lines, then `PLAN-REVIEW: PASS` or `PLAN-REVIEW: FAIL`. |
| `flow-tester` | Read, Glob, Grep, Edit, Write, Bash | Writes the feature's acceptance tests from `spec.md` alone, before the build, by the test guide. Never reads the tickets. Ends with `STATUS: done` or `blocked`. |
| `flow-advisor` | Read-only | Gives a builder or reviewer testing or review advice on one question. The assigned tester owns the tests and the independent reviewer owns the verdict. |
| `flow-scout` | Read, Glob, Grep, Bash (no Edit, no Write), Haiku | Reads the code ahead of a planner, builder, reviewer or consultant and reports what it found. Decides nothing. Ends with `STATUS: done` or `blocked`. |
| `flow-web` | WebSearch, WebFetch, Haiku | Looks up outside facts for the planner or a brainstorm, with sources. |
| `flow-architect`, `flow-designer`, `flow-po` | Read, Glob, Grep, Bash (no Edit, no Write) | Answer one technical, UI or product question a builder, reviewer or planner asked, or (`flow-po`) rule on a disputed acceptance test. |
| `flow-skeptic` | Read, Glob, Grep, Bash (no Edit, no Write) | Attacks each option a brainstorm drafted: one objection and one hidden cost each. |
| `flow-lens` | Read, Glob, Grep, Bash (no Edit, no Write) | Looks at a brainstorm's options through one lens (`positive`, `researcher`, `open-minded`, `artistic`, `ux`, `security`) and reports what it sees. |

**Read-only is enforced by the launcher.** A role whose file lists no `Edit` or `Write` (every role except `ticket-builder`, `flow-tester` and `feature-planner`) is started with `--disallowedTools` for `Write`, `Edit`, `MultiEdit` and `NotebookEdit`, and its Bash is cut to `git log`, `git show`, `git diff`, `git status`, `ls`, `cat`, `grep`, `rg`, `find`, `head`, `tail` and `wc`; `ticket-reviewer` also gets the project's `Test:` and `Quick:` commands. These are arguments to `claude -p`, because plugin agent files ignore hooks. Codex runs the same roles with `--sandbox read-only`. Either way, `drive` and `run` compare the worktree before and after the call: if a read-only role changed or committed anything, the step stops with exit 12 and leaves the change for you to inspect.

### The agent contract

Every agent step ends its reply the same way, so the conductor reads one shape whatever the role. The lines, flush left and in this order, are `STATUS: done | fail | ask | blocked` (a role gets only the statuses it may use), `EVIDENCE: <the command you ran and what it printed>`, and `ASK: <role>` (only with `STATUS: ask`; the role is `architect`, `designer`, `po`, `tester`, `reviewer` or `user`). A role that already had a last line keeps it, as the very last line.

| Role | Statuses | Old last line (still read) |
|---|---|---|
| builder | `done`, `ask`, `blocked` | none |
| reviewer | `done`, `fail`, `ask`, `blocked` | `REVIEW: PASS`, `REVIEW: FAIL`, `REVIEW: ASK <role>` |
| tester, scout | `done`, `blocked` | none |
| consultant (`flow-architect`, `flow-designer`, `flow-po`, `flow-advisor`) | `done`, `ask`, `blocked` | `ANSWER: GIVEN`, `ANSWER: USER` |
| planner | `done`, `ask`, `blocked` | `PLAN: READY`, `PLAN: QUESTIONS` |
| plan-reviewer | `done`, `fail`, `blocked` | `PLAN-REVIEW: PASS`, `PLAN-REVIEW: FAIL` |
| `flow-lens`, `flow-skeptic` | `done`, `blocked` | `LENS: DONE`, `SKEPTIC: DONE` |
| decider (`decide`) | `done`, `blocked` | `DECIDE: <option id> <reason>` |

`verdict`, the consult answer and `decide` read a reply through one parser, `skywrights/conductor/contract.py`. The last line of each kind counts, and lines that are indented or inside a closed code fence are examples, not endings. A reply with only the old last line still works: it stands for the status in the table (`REVIEW: PASS` is `done`, `ANSWER: USER` is `ask` with `ASK: user`). When both are there and they disagree, or `STATUS: ask` has no `ASK:` line, or the status is not one of the role's, the reply counts as a problem and the step is handed out again as `RETRY <problem>`. `STATUS: blocked` also gives no verdict: the problem carries your `EVIDENCE:` text as the reason.

Every prompt carries a `## Do and don't` section (built by `contract.block(role)`) with the contract lines to end with, a rule to put what you ran on the `EVIDENCE:` line, and what the role must not do: run a conductor command (`start`, `next`, `verdict`, `resume`, `scripts/flow.py` and the rest), or set a ticket's `Status:` to anything but `open` or `resolved`. Only the orchestrator, the session that started the step, runs conductor commands. Read only roles are also told not to edit a file or commit.

**Read only roles.** The reviewers, the consultants (`flow-architect`, `flow-designer`, `flow-po`, `flow-advisor`), the brainstorm helpers (`flow-skeptic`, `flow-lens`) and `flow-scout` have no Edit or Write tool, and in Claude Code a `PreToolUse` hook in their role file blocks shell commands that change files or the repository: git commands that write (`commit`, `add`, `stash`, `checkout`, `reset` and the like), `sed -i`, `rm`, `mv`, `cp`, `touch`, `tee` and output redirected into a file other than `/dev/null` or `/tmp/`. The hook reads the command's text, so a program that writes files itself (a test runner updating snapshots, a script) still gets through, and Claude Code ignores hooks in a plugin's agents. A Codex subagent cannot be limited at all: Codex gives every child its parent's sandbox. So the conductor is the backstop everywhere: when a reviewer or consultant leaves a tracked file changed, it saves the change as `.skywrights/state/edit-<feature>-<NN>.patch`, puts the files back, throws that answer away and hands the same review to a fresh reviewer, with a note saying why (`EDIT-UNDONE` in the log). A second edit in a row stops the run, and so does a commit, which it cannot undo safely. A planner's draft reaches `plans/` only through `plan-accept`. On Codex the planner can research the web only if web search is on; otherwise it plans from the code and says so. The Codex planning path has not been run by hand.

### The drive script

`skywrights drive <feature>` runs the routine loop so the orchestrating session does not spend its context on it. It is a client of the conductor, as `skywrights blocks propose` is: every call goes through `flow-trust.py`, and the digest of one call is passed to the next. Start it with the session's token and the latest digest:

```sh
SKYWRIGHTS_INTERNAL='{"trust":"<digest>","session":"<token>","invoke":"/skywrights"}' skywrights drive <feature>
```

It runs `scouts`, `prompt`, the agents, `verdict` and `next` in turn, and ends with two lines: `TRUST <digest>` (keep it) and `WAKE <reason>: <what to do>`.

- **Launchers.** `claude` (the default) starts each role as a headless `claude -p` process with the role file's own tools (`--allowedTools`) and, for a read only role, its `PreToolUse` hook, so it keeps the limits it has as a subagent. `codex` runs `codex exec`: a role with Edit or Write gets `--sandbox workspace-write` and the repository's git folder, any other role `--sandbox read-only`. `subagent` starts nothing (below). Neither agent process sees the session token or the digest. [Model routing](model-routing.md) selects a capability tier by role and resolves it through the provider adapter.
- **Wakes.** `done` (the feature is complete), `handoff` (the session's tickets are used up), `waiting` (an assigned worker is still active), `stop` (the conductor stopped the run), `replan` (a re-plan or repair is needed: it still needs your yes), `ask-user` (a question only the user can answer), `lanes` (the run has lanes: `drive` runs one lane at a time, so build them by hand), `launcher` (an agent could not be run or timed out) and `unknown` (a conductor line `drive` does not know). Any other failure ends in one `WAKE stop`. The skill says what the session does for each.
- **The subagent fallback.** With `SKYWRIGHTS_LAUNCHER=subagent`, `drive` writes each role's prompt to a file and its reply file's name, records the half-done step in `.skywrights/state/spawn-<feature>.json` and wakes with `WAKE spawn`. The session spawns each named role as its own subagent, saves every reply into its reply file and runs `drive` again; `drive` reads the spawn file first, checks it, carries the step on and removes the file after its next `TRUST`.
- **The handoff file.** `.skywrights/state/handoff-<feature>.md` holds the line to run `drive` again (with the session token: the file is owner-only in the git-ignored state folder), the last wake, the flow files edited, where the run stands and the open follow-ups. A session that cleared its context reads it to carry on.
- **The progress log.** While `drive` waits it prints `PROGRESS <feature> ticket <NN> <step> <n> min` every 180 seconds of the run ( a new step does not restart the count) and appends it, and every `WAKE`, to `.skywrights/state/progress-<feature>.log`. The eval counts the wakes from it, and the `drive_status` MCP tool reads it ([MCP](block-integrations.md)).
- **The call timeout.** `drive` waits for each conductor call for (3 x the `Gate timeout:` minutes + 5) minutes, 95 by default (30 is used when it is `0`), so a long `next` is not given up on. `skywrights drive <feature> --print-timeout` prints `CALL-TIMEOUT <seconds>` and exits. The skill has the orchestrator relay the latest `PROGRESS` line every 3 minutes.
- **`--depth`.** `drive <feature> --depth "<story> <action> ... <reason>"` makes one `depth` call before the loop ([orchestrator depth](speed.md#orchestrator-depth)); a refusal prints its line and the run carries on.

A run that does not use `drive` runs the conductor step by step, as before.

The guides in `guides/` (installed to `.skywrights/guides/`) hold the protocol: how to build, review, write the brief, plan, review a plan and show. The skill holds only what differs per agent.

## See the graph

```bash
python3 scripts/flow-status.py csv-export --mermaid   the ticket graph, coloured by status; GitHub renders it in a pull request
python3 scripts/flow-status.py csv-export --json      every ticket with status, blockers and readiness, for other tools
bash examples/demo.sh                                 try it on a made up project, no setup needed
```

