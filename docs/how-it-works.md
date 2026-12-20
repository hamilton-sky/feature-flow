# How it works

[← README](../README.md) · [Docs index](README.md)

Follow a request from planning to the last review, including the checks, agent roles and optional graph.

The [managed delivery diagram](managed-delivery.md) connects the skill and conductor described here to the CLI, private checkpoints, final reports and optional GitHub draft. Use [the CI guide](ci.md) when a job needs to persist across runners.

## What is in the box

The feature-flow skill drives one Python conductor on Linux, macOS and Windows. The base installation uses the standard library. The optional `blocks` extra supplies JSON Schema validation, and the `mcp` extra supplies the read-only stdio server.

### How the layers fit together

| Layer | Responsibility |
|---|---|
| Managed CLI | Routes requests, checks approval, resumes the saved delivery and persists one decision per attempt. |
| Block catalog | Supplies versioned input and result schemas, scaffolds, and templates for the five modes. |
| Approved plan | Stores the feature promise, the ticket graph, command bindings, optional flow definition and specialty selections in Git. |
| Conductor | Admits a supported template, schedules tickets in the configured mode, composes role prompts from approved selections, runs verification and decides the next handoff. |
| Agent roles | Build, test, review or advise within the permissions of their assigned role. A specialty adds focus topics to that role. |
| CI controller | Restores Git and private state, retains the producing exit and JSON, supplies approved inputs and isolates publication credentials. |
| Evidence readers | The CLI, the Build tab and the read-only MCP server expose recorded progress. Replay reads check attempts and accepted flow repairs without dispatching work. |

An agent may propose a plan or request advice mid-run. The conductor checks an executable flow before work starts. Between steps, the orchestrator can propose changes to a running flow, including editing a single step in version 3. The conductor validates the whole proposal. Only a stricter change with prior authorization can be adopted automatically. Changes to reviewer context or scope need your approval. Ticket and feature acceptance remain the conductor’s responsibility. [Lifecycle diagram](block-flow-lifecycle.md) · [Block authoring and execution](block-flow.md)

## Planning

The same command plans when `plans/csv-export/` does not exist yet and builds when it does. Approval commits only the new plan folder and starts the build. You can ask to stop after planning.

**A clear request needs one plan approval.** Feature Flow prepares a brief from your conversation, then a fresh `feature-planner` reads the code and drafts the plan. A separate reviewer checks the draft unless the selected mode skips plan review. You see the scope, assumptions, checks, review result and any risks together in chat. Approve, edit or cancel. For a bug or an unsettled design, expect a diagnosis or design decision first.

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
 test-first check (script): Test first: yes needs a test-only        │
   commit that failed Test before the code                     fail ─┤
                                              │ pass                │
                                              ▼                     │
 review: one fresh reviewer subagent, sees only the ticket         │
 + diff: the spec checklist, then the code's quality; at level 3     │
 it also probes every input as a hostile caller               FAIL ─┤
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

**What the script checks and what it trusts.** The conductor verifies the build from the repo: the ticket file must say `resolved`, the tree must be clean and committed, and it runs the gate and the floor guard itself. It also runs the `check` block under each ticket's Done when and compares the exit code and printed text (a check with a `needs <what>` line, such as `needs network`, that fails is deferred instead: the reviewer is told it is not met, and it goes to `followups.md`), and for a `Test first: yes` ticket it proves the red test commit itself: it checks out the test-only commit in a throwaway worktree (with private copies of ignored dependency folders such as `node_modules` or `.venv`, excluding links), runs Test there, and requires it to fail before the code. The working copy itself is never checked out, reset or cleaned, so files written in it meanwhile stay. A failure of either goes back to the builder before any reviewer is started. It also checks that the reviewer changed no tracked file and made no commit (an edit is put back and the review given to a fresh reviewer, see Read only roles below). The review verdicts are different: each reviewer's reply is relayed by the session, which saves it to a file and hands it to `flow.py verdict`. The script reads `REVIEW: PASS` or `REVIEW: FAIL` from that reply; it cannot prove the session passed it on unedited. A paired review requires a separate file with one valid verdict from each assigned job for the same revision. A single-review ticket moves on after one PASS verdict. A ticket with no level (a plan from before 0.9.0) needs two, a spec review and then a quality review, unless the conductor judged it small. The size is measured from the repo (`git diff` against the commit the ticket started from), never taken from the builder.

