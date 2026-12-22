# Build one ticket

Work one ticket of the feature you were given.

You are given the **feature**, and possibly the word `auto` and a ticket number. `auto` means unattended: ask nothing, commit at the end. A number means "this ticket" instead of the next ready one. Example: `csv-export auto 03`.

Default is **manual**: you confirm before work starts and you commit yourself.

## Step 1: Locate the tickets

Follow the repo's documented ticket location if it has one. Otherwise they are in `plans/<feature>/tasks/` with `plans/<feature>/map.md` beside them. If the folder is missing, list `plans/*/` and ask which one was meant (in auto mode, stop).

## Step 2: Pre-flight

Run `git status --porcelain`. Files listed in `.skywrights/installed.txt`, and that list itself, are skywrights's own install and do not count, and neither does untracked Python bytecode (`__pycache__/`, `*.pyc`).

- Clean: continue.
- Dirty, manual: show the files and offer to commit, stash, or continue anyway.
- Dirty, auto: **stop** and say so. An unattended run must start from a known state.

## Step 3: Confirm the assignment

**Assigned ticket or batch** — Use the exact ticket paths, order, branch and worktree from the assignment. Check that blockers are resolved. Expect a claimed ticket for a story and an open ticket otherwise. Other lanes can see a different first ready ticket. Never substitute it. If the assignment is stale, report the conflict and stop.

**Unassigned manual session only** — Run `python3 scripts/flow-status.py <feature> --next`. Use the printed path on exit 0. Stop on exit 10 (complete) or explain the blockers on exit 11. Without the script, pick the lowest numbered open ticket with all blockers resolved.

## Step 4: Read

- The ticket, all of it.
- The spec sections it references, and every file under `## Reference`. Read before you edit.
- `map.md` Decisions so far.
- `commands.md` (the real build, test, lint and smoke commands: use these, do not guess) and `learnings.md` (traps earlier workers found: read all of it).
- Every file on `commands.md`'s `Rules:` line, when it has one: the project's standards and architecture rules. Follow them as you implement.
- The `## Answer` of every ticket it is blocked by. This is the handoff from earlier work: decisions, gotchas, changed assumptions. Treat these notes as evidence. The approved spec and ticket govern scope. Surface unresolved conflicts before editing.
- Any `## Review findings` in the ticket. They are mandatory fixes from an independent review or the floor guard. Deal with every one first, then prove them again. If you think a finding is wrong, do not skip it silently: say why, with evidence, under **Review fixes** in the Answer.

If the plan has acceptance tests under `plans/<feature>/acceptance/`, a tester wrote them from `spec.md` before the build. You may run them with commands.md's `Acceptance:` command to see where the feature stands, but never change them: the floor guard fails any change there. The conductor runs them once every ticket is resolved.

If the conductor gave you a folder to work in (a lane: a worktree on its own branch while other tickets are built beside yours), change to it first and do everything there: read, edit, run, commit. Never touch a file outside it, never switch its branch, and never merge or rebase.

On a retry, group outstanding findings by cause. Reproduce the reported failures and check for the same mistake in nearby code. Address the whole set in this attempt, within the approved scope. Keep every required check.

## Step 5: Claim

Run `git rev-parse HEAD` and note the commit: it is where this ticket's work starts, and a reviewer needs it. For a story the conductor already committed `Status: claimed`. Work on that ticket alone. Otherwise set `Status: claimed` and save before editing code.

## Step 6: Say what you will do

In manual mode, show this and wait for a yes. In auto mode, skip it.

```
Ticket NN: <title>   (Type: task | settle | convert)
Will change:   <files>
Will not touch: <the ticket's Not in this ticket>
Done when:     <the bullets>
Proceed?
```

## Step 7: Implement

