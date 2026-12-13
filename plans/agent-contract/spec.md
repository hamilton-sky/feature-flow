# agent-contract — Spec

## Problem

Every agent the conductor starts ends its reply its own way, set by its own guide and prompt: `REVIEW: PASS|FAIL|ASK <role>`, `PLAN: READY|QUESTIONS`, `PLAN-REVIEW: PASS|FAIL`, `ANSWER: GIVEN|USER` with `RULING: ...`, `LENS: DONE`, `SKEPTIC: DONE`, `DECIDE: <option> <reason>`, or nothing at all (builder, tester, scouts). The conductor reads these in three places (`phases/review.py`, `phases/ask.py`, `block_decide.py`), and nothing tells an agent what it must never do. So the prompts and the conductor drift apart. In the agent-context run this caused three stalls:

- **Bug A.** `--after-build 07 <sha>` (a ticket number, not its path) made `scripts/flow-trust.py` print `STOP flow files changed since the last step: ...`, which reads like tampering. `allows_flow_edit` cannot read `<sha>:07` with `git cat-file blob`, returns False, and the refusal falls through to the generic "changed" diagnosis.
- **Bug B.** For a ticket with `Check: none` (the acceptance-fix ticket `schedulers/end.py` writes), the reviewer's conductor notes said only "the conductor ran no Done when checks". The gate had run and passed the whole Test command at the reviewed HEAD, but `buildchecks.Gate.run` returns no note on a pass, so the review guides' `MET (conductor)` rule never fired and the reviewer failed the "Test command passes" bullet. Ordinary tickets have the same gap: a ticket with a check block gets "the conductor ran N Done when check(s) and all passed", which says nothing about the gate, so any prose bullet about the Test command is equally exposed. Only a check line that is exactly a gate command with no `prints` (`DONEWHEN-GATE`) is told.
- **Bug C.** A planner told the last ticket to set `parked`. `phases/build.py` `Build.judge` treats any status outside `tickets.DONE` as unfinished and hands the build out again, and the conductor's own acceptance route (`schedulers/end.py`) starts only once every ticket is resolved, so the run looped until a plan repair. Nothing in the plan lint rejects such text.

## Goal and the bar

One return contract for every agent the conductor starts (builder, every reviewer pass, tester, scouts, the consult roles, planner, plan reviewer, and the brainstorm lens, skeptic and Block Flow decider prompts the conductor also builds): a status (`done`, `fail`, `ask` or `blocked`), evidence, and an optional ask naming a target role, with a question. One module in the conductor holds it, parses every reply the conductor reads, and generates a short `## Do and don't` section in every prompt the conductor builds. The old last lines keep working: the contract wraps them. Only the orchestrator (the session that runs the conductor) issues conductor commands; no agent prompt and no ticket text does, and the plan lint rejects ticket text that tries.

**The bar:** `bash tests/run.sh` prints `0 failed`. That includes new tests that show every prompt the conductor builds carries the `## Do and don't` section and the contract's ending, and tests for bugs A, B and C.

## Stories

### Story 1: Every agent prompt ends with the contract

**As an** orchestrator, **I want** every prompt the conductor builds to say how the agent ends its reply and what it must never do, **so that** no agent runs conductor commands or sets conductor states, and every reply ends the same way.