**The gate: full or quick.** A full gate runs Build, Test and Lint. The plan sets when it runs. With an optional `Quick:` line in `commands.md` (a faster subset of `Test`), it runs Build, Quick and Lint after the tickets in the middle of a plan, and the full Build, Test and Lint after the last ticket, before a handoff, and under `FLOW_GATE_FULL=1`. Without `Quick:`, each scheduled gate uses the full suite. A `Gate: batch N` or `Gate: end` line moves the full gate to checkpoints instead (see [When the gate runs](speed.md#when-the-gate-runs-checkpoints)).

**Test-first evidence.** The conductor tries `Quick` first when configured. A missing runner, setup error or timeout cannot establish a failing test. Test discovery uses the same approved test patterns as the floor guard. For an ordinary nonzero exit without a recognizable assertion, the conductor checks that the test files stayed unchanged and looks for a passing run of the same command in an isolated checkout of the implementation or, for a silent check, the baseline. Use a test runner available in the isolated checkout. Dependency copies omit symbolic links, including linked virtual environment interpreters.

**Ticket levels.** The planner writes `Level: 1`, `2` or `3` in each ticket, the plan reviewer checks it against written rules, and you approve it with the plan.

| | Level 1 (light) | Level 2 (standard) | Level 3 (boundary) |
|---|---|---|---|
| For | tests, docs, prompt text, spikes, the acceptance ticket | ordinary feature code | auth, tokens, permissions, money and run limits, data loss, the flow's own code, anything a hostile caller reaches |
| Reviews | one combined review | one combined review, spec checklist first | one combined review that also probes every input as a hostile caller |
| Rework rounds | 1, then the run stops for you | 2; from round 3 only a `blocker` sends it back, majors go to `plans/<feature>/followups.md` and the ticket passes | `FLOW_MAX_REVIEW_ROUNDS` (3), then the run stops for you |

The gate does not depend on the level: it still runs Quick mid-plan and the full Test on the last ticket and before a handoff. Nobody but you can lower a level. The conductor reads `Level:` from the ticket as it was at the base commit, so a builder's edit does nothing (and the floor guard fails it). It raises the level from what it measures, never lowers it: `Review: full` and `Type: convert` make a ticket level 3, so does a diff that touches a path on the optional `Sensitive:` line of `commands.md` (frozen by the floor guard; `Floor: allow flow-edit` still allows the edit but no longer raises the level, so put the flow's own files on `Sensitive:`), and a level 1 diff over the small limits becomes level 2. A reviewer can raise it with a line `LEVEL: 3` above the verdict; a raise to 3 during a combined review adds a quality review. The log records `LEVEL-1`, `LEVEL-2` or `LEVEL-3` for each review round, and `feature-flow report` shows it.

**Paired reviews.** For levels 1 and 2 a pair may defer major and minor findings from the first round. Blockers, unmet requirements, scope violations and missing required test evidence still require rework.

**One review at level 3 too (0.23.0).** Before 0.23.0 a level 3 ticket got a spec review and then a separate quality review. In the first field run (two features, 19 separate spec reviews), every real catch came from the quality review: the spec review re-ran the Done when checks the conductor had already run and passed, and found nothing they had missed. So a level 3 ticket now gets one review, which does the spec checklist (marking bullets the conductor's check block covered as `MET (conductor)` instead of running them again) and then the quality review with the hostile caller probe. That saves a fresh reviewer per level 3 ticket. A reviewer that raises a ticket to level 3 in a combined review still adds a quality review after it, since it did not probe the change as level 3.

**One review for a small ticket (no level).** A ticket with no `Level:` line, from a plan written before 0.9.0, keeps the 0.8.0 rules. A ticket whose built diff is 3 files and 60 changed lines at most (the plan folder left out), and whose `check` block ran and passed, gets one combined review instead of the spec and quality reviews. The conductor measures the diff itself. `Review: full` in the ticket (as it was at the start), `Type: convert`, no `check` block, or the gate off (`Gate: off unsafe`) keep both reviews. Every other conductor check still runs on every ticket.

## The skill and the roles

| Skill | What it does |
|---|---|
| `feature-flow` | Turns the request into a brief, coordinates planning and review, then asks you to approve the plan. After approval it commits the plan, coordinates builders and reviewers, runs checks and reports the result. |
| `architect-review` | Architecture review of a file, diff or feature, with severity rated findings. Reads `CLAUDE.md` or `AGENTS.md` for the project's own rules. |
| `automation-design` | Blueprint for an automation pipeline. Hands off to `feature-flow` for the plan. |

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

`verdict`, the consult answer and `decide` read a reply through one parser, `feature_flow/conductor/contract.py`. The last line of each kind counts, and lines that are indented or inside a closed code fence are examples, not endings. A reply with only the old last line still works: it stands for the status in the table (`REVIEW: PASS` is `done`, `ANSWER: USER` is `ask` with `ASK: user`). When both are there and they disagree, or `STATUS: ask` has no `ASK:` line, or the status is not one of the role's, the reply counts as a problem and the step is handed out again as `RETRY <problem>`. `STATUS: blocked` also gives no verdict: the problem carries your `EVIDENCE:` text as the reason.

Every prompt carries a `## Do and don't` section (built by `contract.block(role)`) with the contract lines to end with, a rule to put what you ran on the `EVIDENCE:` line, and what the role must not do: run a conductor command (`start`, `next`, `verdict`, `resume`, `scripts/flow.py` and the rest), or set a ticket's `Status:` to anything but `open` or `resolved`. Only the orchestrator, the session that started the step, runs conductor commands. Read only roles are also told not to edit a file or commit.

**Read only roles.** The reviewers, the consultants (`flow-architect`, `flow-designer`, `flow-po`, `flow-advisor`), the brainstorm helpers (`flow-skeptic`, `flow-lens`) and `flow-scout` have no Edit or Write tool, and in Claude Code a `PreToolUse` hook in their role file blocks shell commands that change files or the repository: git commands that write (`commit`, `add`, `stash`, `checkout`, `reset` and the like), `sed -i`, `rm`, `mv`, `cp`, `touch`, `tee` and output redirected into a file other than `/dev/null` or `/tmp/`. The hook reads the command's text, so a program that writes files itself (a test runner updating snapshots, a script) still gets through, and Claude Code ignores hooks in a plugin's agents. A Codex subagent cannot be limited at all: Codex gives every child its parent's sandbox. So the conductor is the backstop everywhere: when a reviewer or consultant leaves a tracked file changed, it saves the change as `.feature-flow/state/edit-<feature>-<NN>.patch`, puts the files back, throws that answer away and hands the same review to a fresh reviewer, with a note saying why (`EDIT-UNDONE` in the log). A second edit in a row stops the run, and so does a commit, which it cannot undo safely. A planner's draft reaches `plans/` only through `plan-accept`. On Codex the planner can research the web only if web search is on; otherwise it plans from the code and says so. The Codex planning path has not been run by hand.

### The drive script

`feature-flow drive <feature>` runs the routine loop so the orchestrating session does not spend its context on it. It is a client of the conductor, as `feature-flow blocks propose` is: every call goes through `flow-trust.py`, and the digest of one call is passed to the next. Start it with the session's token and the latest digest:

```sh
FLOW_TRUST=<digest> FLOW_SESSION=<token> FLOW_INVOKE=/feature-flow feature-flow drive <feature>
```

It runs `scouts`, `prompt`, the agents, `verdict` and `next` in turn, and ends with two lines: `TRUST <digest>` (keep it) and `WAKE <reason>: <what to do>`.

- **Launchers.** `claude` (the default) starts each role as a headless `claude -p` process with the role file's own tools (`--allowedTools`) and, for a read only role, its `PreToolUse` hook, so it keeps the limits it has as a subagent. `codex` runs `codex exec`: a role with Edit or Write gets `--sandbox workspace-write` and the repository's git folder, any other role `--sandbox read-only`. `subagent` starts nothing (below). Neither agent process sees the session token or the digest. [Model routing](model-routing.md) selects a capability tier by role and resolves it through the provider adapter.
- **Wakes.** `done` (the feature is complete), `handoff` (the session's tickets are used up), `waiting` (an assigned worker is still active), `stop` (the conductor stopped the run), `replan` (a re-plan or repair is needed: it still needs your yes), `ask-user` (a question only the user can answer), `lanes` (the run has lanes: `drive` runs one lane at a time, so build them by hand), `launcher` (an agent could not be run or timed out) and `unknown` (a conductor line `drive` does not know). Any other failure ends in one `WAKE stop`. The skill says what the session does for each.
- **The subagent fallback.** With `FLOW_LAUNCHER=subagent`, `drive` writes each role's prompt to a file and its reply file's name, records the half-done step in `.feature-flow/state/spawn-<feature>.json` and wakes with `WAKE spawn`. The session spawns each named role as its own subagent, saves every reply into its reply file and runs `drive` again; `drive` reads the spawn file first, checks it, carries the step on and removes the file after its next `TRUST`.
- **The handoff file.** `.feature-flow/state/handoff-<feature>.md` holds the line to run `drive` again (with the session token: the file is owner-only in the git-ignored state folder), the last wake, the flow files edited, where the run stands and the open follow-ups. A session that cleared its context reads it to carry on.
- **The progress log.** While `drive` waits it prints `PROGRESS <feature> ticket <NN> <step> <n> min` every `FLOW_PROGRESS` seconds of the run (180 by default; a new step does not restart the count) and appends it, and every `WAKE`, to `.feature-flow/state/progress-<feature>.log`. The eval counts the wakes from it, and the `drive_status` MCP tool reads it ([MCP](block-integrations.md)).
- **The call timeout.** `drive` waits for each conductor call for (3 x `FLOW_GATE_TIMEOUT` + 5) minutes, 95 by default (30 is used when `FLOW_GATE_TIMEOUT` is `0`), so a long `next` is not given up on. `feature-flow drive <feature> --print-timeout` prints `CALL-TIMEOUT <seconds>` and exits. The skill has the orchestrator relay the latest `PROGRESS` line every 3 minutes.
- **`--depth`.** `drive <feature> --depth "<story> <action> ... <reason>"` makes one `depth` call before the loop ([orchestrator depth](speed.md#orchestrator-depth)); a refusal prints its line and the run carries on.

A run that does not use `drive` runs the conductor step by step, as before.

The guides in `guides/` (installed to `.feature-flow/guides/`) hold the protocol: how to build, review, write the brief, plan, review a plan and show. The skill holds only what differs per agent.

## See the graph

![The animated ticket graph for the demo plan: five of ten tickets resolved, two ready, one in progress](flow-view.png)

*The page `flow-view` writes, shown for the demo plan from `examples/demo.sh`: resolved tickets in green, ready ones in amber, the one being worked in blue, the rest waiting. Press Replay to watch the run back from git history.*

```bash
python3 scripts/flow-view.py csv-export            write the page and open it (or: feature-flow view csv-export)
python3 scripts/flow-view.py csv-export --watch    keep it updating while tickets are built
bash examples/demo.sh --open                    try it on a made up project, no setup needed
```

One self contained HTML file: no server, no libraries, no network, light and dark. It is written to `.git/flow-<feature>.html`, so it never dirties the tree (`--out FILE` writes it elsewhere).

```
  01 types ──► 02 service ──► 04 acceptance        ● resolved  ◉ ready (pulses)
        └────► 03 wire ──────────┘                 ◌ being worked (spins)  ○ waiting
  ▶ replay ──●──────●─────○──────────   drag to scrub through the run
```

- **Layered left to right**, so the order of work is visible. Dashes flow along the edges into tickets that are ready to start.
- **Replay** plays the run back from git history: tickets turn green in the order they resolved, and a ticket sent back by the gate, the guard or the reviewer flashes red.
- **Hover or click** a ticket for its blockers, Done when, Answer, and the rounds it was sent back.
- **Keys:** space plays or pauses, the arrows step, End shows now, `t` switches theme. Reduced motion is respected.
- **Safe by construction:** ticket text comes from files an agent wrote, so it is escaped when embedded and only ever inserted as text.
- `flow-status.py <feature> --json` prints the same data for other tools. Mermaid (`--mermaid`) remains the choice for pull requests, because GitHub renders it.