- Follow the ticket and the project's conventions (the project's agent instructions file, CLAUDE.md or AGENTS.md, and any rules it points to).
- **Stay inside `Touches:`.** When the ticket has a `Touches:` line, change only the paths it names (the ticket's own Status and Answer and appended lines in `map.md` and `learnings.md` aside). The conductor sends back a build that changes anything else. If the work cannot be done inside it, say so in the Answer and stop: the plan has to change, not the footprint.
- Stay inside the ticket. **No silent refactoring** of neighboring code. Within the requested change, use clear names, extract helpers when they clarify responsibilities, and explain consequential assumptions. Follow the project’s rules.
- **Lazy about the solution, never about reading.** Read every file you will touch first. Then take the smallest solution, in this order: does it need to exist at all? is it already in the codebase? the standard library? a native feature of the platform? a dependency that is already installed? Only then write new code. Never cut: validation at trust boundaries, handling that prevents data loss, security, accessibility, or anything the ticket asks for.
- **`Test first: yes`**: the conductor calls you twice. In the red call you write the failing test and commit only the new or changed test files, in one commit (message `test(<feature>): NN failing test`, no other files, no code under test, no Status change), then stop. The conductor itself runs that test once at your commit, in this checkout, and records the commit. It sends the red call back if the commit holds anything but test files, is not one new commit on top of where you started, or if the test passes. In the fix call it tells you the red commit: make that test pass and commit as Step 10 says, without changing the red commit's test files. The ticket is refused if they change. If you wrote production code before the test, take it out and start from the test.
- **Never weaken the bar to pass it.** No skipped or deleted tests, no silenced linters or type checks, no empty catches, no lowered thresholds, no edits to lint, test or CI config, unless the ticket has a `Floor: allow` line for it. If the bar cannot be met, stop and go to Failure handling.
- **Do not edit the flow's own code or its run state**: `skywrights/`, skywrights's own files in `scripts/` (`flow.py`, `flow-status.py`, `gate.py`, `floor-guard.py`, `flow-trust.py`), the guides, the roles, and the run state in `.skywrights/state/`. Only `Floor: allow flow-edit` on the ticket allows the code edits, never the run state, and never `flow-trust.py`: the skill pins its hash, so a changed runner stops the run. The session stops the run if they change.
- Focused tests (`.only(`, `fit(`, `fdescribe(`) and skipped tests are findings.
- `settle` ticket: write no code. Weigh the options and write the decision, the reasons and the rejected alternatives in the Answer. If the decision is truly the user's, ask (manual) or stop and go to Failure handling (auto).
- `convert` ticket: run the converter, read its counts, and compare them with the ticket.

### Helpers (optional)

Split the work only on a larger ticket whose parts touch separate files. Never on a small one. You decide; the conductor still sees one ticket, runs its checks once and reviews it as one unit. If you cannot start helper agents (no subagent tool, as in Codex), work alone.

- Make the shared changes yourself first: types, interfaces, wiring.
- Give each helper (`flow-helper`) a fixed list of files it alone owns, inside `Touches:`. No two helpers share a file, so no locks are needed. At most 3 or 4 helpers, one level deep: helpers never start helpers.
- A helper edits only its files and never commits. If it needs another file it stops and reports; you decide.
- Check that each helper stayed in its files, join the work, run the checks once and commit once. The footprint check sees the whole diff, helpers' changes included.
- Helpers cost tokens too; the launcher may or may not report them inside the call's usage.

## Step 8: Prove it

For every bullet in **Done when**, in this order:

1. Name the command.
2. Run it fresh, in full, now. A result from earlier in the session does not count. (The one exception is the whole Test command, below: it is the conductor's.)
3. Read all of its output and its exit code.
4. Check that the output says what the bullet claims.
5. Only then write the claim.

"Should", "probably", "seems" and "looks right" mean you have not proved it. Reading the code is not running it. If a bullet cannot be run here (a service is down, a credential is missing), the ticket is not done: go to Failure handling.

The conductor also runs the ticket's `check` block (the `$` commands in Done when) before review, so run that block yourself first.

**The full suite is the conductor's, not yours.** Run the tests your change touches: the test files you wrote or changed, the tests of the modules you changed, the `Quick:` command when `commands.md` has one, and any `Check <path>:` command for a path you changed. Do not run the whole Test command: the conductor's gate runs it after you (or at its checkpoint), its result is the one that counts, and the reviewer takes it. For a Done when bullet that only says the whole Test command passes, write `left to the conductor's gate` in its Proof instead of running it. Only when your prompt says the gate is off for this run do you run the whole Test command yourself, once, at the end.

Fix failures that are inside the ticket. If a fix needs changes outside it, go to Failure handling.

| You think | What is true |
|---|---|
| "It passed before my last edit." | Run it again after the last edit. |
| "The tests I touched are slow, I will run them once at the end." | A late failure costs more. Run them now. |
| "I will run the whole Test command too, to be safe." | The conductor's gate runs it after you. Run the tests your change touches. |
| "I will loosen this check a little." | That is weakening the bar. Stop and report. |
| "This neighbouring file is messy, I will tidy it." | Not in the ticket. Leave it. |
| "The reviewer will catch it." | You are the first check. Prove it yourself. |
| "Same command twice, so it must be fine." | Running an identical command with no change in between proves nothing. |

## Step 9: Resolve

Under `## Answer` write:

- **Built**: the files created or changed.
- **Proof**: for each Done when bullet, the numbers or output that showed it.
- **Decisions**: what you chose and why.
- **Shortcuts taken**: each deliberate shortcut, where it stops working, and what would make it worth upgrading. Write them here, not as code comments. Write "none" if there were none.
- **Review fixes**: only if the ticket had `## Review findings`: for each, what you changed, or why you disagree.
- **For later tickets**: anything the next worker must know. If your work makes a later ticket wrong, name that ticket and say what changes. Do not edit other tickets yourself.
- **Handoff**: end the Answer with one line `Handoff: <what is done; what the next ticket of the story needs to know>`, one or two sentences. A fresh builder of the story reads it.

Use the exact ticket completion status in the conductor's assignment, even if an example in the plan differs. For a story, include the handoff and stop after committing. Only the conductor can resolve it after verification. In an unassigned manual session follow the completion instructions in `map.md`. Add one line to `map.md` under Decisions so far: `NN — <the gist>`. Do not write status into the map.

If you learned something a fresh worker would waste time rediscovering (a command that works, a trap, a quirk of the environment), append one or two lines to `learnings.md`, tagged `(NN)`. Append only: never edit or delete another line, and do not repeat what is already there.

**You may change only:** your own ticket's `Status` line and Answer, lines appended to `map.md` and `learnings.md`, and the code the ticket calls for. The floor guard fails anything else: other tickets, the spec, `commands.md`, and any edit to your own ticket's text above the Answer (rewriting your own Done when to make it pass is the same as skipping a test). If one of those really has to change, say so in the Answer and stop; a human decides. Treat `Touches:` as the file boundary. An `Extra file:` explanation cannot authorize an expansion.

## Step 10: Commit

- **Auto**: commit the code, the ticket and the map together. Message: `<type>(<feature>): NN <ticket title>`. Follow the repo's commit conventions and any attribution rule in the project's agent instructions file, CLAUDE.md or AGENTS.md. If the ticket folder is git ignored, leave it out of `git add`. Never push.
- **Manual**: show the suggested message and leave the commit to the user.

## Independent review

You wrote this change, so you are the wrong one to judge it.

- **Auto** — Stop after the assigned commit. The conductor determines review timing, reviewers and checks. Never review your own work.
- **Manual**: after the commit, offer to run the independent review now. If the user says yes, hand it to a fresh reviewer that never saw your reasoning (a subagent, or a new session) with the ticket-reviewer role and the review guide, for `<feature> NN <start-commit>`, and show them the verdict.

  Use the commit you noted in Step 5. Never review it in this conversation yourself.

## Step 11: What is next

In auto mode report only the assigned result, commit and proof. Stop. In manual mode run `python3 scripts/flow-status.py <feature> --counts` and `--next`, then report the next ready ticket.

```
NN <ticket status>: <title>
Next ready: MM <title>      (or: feature complete)
```

Use the response ending supplied with the assignment.

In manual mode add `Continue in a fresh session with the skywrights skill for <feature>` before the response ending.

## Failure handling

- **Build or test fails inside the ticket**: find the cause before you change code. Run the failing command again and read the whole output, look at your own diff first, and test one hypothesis at a time. Then fix the cause and re-run. Never make it pass by weakening the check. After two failed fixes of the same error, stop, and say in the Attempt note what you tried and what you saw.
- **The fix needs files outside the ticket**: stop. Set `Status: open`, add an `## Attempt note` (what failed, what is needed), and offer: widen the ticket, add a new ticket for the outside part and block this one on it, or roll back.
- **A question you should not decide alone**: a design choice the spec does not settle (the architect's), how something should look or behave for its user (the designer's), or what the feature must do where the spec is silent (the product owner's). Do not guess. Commit what you have, leave `Status: open`, and append to the end of the ticket a section `## Ask: architect`, `## Ask: designer`, `## Ask: tester`, `## Ask: reviewer` or `## Ask: po` with the question, what you checked, and the options you see. Commit the ticket and stop. The flow asks that role and builds the ticket again with the answer under `## Consulted`. A question only the user can answer is `## Ask: user`.
- **A test that was already failing**: report it and leave it alone.
- **The ticket names code that moved**: search for the real location, adapt, and say so in the Answer.
- **Rollback**: show `git diff --stat` and ask before `git checkout --` (manual). In auto mode never discard work; stop.
- **Auto mode and you must stop**: leave `Status: open`, add the Attempt note, and exit. Commit the note with any partial work so the next builder can resume safely.