- [ ] Each of these prompts contains the heading line `## Do and don't` exactly once (a pair review's prompt once in each of its two parts): the BUILD prompt (single ticket, retry, lane and batch); the REVIEW prompt of each pass (spec, quality, single, both parts of a pair); the feature review prompt; the TEST prompt (writing tests and changing ruled tests); the ASK prompt for each role (`architect`, `designer`, `po`, `tester`, `reviewer`); every scout prompt (build, review and consult phases, and the plan scouts `flow-scout` and `flow-web`); `plan-prompt`, `plan-review-prompt`, `replan-prompt` (fold, repair, and repair while a Block Flow is active, which `block_repair.repair_prompt` builds) and `consult-prompt`; `brainstorm-prompt` for every helper (`scout`, `web`, `architect`, `designer`, `po`, `skeptic` and each lens); and the Block Flow `decide <step> prompt` for a decide step.
- [ ] Under the heading, a `Do:` list and a `Don't:` list. The `Do:` list gives the role's ending lines (Interfaces). The `Don't:` list holds at least the two rules every role gets (Interfaces, Do and don't), each with its reason after a colon.
- [ ] Each prompt still names its role's old last line in backticks where it has one (for example `` `REVIEW: PASS` ``, `` `PLAN: READY` ``, `` `PLAN-REVIEW: FAIL` ``, `` `ANSWER: USER` ``, `` `LENS: DONE` ``, `` `SKEPTIC: DONE` ``), and the brainstorm prompts still end with the same text they end with today.
- [ ] No source file under `feature_flow/` other than the contract module holds the words `final reply must end`: every ending sentence comes from the contract.
- [ ] The Block Flow repair prompt (`replan-prompt repair` while a Block Flow is active) still starts `Add in-scope named verification`, asks the agent only to edit `flow.json`, and says the session that started it runs `repair-check`, commits on the user's approval and runs `next`. It never tells the agent to run them.
- [ ] A review prompt's `Do:` list says to write `MET (conductor)` only for a bullet a conductor note says passed at the commit under review.
- [ ] The planner prompts' `Do:` list says a ticket that proves the bar records its results in its Answer and resolves, because the conductor runs the acceptance tests itself.

### Story 2: The conductor reads every ending in one place

**As an** orchestrator, **I want** one parser for every agent's reply, **so that** a contract ending and an old ending mean the same thing.

- [ ] `feature_flow.conductor.contract.parse(text, role)` returns the status, evidence, ask target, old last line and any problem for a reply of each role key in `contract.ROLES`.
- [ ] A reviewer reply that ends only with `REVIEW: PASS`, `REVIEW: FAIL` or `REVIEW: ASK <role>` is recorded by `verdict` exactly as today (`OK`; the log gets `VERDICT-PASS`, `VERDICT-FAIL` or `VERDICT-ASK:<ROLE>`).
- [ ] A reviewer reply with `STATUS: fail`, `EVIDENCE: ...` and then `REVIEW: FAIL` is recorded as a fail. A reply whose `STATUS:` line disagrees with its `REVIEW:` line (`STATUS: done` over `REVIEW: FAIL`), or whose `ASK:` role differs from the `REVIEW: ASK` role, gets `RETRY` with a line that names both, and no verdict is recorded.
- [ ] A reviewer reply that ends `STATUS: blocked` and `EVIDENCE: <why>` with no `REVIEW:` line gets `RETRY blocked: <why>`. The existing retry limit then stops the run, as it does for a reply with no verdict.
- [ ] A consultant reply ending `ANSWER: GIVEN` or `ANSWER: USER`, with or without `RULING: TEST WRONG|CODE WRONG` above it and with or without contract lines, is recorded as today. A decide reply's `DECIDE: <option id> <reason>` line is read as today.
- [ ] Lines the parser does not know are ignored wherever they are, including a line the agent harness puts in front of a reply. A pair review's file (two replies, one after the other) still gives one verdict per reply.

### Story 3: A reviewer is told the gate result

**As a** reviewer, **I want** the conductor to tell me whether its gate passed the whole Test command at the commit I review, **so that** I do not fail a bullet the gate already proved, and do not trust a pass that never happened.

- [ ] When the conductor's gate ran the whole Test command (`GATE-FULL` then `GATE-PASS`) at the commit under review, every REVIEW prompt for that commit (each pass and both parts of a pair) carries a conductor note that says the gate ran the whole Test command at that commit, that it passed, and that a Done when bullet asking for the Test command (or part of it) to pass counts as `MET (conductor)`. This holds for a ticket with `Check: none`, for a ticket with a check block, and for the acceptance-fix ticket `schedulers/end.py` writes.
- [ ] When the gate ran only the Quick command, failed, or ran at another commit, the note says the gate did not pass the whole Test command at the commit under review, and never says `MET (conductor)`.
- [ ] With the gate off, the note says the gate is off for this run.
- [ ] The feature review prompt carries the same note for the HEAD it reviews.

### Story 4: A wrong after build ticket stops with its cause

**As an** orchestrator, **I want** a mistyped `--after-build` ticket to stop with a message that says so, **so that** I do not read a typo as tampering.

- [ ] When the flow files changed since the last step (so the flow-edit path is needed) and the ticket named after `--after-build` cannot be read at `<sha>` (a ticket number such as `07`, a missing path, a path outside the repo, or a sha that is not a commit), `scripts/flow-trust.py` exits 1 and prints a `STOP` line that says it cannot read that ticket at that sha and shows the form `--after-build <ticket path> <sha>`. It does not print `flow files changed since the last step`.
- [ ] No flow edit is accepted in that case: the conductor does not run, and no `FLOW-EDIT` line is printed.
- [ ] A readable ticket that allows `flow-edit` is accepted as today. A readable ticket that does not allow it gets the same refusal as today.
- [ ] When nothing changed since the last step, `--after-build` with any ticket is accepted and ignored as today (`test_after_build_is_accepted_and_ignored` in `tests/py/test_trust_runner.py`).
- [ ] The skills that pin the sha256 of `scripts/flow-trust.py` pin the new one, and the skills run it.

### Story 5: The plan lint rejects conductor commands in tickets

**As a** user, **I want** `--lint` to refuse a ticket that sets a conductor state or runs a conductor command, **so that** a plan can never loop the run as the parked last ticket did.

- [ ] `python3 scripts/flow-status.py <feature> --lint` exits 1 and names the ticket and line for ticket text (above its `## Answer`) that sets a conductor state or runs a conductor command, by the patterns in Interfaces. Examples: a line `Set the last ticket's Status: parked.`, a line `mark this ticket wontfix when the bar fails`, a check block line that runs the conductor's `next`, `verdict` or `reset` through `scripts/flow.py`, `feature-flow resume`.
- [ ] `--check` (without `--lint`) does not run this rule.
- [ ] The header's own `Status:` line is never flagged, whatever its value (a re-plan marks folded tickets `Status: parked (folded into NN)`). Text under `## Answer` and every section after it is never flagged.
- [ ] The acceptance-fix ticket `schedulers/end.py` writes and the feature-review fix ticket `phases/final.py` writes both pass the rule. A ticket that names `scripts/flow.py` or `scripts/flow-trust.py` as a file to change passes.
- [ ] `plan-accept` refuses a draft that breaks the rule (it runs the `--lint` rules).

## Scope

In: the contract module and its parser; the parser wired into the three places the conductor reads replies (`verdict` for reviews and consults, `decide`); the `## Do and don't` section and contract ending in every prompt the conductor builds; the gate note in every review prompt (bug B); the `--after-build` stop (bug A) and the re-pinned sha256; the plan lint rule (bug C); guides/plan.md and guides/plan-review.md saying a "prove the bar" ticket records its results and resolves; the role files, the guides' reply endings, their installed copies in `.claude/` and `.agents/`; the docs and release 0.53.0.

Not in scope, and where it lives instead:
- The thin orchestrator script, stories, review depth per story, and lightening the flow: features 2 to 4 of the same effort.
- The conductor reading builder, tester, scout, planner, plan-reviewer, lens and skeptic replies: today the session reads those, and `contract.parse` is ready for the orchestrator script (feature 2) to call.
- Making `Build.judge` treat a builder that sets `parked` differently: the lint and the Do and don't section stop the text that caused it; the loop guard is the orchestrator's (feature 2).
- The `ask_human` text of a Block Flow step: it is the session's own question to the user, not an agent prompt.
- The "Local live page (Codex)" sections of `guides/plan.md` and `guides/build.md`: they stay as they are. `brainstorm-page` is not a conductor command, so they do not break the new rules, and removing them would take a feature away from Codex users, which the brief does not ask for.

## Happy path

1. The conductor builds a prompt → `contract.block(role)` adds the `## Do and don't` section and `contract.ending(role)` writes its ending sentence → the agent ends with `STATUS:`, `EVIDENCE:`, (`ASK:`) and its old last line.
2. The session saves a reviewer's or consultant's reply and runs `verdict` → `contract.parse` reads it → the conductor records the same verdict it records today, or `RETRY` with the reason.
3. After a build, the gate passes the whole Test command at HEAD → the conductor remembers it → the REVIEW prompt's notes say so → the reviewer writes `MET (conductor)` for the Test command bullet.
4. The planner writes the draft → `--lint` rejects any ticket that sets a conductor state or runs a conductor command → the planner fixes it before `plan-accept`.
5. The session passes a ticket number to `--after-build` after a flow-edit build → `flow-trust.py` stops with the cause and the right form → the session runs it again with the ticket's path.

## Edge cases

| Trigger | Expected behaviour | Handled in ticket |
|---|---|---|
| Reply has the harness marker line first, or other unknown lines between the contract lines | ignored; the contract and old lines are still read | 01 |
| `STATUS: done` with `REVIEW: FAIL` | `RETRY`, naming both lines; no verdict | 01 |
| `REVIEW: ASK po` with `ASK: architect` | `RETRY`, naming both; no verdict | 01 |
| Reviewer writes `STATUS: blocked` and no `REVIEW:` line | `RETRY blocked: <evidence>`; the existing attempt limit stops the run | 01 |
| Pair review file holds two replies | one parse per reply; the pair verdict rule is unchanged | 01 |
| Contract lines indented, bulleted or in a code fence | not read, as the old last lines are not read today | 01 |
| A prompt built for a lane | the section is in it once, after the lane rewrite | 02 |
| Batch build prompt | the section once, for the builder | 02 |
| Gate ran Quick only (checkpointed gate) | note says the whole Test command did not pass at this commit | 03 |
| Gate passed, then a commit landed before the review (a consult answer) | the note compares the gate's commit with the reviewed commit and says it did not pass at this commit | 03 |
| Batch gate (`schedulers/batch.py`) passed at HEAD, then the feature review | the feature review note says it passed at that HEAD | 03 |
| Lane merge gate, then the feature review at a later HEAD | the note says it did not pass at this commit (the safe side) | 03 |
| `--after-build 07 <sha>` with no flow change | accepted and ignored, as today | 04 |
| `--after-build ../outside.md <sha>` or a sha that is not hex | the new STOP; never a flow edit | 04 |
| Header `Status: parked (folded into 03)` after a re-plan | not flagged | 05 |
| A ticket body that names `scripts/flow-trust.py` as the file to change | not flagged (no command word follows the feature word) | 05 |
| A ticket's appended `## Review findings` holding `REVIEW: FAIL` | not read: it is after `## Answer` | 05 |

## Design

```
 prompt builders ----------------------------+
 (prompts.build/feature_review/tester/plan/   |  contract.block(role)
  replan, scouts.prompt, Ask.prompt,          |  contract.ending(role)
  planning.consult/brainstorm, block_decide,  |
  block_repair.repair_prompt)                 v
                                     [ contract.py ]  ROLES table
 reply file --verdict/decide-->  contract.parse(text, role)
                                     |  Reply(status, evidence, ask,
                                     v        legacy, level, ruling, problem)
              review.record_verdict / Ask.record_answer / block_decide
                                     |
                       mismatch or blocked --> "RETRY <why>"

 Gate.run / batch gate --record--> gate_at (state) --> gate_note(c, sha)
                                     |                   |
                                     v                   v
                         Review.prompt notes      Final.prompt notes

 flow-trust.py supervise: digest differs, --after-build given,
   ticket unreadable at sha --> STOP <cause> (no flow edit)

 flow-status --lint --> lint.conductor_text(g) --> error per line
```

How it fits:

- `feature_flow/conductor/contract.py` (new) holds the contract as data: the statuses, the ask targets, and per role key the old last line pattern and the statuses it may use. It renders the section and the ending, and parses replies. `replies.py` keeps `section_after`, `demote`, `prompt_files` and `SECOND`; its `VERDICT` and `ANSWER` patterns move into the contract (re-exported if a caller still imports them), and `section_after` also stops at a contract line. `review.py` (`record_verdict`, and its `LEVEL:` line), `ask.py` (`record_answer`, and its `RULING:` line) and `block_decide.py` (`_reply`) call `contract.parse`.
- Every prompt builder adds `contract.block(role)` just before its task part (the `---` and `Your task:` part, or the scout's `ROLE:` part), and its ending sentence comes from `contract.ending(role)`. A prompt keeps its old last sentence, so a test that checks how a prompt ends still holds. `prompts.py` is at 354 lines and the conductor limit is under 400, so the text lives in `contract.py`.
- Bug B: `buildchecks.Gate.run` and the batch gate in `schedulers/batch.py` record what passed and at which commit in the run state. `buildchecks.gate_note(c, sha)` turns that into one sentence. `Review.prompt` adds it to the notes for `review_sha`, and `Final.prompt` adds it for the review's HEAD. The note is computed when the prompt is built, so a commit between the gate and the review can never make it claim a pass.
- Bug A: `flow-trust.py` gets a function that reads the ticket's blob at the sha (the `allows_flow_edit` read, unchanged), and `supervise` stops with the new message when the digest differs, `--after-build` was given and that read fails. The stop comes before `diagnose`. `allows_flow_edit` keeps returning False for an unreadable ticket.
- Bug C: a new lint step in `feature_flow/plan/lint.py`, run only by `lint()` (`--lint` and `plan-accept`).

No `flow.json` is part of this plan: the feature adds no step, route or check at the conductor's boundaries.

### Decisions

- **Wrap or replace the old last lines** — options: A) the contract lines (`STATUS:`, `EVIDENCE:`, `ASK:`) go just above the old last line, which stays the last line for roles that have one; B) `STATUS:` replaces the old line. Chosen: A (the brief's Unsure line kept). Why: every guide, skill, test and recording that reads `REVIEW: PASS` or `PLAN: READY` keeps working, and a pair review's file can still be split at its old last lines. Roles with no old line (builder, tester, scouts) end with the contract lines.
- **Consult ANSWER lines join the contract** — kept (the brief's Unsure line): `ANSWER: GIVEN` is `done`, `ANSWER: USER` is `ask` with target `user`, and `RULING:` stays a line above them that the same parser reads.
- **Wire format** — options: A) flush-left `KEY: value` lines, as today's last lines are; B) a JSON object at the end of the reply. Chosen: A. Why: a Claude Code subagent's final text has no enforced schema, and the harness may put a marker line in front of it without rewording anything (docs: https://code.claude.com/docs/en/sub-agents). Line patterns that ignore unknown lines survive that, and match how `verdict` reads replies today. Structured outputs, which constrain a reply to a JSON schema, are a Messages API feature (`output_config.format`), not something the conductor can ask of a subagent (docs: https://platform.claude.com/docs/en/build-with-claude/structured-outputs).
- **When contract and old line disagree** — options: A) `RETRY` naming both; B) the old line wins. Chosen: A. Why: a reply that says two things has no verdict a stranger could defend. `RETRY` is the path a missing verdict already takes, and its attempt limit stops the run.
- **What `blocked` does in the conductor** — options: A) `RETRY blocked: <evidence>`, so the existing attempt limit stops the run with the evidence in the log; B) stop the run at once. Chosen: A. Why: no new stop path, and a passing cause (a slow tool) gets its retry.
- **Do and don't wording** — each `Do` says what to do, and each `Don't` gives its reason after a colon. Official prompting guidance says to tell Claude what to do rather than what not to do, and that an instruction with its reason works better than a bare rule (docs: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-4-best-practices).
- **Where the section goes** — options: A) just before the task part; B) at the very end of the prompt. Chosen: A. Why: the task part's last sentence, which tests and the brainstorm callers check, stays last. Scout findings, rules notes and the brief, which some callers append after the task, keep their place.
- **Where the contract lives** — `feature_flow/conductor/contract.py`, beside `replies.py`. The plan lint (in `feature_flow/plan/`, which may not import the conductor) keeps its own command list, and a test pins that list to `feature_flow/cli.py` `COMMANDS`.
- **Where the gate result reaches the reviewer** — options: A) a conductor note computed when the review prompt is built, from a gate record in the run state; B) a note returned by `Gate.run` into the saved review notes. Chosen: A. Why: B would claim a pass even after a commit lands between the gate and the review, and would not reach the feature review. The note's words ("the gate ... passed" and `MET (conductor)`) match the rule the review guides already have, so the guides need no new rule for it.
- **When the `--after-build` stop fires** — options: A) only when the digest differs and the flow-edit path is needed; B) whenever `--after-build` names an unreadable ticket. Chosen: A. Why: with no flow change the argument has no effect, and `test_after_build_is_accepted_and_ignored` pins that today. A only replaces the misleading message on the path where it appeared.
- **What the lint rule matches** — options: A) narrow patterns, a status assignment to a conductor-owned word, or a conductor command after the script and a feature word; B) any mention of a status word or a command word. Chosen: A. Why: B would refuse this repository's own tickets, which name `scripts/flow.py` and the word `parked` as things to change.
- **The Block Flow repair prompt** — options: A) give it the planner's section and reword its last steps so the agent edits `flow.json` and the session runs `repair-check`, commits and runs `next`; B) leave it out as text the session reads itself. Chosen: A. Why: the skill hands every `replan-prompt repair` output to a `feature-planner` subagent, so it is an agent prompt, and the brief asks for the section in every prompt. Today it tells that agent to run `repair-check` and `next`, which the new Don't rule forbids. `docs/block-flow.md` already says the session runs them, and the only test that reads its text (`tests/py/test_block_execution.py`) checks `Add in-scope`, which stays.
- **The skills** — no new orchestrator text in `skills/`: the skill already makes the session the only caller of the conductor. The skills change only for the re-pinned sha256.

## Interfaces

**Contract lines** (flush left, one per line, at the end of the reply, in this order, the old last line after them where the role has one):

```
STATUS: done | fail | ask | blocked
EVIDENCE: <one line: the command run and what it printed, or the file and line read>
ASK: <architect | designer | po | tester | reviewer | user>     (only with STATUS: ask; the question goes under a `## Question` heading above these lines)
```

**Role keys** (`contract.ROLES`), the statuses each may use, its old last line, and how they map:

| Role key | Prompts | Statuses | Old last line | Map |
|---|---|---|---|---|
| `builder` | BUILD (single, retry, lane, batch) | done, ask, blocked | none | ask also needs the ticket's `## Ask: <role>` section, which the conductor reads |
| `reviewer` | REVIEW spec, quality, single, pair parts; feature review | done, fail, ask, blocked | `REVIEW: PASS`, `REVIEW: FAIL`, `REVIEW: ASK <role>` | PASS=done, FAIL=fail, ASK r=ask r; blocked has no old line |
| `tester` | TEST | done, blocked | none | |
| `scout` | scouts of every phase, plan scouts, brainstorm scout and web | done, blocked | none | |
| `consultant` | ASK for architect, designer, po, tester, reviewer; `consult-prompt`; brainstorm architect, designer, po | done, ask, blocked | `ANSWER: GIVEN`, `ANSWER: USER` (`RULING: TEST WRONG` or `RULING: CODE WRONG` above it) | GIVEN=done, USER=ask user |
| `planner` | `plan-prompt`, `replan-prompt` (fold, repair, and the Block Flow repair) | done, ask, blocked | `PLAN: READY`, `PLAN: QUESTIONS` | READY=done, QUESTIONS=ask |
| `plan-reviewer` | `plan-review-prompt` | done, fail, blocked | `PLAN-REVIEW: PASS`, `PLAN-REVIEW: FAIL` | PASS=done, FAIL=fail |
| `lens` | brainstorm lens | done, blocked | `LENS: DONE` | DONE=done |
| `skeptic` | brainstorm skeptic | done, blocked | `SKEPTIC: DONE` | DONE=done |
| `decider` | Block Flow `decide <step> prompt` (decide kind) | done, blocked | `DECIDE: <option id> <reason>` | DECIDE=done |

A reviewer reply may also hold `LEVEL: 1|2|3` lines; the same parser reads them, and the highest counts, as today.

**Module `feature_flow.conductor.contract`** (new):

- `STATUSES = ("done", "fail", "ask", "blocked")`, `TARGETS = ("architect", "designer", "po", "tester", "reviewer", "user")`, `ROLES` (the table above).
- `parse(text, role) -> Reply` with fields `status` (one of `STATUSES`, or `None`), `evidence` (str), `ask` (a target or `None`), `legacy` (the old last line's text and groups, or `None`), `level` (int or 0), `ruling` (`"test"`, `"code"` or `""`) and `problem` (`""`, or the sentence `verdict` prints after `RETRY`). The last matching line of each kind counts. Unknown lines are ignored. For a role with an old last line, a reply without it and without `STATUS: blocked` has `status None` and problem `no <word> verdict` (as today's `RETRY no review verdict` and `RETRY no answer`).
- `parse_each(text, role) -> [Reply]`: one `Reply` per reply in a file that holds several, split after each old last line (a pair review).
- `block(role) -> str`: the section, starting with the line `## Do and don't`.
- `ending(role, ...) -> str`: the sentence that ends the task part. It names the contract lines and, where the role has one, ends with the old last line(s) in backticks, as each prompt ends today.

**Do and don't (required content).** Every role's `Do:` list says to end the reply with its contract lines (flush left, nothing after them), and to put the command and what it printed on the `EVIDENCE:` line. Every role's `Don't:` list holds these two, with their reasons:

- Don't run a conductor command (`start`, `next`, `prompt`, `verdict`, `reset`, `resume`, `fast`, `mode`, `propose`, `decide`, `plan-accept` and the rest of `scripts/flow.py`, `scripts/flow-trust.py`, `feature-flow resume`, `feature-flow blocks propose`): only the orchestrator, the session that started you, runs them, and a second caller breaks the run's state.
- Don't set a ticket's `Status:` to `parked`, `wontfix` or a waiting word, or write text that tells anyone to: the conductor treats every status but `resolved` as unfinished and hands the build out again.

Role additions:

- builder: `Do` set `Status: resolved` when Done when holds, or leave it `open` with an Attempt note; to ask, add the ticket's `## Ask: <role>` section and end `STATUS: ask` with `ASK: <role>`.
- reviewer: `Do` write `MET (conductor)` only for a bullet a conductor note says passed (the gate or the ticket's check block) at the commit you review; to ask, put the question under `## Question` and end `STATUS: ask`, `ASK: <role>`, `REVIEW: ASK <role>`. `Don't` edit a file or commit: your reply is your only output.
- planner: `Do` have the ticket that proves the bar run it, record the results in its Answer and set `Status: resolved` even when a command fails, because the conductor runs the acceptance tests itself once every ticket is resolved.
- every read-only role (reviewer, scout, consultant, plan-reviewer, lens, skeptic, decider): `Don't` edit a file or commit.

The exact wording is the builder's, within these lines, and stays short (about 12 lines).

**Gate note** (`feature_flow.conductor.buildchecks.gate_note(c, sha) -> str`). One sentence:

- passed at `sha`: contains `the conductor's gate ran the whole Test command` (with the command in backticks), `at commit <sha12>`, `passed`, and `count a Done when bullet that asks for the Test command, or a part of it, to pass as MET (conductor)`;
- otherwise: contains `the conductor's gate did not pass the whole Test command at commit <sha12>`, and says to run such a bullet yourself;
- gate off: the existing `GATE_OFF` meaning, worded for a reviewer.

`Review.prompt` and `Final.prompt` put it into the notes they pass, so it appears after `The conductor notes:`.

**`scripts/flow-trust.py`**: new message constant, printed as a `STOP` line, holding the ticket as given, the sha, and the form `--after-build <ticket path> <sha>`; for example `STOP --after-build cannot read the ticket 07 at abc123: give the ticket's path from the BUILD line, as --after-build <ticket path> <sha>`. Exit 1. The sha256 is pinned in `skills/feature-flow/SKILL.md`, `adapters/codex/feature-flow/SKILL.md`, their installed copies `.claude/skills/feature-flow/SKILL.md` and `.agents/skills/feature-flow/SKILL.md`, and `feature_flow/commands/blocks.py` (`_RUNNER_PIN`).

**Plan lint rule** (in `feature_flow/plan/lint.py`, run by `lint()`). It reads each ticket's lines from the top to the first line that starts with `## Answer`, skipping the header's first `Status:` line in the first 20 lines. It reports one error per offending line: `<ticket label>: line <N> sets a conductor state or runs a conductor command (<the matched text>): only the orchestrator does that. A ticket records its results and resolves (plan guide, ticket rule 14)`. A line offends when, ignoring case and backticks:

- it holds `Status:` followed by one of `parked`, `wontfix`, `needs-triage`, `needs-info`, `ready-for-human`, `waiting` (the words `tickets.STATUS_WORDS` maps to parked or waiting); or
- it holds `set`, `mark`, `change` or `move`, followed within 60 characters on the same line by one of `parked`, `wontfix`, `needs-triage`, `needs-info`, `ready-for-human`; or
- it holds `flow.py` or `flow-trust.py`, then optionally `--after-build` and its two words, then one word (the feature), then one of the conductor commands in `feature_flow/cli.py` `COMMANDS`; or
- it holds `feature-flow` followed by `resume`, `reset`, `start`, `next`, `verdict` or `blocks propose`.

**Commands a test can drive:** `python3 scripts/flow.py <feature> prompt [lane] [file]`, `verdict <file> [lane]`, `scout-prompt <k> [lane]`, `next`, `plan-prompt <brief> [findings]`, `plan-review-prompt`, `replan-prompt`, `consult-prompt <role> <question file>`, `brainstorm-prompt <helper> <question file>`, `plan-scout-prompt <k>`, `decide <step> prompt`; `python3 -I scripts/flow-trust.py [--after-build <ticket> <sha>] <feature> <command>` (with `FLOW_TRUST` and `FLOW_SESSION`); `python3 scripts/flow-status.py <feature> --lint` and `--check`; Python: `feature_flow.conductor.contract`, `feature_flow.conductor.prompts.build/feature_review/tester/plan/replan`, `feature_flow.conductor.scouts.prompt`, `feature_flow.conductor.block_repair.repair_prompt` (reached by `replan-prompt repair` with an active Block Flow), `feature_flow.conductor.buildchecks.gate_note`, `feature_flow.plan.lint.plan_problems(plan_dir, cwd, strict)`.

## Acceptance tests

Written before the build by a tester from this file alone, in `plans/agent-contract/acceptance/`, one file per story, named after the story heading (`test_story_1_every_agent_prompt_ends_with_the_contract.py` and so on), run by `python3 -m unittest discover -s plans/agent-contract/acceptance -v`. `tests/run.sh` does not run them.

## Migration and compatibility

No data migration. Every old last line keeps its meaning; a reply without contract lines is read as today. The prompts gain the section, so the golden recordings in `tests/py/golden/` change. They are re-recorded with `python3 tests/py/test_golden.py --record`, the command that file's docstring gives (CONTRIBUTING.md does not mention the recordings). The fixture roles and guides in `test_golden.py` stay as they are. The flow-trust sha256 changes, and the skills pin the new one. A plan that passed `--lint` before can now fail it if its ticket text sets a conductor state or runs a conductor command. That is the point, and the error names the line. Ships as 0.53.0.

## Risks

- The section changes every prompt, and so every golden recording. Mitigation: only the ticket that adds it (and the gate-note ticket after it) re-records them, and each diff should show only the new section, the ending sentence and the new note. The reviewer reads the recording diff.
- The lint rule refuses a legitimate ticket. Mitigation: narrow patterns (a command word must follow the script and a feature word); tests on the conductor's own fix tickets and on a ticket naming `scripts/flow.py` as a file; the error names the line.
- Conductor modules stay under 400 lines (`tests/py/test_conductor_package.py`): `prompts.py` is at 354, so all wording lives in `contract.py`.
- `flow-trust.py` is the trust root. Mitigation: the change only adds a refusal; `allows_flow_edit` keeps returning False for anything unreadable; level 3, with a hostile-caller review.
- The run is driven by the home install, so this repo's own `scripts/flow-trust.py` and guides change under a run that does not use them. Builders refresh `.claude/` and `.agents/` by installing into a temporary folder and copying, never with `install.py .` into this repo.
