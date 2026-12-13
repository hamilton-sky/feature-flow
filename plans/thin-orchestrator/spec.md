# thin-orchestrator — Spec

## Problem

The routine build loop runs in the orchestrating session today. That session asks the conductor for the next step, spawns the scouts, gets the prompt, spawns the builder or the reviewer, saves the reply, records the verdict and asks again. It does this through `flow-trust.py`, one call at a time, and it waits on gates that take up to 10 minutes. It does all of this on the orchestrator's model. In the agent-context run, 82% of the 50.1M cache-read tokens were on the orchestrator model, spent mostly on these routine conductor calls and on the waiting.

None of this needs judgement. A script can run the same loop for no tokens. The orchestrator is then needed only when the run needs a decision: a question for the user, a stop, a re-plan or repair, a handoff, or DONE.

## Goal and the bar

`feature-flow drive <feature>` runs the routine build loop by itself, through `flow-trust.py` like every conductor call. It starts each role as a fresh headless agent through a launcher (Claude Code, Codex, or a fake for the offline tests), with each role's model set in one table. It routes the consultants' questions itself. It hands control back only on a user question, a STOP, a FAIL past the limit, a re-plan or repair, a HANDOFF or DONE. On a host with no agent CLI (`FLOW_LAUNCHER=subagent`, the user's decision at plan approval, 2026-12-13), it hands back each agent step instead with `WAKE spawn`, naming every role of the step with its prompt and reply file; the orchestrator spawns them as its own subagents and saves the replies, and the next `drive` picks them up and carries on. Each hand-back prints one `WAKE` line that says why and what to do, and rewrites a handoff file the orchestrator can restart its context from. While it works it prints a progress line every 3 minutes. A read-only `drive_status` tool on the existing block MCP server answers short questions such as "where is the run?" and "what woke you?" from the progress log and the handoff file, without the session token (the user's decision at plan approval, 2026-12-13). The eval counts the wakes. The skill and the docs tell the orchestrator to use `drive`. The feature ships as 0.54.0.

**The bar.** `bash tests/run.sh` prints `0 failed`. It includes offline tests with the fake launcher showing that:

- a sample plan runs to DONE with no wake before DONE when every agent passes;
- a reviewer's FAIL is rebuilt by the script, not the orchestrator;
- a `po` question is routed and answered without a wake;
- a user question, a STOP and DONE each give exactly one `WAKE` line and a fresh handoff file;
- with the subagent fallback, a `WAKE spawn` names the role, and a second `drive` picks up the saved reply and carries on;
- progress lines appear at the set interval;
- the read-only `drive_status` tool on the block MCP server returns the latest progress line and wake without the session token.

## Stories

### Story 1: A routine run reaches DONE without waking the orchestrator

**As an** orchestrating session, **I want** `feature-flow drive <feature>` to run every routine step itself, **so that** I spend no tokens on them.

- [ ] On a fixture plan of two tickets where the fake builder resolves each ticket and the fake reviewer passes each review, `feature-flow drive f --launcher fake:<script>` exits 0. Its output has exactly one `WAKE` line, `WAKE done: ...`, and it is the last line. Both tickets are `Status: resolved`.
- [ ] The fake launcher was called for every role the conductor asked for (builder, reviewer, and the scouts when the run has them), each role other than a scout with a prompt that only names a `PROMPT-FILE` path and its sha256.
- [ ] When the fake reviewer answers FAIL on the first review of ticket 01, the fake builder is started a second time for ticket 01, and the run still reaches `WAKE done` with exactly one `WAKE` line.
- [ ] When the fake builder writes a `## Ask: po` section into its ticket, the fake launcher is started as `flow-po`, its reply is recorded, ticket 01 is built again with the answer, and the run reaches `WAKE done` with exactly one `WAKE` line.
- [ ] Agents started by `drive` do not see `FLOW_SESSION` or `FLOW_TRUST` in their environment.

### Story 2: The orchestrator is woken only when it must, with a WAKE line and a handoff file

**As an** orchestrating session, **I want** each hand-back to say why and what to do, and to leave a file I can restart from, **so that** I can clear my context and carry on.

- [ ] A question for the user (the fake builder asks `user`, and the product owner it is routed to first answers `ANSWER: USER`) ends `drive` with exactly one `WAKE ask-user: ...` line. The handoff file `.feature-flow/state/handoff-<feature>.md` exists and names that wake.
- [ ] A conductor STOP (for example a ticket still unresolved after its attempts) ends `drive` with exactly one `WAKE stop: ...` line that carries the STOP's reason, and a fresh handoff file.
- [ ] DONE ends `drive` with exactly one `WAKE done: ...` line and a fresh handoff file.
- [ ] Each handoff file is rewritten at the wake: its `Updated:` time is the wake's, and it holds the last `WAKE` line, the command to resume (with the latest `TRUST` digest), the ticket table and the plan's open follow-ups.
- [ ] Before the `WAKE` line, `drive` prints `TRUST <digest>`: the digest of its last conductor call, for the orchestrator's next one.

### Story 3: Each role starts as a fresh headless agent on its own model

**As a** user, **I want** each role started headless with its own role file and a model set in one place, **so that** the routine work runs on cheaper models.

- [ ] The Claude Code launcher's command for the builder is `claude -p` with `--agents` (the role defined from its role file: its prompt, tools, and any hooks), `--agent ticket-builder`, `--model sonnet`, `--output-format json`, `--allowedTools` with the role file's tools, and `--permission-prompts none`. The reply is the JSON's `result`.
- [ ] For a read-only role (the reviewer, a consultant, a scout), the `--agents` definition carries the role file's `PreToolUse` hook.
- [ ] By default the builder, tester and reviewer get `sonnet`, the scouts (`flow-scout`, `flow-web`) get `haiku`, and the other roles get no `--model` (the role file's own model applies). `FLOW_MODELS="reviewer=opus,scout=default"` changes the reviewer's model and drops the scouts' `--model`.
- [ ] The Codex launcher's command is `codex exec` with `--sandbox read-only` for the read-only roles and `--sandbox workspace-write` with the repository's git folder added for the builder and tester, the model from the same table when one is set, and `-o <reply file>`.

### Story 4: Progress lines while drive works

**As a** user or orchestrator watching a long run, **I want** a progress line every few minutes, **so that** I know `drive` is alive and where it is.

- [ ] With `FLOW_PROGRESS=1` and a fake builder that takes about 3 seconds, `drive` prints at least two `PROGRESS` lines that name the ticket, the step and the minutes in it, and the same lines are in `.feature-flow/state/progress-<feature>.log`.
- [ ] With `FLOW_PROGRESS=0`, `drive` prints no `PROGRESS` line.
- [ ] `feature_flow.commands.drive.progress_interval(environ)` returns `180` for an environment without `FLOW_PROGRESS`, `0` for `FLOW_PROGRESS=0`, and raises `ValueError` naming the value for `FLOW_PROGRESS=abc`.

### Story 5: The eval counts the wakes

**As a** user reading a field run, **I want** the eval to count how often the orchestrator was woken, **so that** I can see what `drive` saved.

- [ ] After a `drive` run that woke the orchestrator twice (an `ask-user` and a `done`), `feature-flow eval <feature>` writes `plans/<feature>/eval.json` with `"wakes": {"total": 2, "by_reason": {"ask-user": 1, "done": 1}}`.
- [ ] For a run with no `progress-<feature>.log`, `"wakes"` is `null`.

### Story 6: Without an agent CLI, the orchestrator spawns the roles and drive carries on

**As an** orchestrating session on a host with no agent CLI, **I want** `drive` to hand me each agent step and carry on once I have saved the replies, **so that** the routine conductor calls still cost me no tokens.

- [ ] With `FLOW_LAUNCHER=subagent` (and no `--launcher`), `drive` on the fixture plan starts no agent and ends with `TRUST <digest>` and exactly one `WAKE spawn: ...` line naming `ticket-builder`, the text `Read <path> in full (its sha256 is <sha>)` for a prompt file that exists and has that sha256, and a reply file under `.feature-flow/state/`. The handoff file is fresh and holds that wake.
- [ ] A `WAKE spawn` names every role of its step: each scout of a step with scouts, and both reviewers of a `pair` review, each with its own prompt and reply file, and the model the table gives it.
- [ ] After the test does the builder's work and writes a reply into the named reply file, a second `drive` with the digest from the first does not name `ticket-builder` again for that build: it carries the step on and ends with the next step's `WAKE spawn` (naming `ticket-reviewer`). Saving each named reply and running `drive` again reaches `WAKE done`.
- [ ] A second `drive` before every named reply file has text ends with `WAKE spawn` naming only the roles still missing a reply, and the plan is unchanged (the ticket is still open).
- [ ] A second `drive` with a `FLOW_TRUST` other than the one its `WAKE spawn` printed ends with `WAKE stop` naming the pending spawn file, which is left in place.
- [ ] `--launcher` wins over `FLOW_LAUNCHER`; an unknown `FLOW_LAUNCHER` exits 2 naming it.

### Story 7: A short read of where the run is, without the token

**As an** orchestrating session or another MCP client, **I want** one read-only tool that tells me where the run is and what last woke the orchestrator, **so that** I do not read the log and the handoff file myself or call the conductor for it.

- [ ] `feature-flow blocks mcp` (with or without `--write`) lists a tool named `drive_status`, with input `{"feature": <string>}` (required, no other property), an output schema, and `readOnlyHint` true.
- [ ] For a feature whose progress log holds two `PROGRESS` lines and then a `WAKE ask-user: ...` line, and whose handoff file is in the shape of Interfaces, `drive_status` returns the last `PROGRESS` line as the last item of `progress`, that `WAKE` line as `wake`, and the handoff file's `Updated:` time and last wake under `handoff`.
- [ ] The session token on the handoff file's `## Resume` line appears nowhere in the tool's result, structured or text, and neither does a `FLOW_SESSION=` assignment.
- [ ] For a feature with no progress log and no handoff file, `drive_status` returns `progress` `[]`, `wake` `null` and `handoff` `null`, not an error.
- [ ] A feature name that is not a plain folder name (`../x`, `a/b`) is an error result with the code `invalid_feature`; no file outside `.feature-flow/state/` is read.
- [ ] Calling it writes no file and makes no conductor call: the state folder and the plan are byte for byte the same after the call.

## Scope

In:
- `feature-flow drive <feature> [--launcher claude|codex|fake:<script>]`, calling the conductor only through `flow-trust.py`, with the pin and loader `feature-flow blocks propose` already uses.
- The launchers (Claude Code, Codex, the fake) and the one model table, with `FLOW_MODELS` to change it.
- Routing the conductor's `ASK <role>` lines (po, architect, designer, tester, reviewer) and `DECIDE` lines to a fresh agent. Waking on everything that needs the orchestrator or the user.
- The subagent fallback (`FLOW_LAUNCHER=subagent` or `--launcher subagent`): `WAKE spawn` per agent step, and the next `drive` picking up the saved replies.
- The `WAKE` line, the handoff file, the progress line and its log, and the wake count in the eval.
- The read-only `drive_status` tool on the block MCP server (`feature_flow/commands/block_mcp.py`), reading the progress log and the handoff file only.
- The skill (both adapters and their installed copies), the docs, and version 0.54.0.

Not in scope:
- Stories, quick checks per ticket, review depth, the orchestrator lightening the flow: features 3 and 4.
- Any change to what the gate, the guards and the reviews check.
- Lanes in `drive`: a lane word or `WAIT` is a wake (`WAKE lanes`). Lanes stay with the loop in the skill.
- Running `start`, `reset`, `resume`, a re-plan or a repair: the orchestrator does those, as today.
- A paid run with a real `claude -p` or `codex exec`: the bar is offline.

## Happy path

1. The orchestrator runs `start` through `flow-trust.py` as today and keeps the `TRUST` digest and the `OK <token>`.
2. It runs `FLOW_TRUST=<digest> FLOW_SESSION=<token> feature-flow drive <feature>` in the background and waits for it to exit.
3. `drive` calls `next` through `flow-trust.py`. On `BUILD`, it runs `scouts` and starts each scout, runs `prompt file`, starts the builder through the launcher, waits, and calls `next --after-build <ticket> <sha>`. On `REVIEW`, it does the same with the reviewer (two at once for `pair`), saves the reply into `.feature-flow/state/flow-review-<feature>.txt`, and calls `verdict` and `next`. A FAIL comes back as a new `BUILD`, which it builds.
4. Every 3 minutes it prints `PROGRESS <feature> ticket <NN> <step> <M> min` and appends it to the progress log.
5. On DONE it rewrites the handoff file and prints `TRUST <digest>` and `WAKE done: ...`, then exits 0.
6. The orchestrator reads the `WAKE` line (or the handoff file after clearing its context) and does what it says: for `done`, the eval and the report, as the skill says today.

## Edge cases

| Trigger | Expected behaviour | Handled in ticket |
|---|---|---|
| `ASK po|architect|designer` or `ASK tester|reviewer` | scouts, `prompt file`, start `flow-<role>` (or `flow-advisor` for tester and reviewer), save into `flow-ask-<feature>.txt`, `verdict`, `next`. No wake | 02 |
| A builder asks the user | the conductor routes it to the po first; on `ANSWER: USER` it stops with "asks you": `WAKE ask-user` | 02 |
| `ASK-HUMAN <ticket> <step>` | `WAKE ask-user` with the step | 02 |
| `DECIDE <role> <ticket> <step>` | `decide <step> prompt`, start `<role>`, save into `flow-decide-<feature>.txt`, `decide <step> <file>`, `next`. No wake | 02 |
| `TEST <plan> <sha>` | `prompt file` with no scouts, start `flow-tester`, `next`. No wake | 02 |
| `verdict` prints `RETRY` | `next`, no wake | 02 |
| A STOP whose reason names `replan-prompt` (repair or re-plan) | `WAKE replan` with the reason | 02 |
| Any other STOP from the conductor (including a FAIL past the limit) | `WAKE stop` with the reason | 02 |
| `flow-trust.py` prints `STOP` first, or no `TRUST` line | `WAKE stop` with its text; the last good digest is kept | 02 |
| `HANDOFF <line>` | `WAKE handoff` with the line | 02 |
| A `FLOW-EDIT <paths>` line after `TRUST` | printed and recorded in the handoff file; the run carries on | 02 |
| A lane word on a line, or `WAIT` | `WAKE lanes`: start with `FLOW_LANES=1` to use `drive`, or run the lanes by hand | 02 |
| A line `drive` does not know | `WAKE unknown` with the line | 02 |
| The launcher cannot start (`claude` or `codex` not found) | `WAKE launcher` naming the command; no conductor call is made for that step | 02 |
| An agent exits non-zero or returns no reply | its reply (maybe empty) is saved as is; the conductor judges it as today (`RETRY`, a rebuild, or a STOP at the limit) | 02 |
| `FLOW_SESSION` or `FLOW_TRUST` is missing | exit 2 with a usage line; no conductor call | 02 |
| `drive` started through `flow-trust.py` (`FLOW_TRUSTED=1`) | exit 2: `drive` calls `flow-trust.py` itself | 02 |
| `drive` killed mid-run | the handoff file's resume line already holds the latest digest: it is rewritten after every conductor call | 02 |
| `FLOW_LAUNCHER=subagent` and the step needs agents | write the prompt files and `.feature-flow/state/spawn-<feature>.json`, rewrite the handoff file, `WAKE spawn` naming each role with its model, prompt and reply file | 06 |
| A pending spawn file and every named reply file has text | carry the step on as if the launcher had returned those replies; remove the pending file once the next conductor call prints `TRUST` | 06 |
| A pending spawn file with a reply missing | `WAKE spawn` naming only the missing roles; no conductor call | 06 |
| A pending spawn file whose digest is not `FLOW_TRUST`, that does not parse, or that names a path outside `.feature-flow/state/` | `WAKE stop` naming the file; the file is left in place | 06 |
| `FLOW_MODELS` names an unknown role or has no `=` | exit 2 naming the bad part | 01 |
| `FLOW_PROGRESS` is not a whole number | exit 2 naming it | 03 |
| `drive_status` for a feature that never ran `drive` | `progress` `[]`, `wake` `null`, `handoff` `null` | 03 |
| `drive_status` with a feature name that is not plain | error result `invalid_feature`, nothing read | 03 |
| The progress log or the handoff file is a symlink, not a regular file, or unreadable | treated as missing; never followed | 03 |

## Design

```
 orchestrator (one session, wakes rarely)
     │ FLOW_TRUST, FLOW_SESSION
     ▼
 [ feature-flow drive <feature> ] ──PROGRESS──► stdout, progress-<f>.log
     │  loader + pin (as blocks propose)
     ├──► [ flow-trust.py ] ──► [ flow.py: next / scouts / prompt file /
     │          TRUST, line ◄──   verdict / decide ]
     │
     ├──► [ launcher ] ──► claude -p | codex exec | fake script
     │       subagent ──► spawn-<f>.json + WAKE spawn; next drive reads replies
     │       role file ──► tools, hooks, model (MODELS + FLOW_MODELS)
     │       reply ──► flow-review / flow-ask / flow-decide / scout file
     │
     └── wake line ──► WAKE <reason>: <what to do>
                       handoff-<f>.md (rewritten), exit
```

`drive` is a new module, `feature_flow/commands/drive.py`, behind `feature-flow drive` in `feature_flow/command.py`. It is a client of the conductor, as `feature-flow blocks propose` is: it never imports the conductor's state machine, and every conductor call goes through the loader and the pin in `feature_flow/commands/blocks.py` (`_RUNNER_LOADER`, `_RUNNER_PIN`) against `flow-trust.py` in the folder `doctor.scripts_folder(top, require_package=True)` finds. It passes `FLOW_TRUST` from one call's `TRUST` line to the next, adds `--after-build <ticket> <sha>` on the `next` after a `BUILD`, and passes `FLOW_SESSION`, `FLOW_INVOKE` and the other `FLOW_` settings through unchanged.

The launchers are a new module, `feature_flow/commands/launch.py`. A launcher gets a role (the agent name, such as `ticket-builder`), the prompt text (`Read <path> in full (its sha256 is <sha>) and follow it as your whole prompt.`, or for a scout the text `scout-prompt <k>` prints) and the repo, and gives back the agent's reply text. It reads the role's front matter (tools, hooks, model) from the role file the conductor itself uses (`prompts.find_file(scripts, "agents", name)`), which `flow-trust.py` hashes. Agents are started with an environment that has no `FLOW_SESSION` and no `FLOW_TRUST`.

The main failure path: any line that needs judgement, and any `STOP`, ends the loop with one `WAKE` line. `drive` never retries a conductor STOP and never runs a command the skill keeps for the orchestrator (`start`, `reset`, `resume`, `replan-prompt`, `repair-check`, `propose`, `mode`, `fast`, `budget`).

### Decisions

- **How drive reaches the conductor** — options: (A) a client that calls each conductor command through `flow-trust.py`, with the release's own pin, as `feature-flow blocks propose` does; (B) a conductor command run inside one `flow-trust.py` call. Chosen: A. Why: `flow-trust.py` runs one conductor step in a supervisor and holds a lock for it, so a run of hours inside it would block every nested call and hash nothing between agents. A is how the brief's "through flow-trust like every conductor command" works for each call. B is rejected.
- **Where the pin comes from** — options: (A) the release's own pin, `blocks._RUNNER_PIN`, as `blocks propose`; (B) a pin read from the installed skill file. Chosen: A. Why: a pin read from a file a builder can write would let a changed `flow-trust.py` pass. The release pin is re-pinned with the skills when `flow-trust.py` changes (CONTRIBUTING.md). B is rejected.
- **How a Claude Code role keeps its tools and its read-only hook** — options: (A) define the role with `--agents` JSON built from the role file, and select it with `--agent`; (B) rely on the installed `.claude/agents/<role>.md` and `--agent`. Chosen: A. Why: Claude Code skips a project agent file's frontmatter hooks until the folder's trust dialog is accepted, and "a `-p` session doesn't count as trusted"; hooks in definitions passed with `--agents` run without that step. With B a headless reviewer could silently lose its read-only hook. B is rejected. (map.md, Decisions so far, docs.)
- **What a headless agent may run without asking** — options: (A) `--allowedTools` with exactly the tools the role file lists, and `--permission-prompts none` so nothing waits on a prompt; (B) `--permission-mode bypassPermissions`. Chosen: A. Why: the role file already says what the role may use. A gives the headless agent no more than that, and anything that would prompt is denied instead of hanging the run. B grants more than the role file does. B is rejected. This is an open question for the user at plan approval (map.md, Open questions); record the answer here once given.
- **The model table** — one table, `MODELS` in `feature_flow/commands/launch.py`, keyed by role (`builder`, `tester`, `reviewer`, `scout`, `web`, `architect`, `designer`, `po`, `advisor`, `decider`), changed per run by `FLOW_MODELS="<role>=<model>,..."` (`default` drops the flag). Claude Code: builder, tester and reviewer `sonnet`; scout and web `haiku`; the rest unset. Codex: all unset (Codex's configured model), because its model names are not pinned anywhere in this repo. Why an env override and not only the table: in this repo the table is flow code, and editing it mid-run stops the run at the next trusted call.
- **The token in the handoff file** — options: (A) the resume line holds the digest and the session token, in a file written owner-only in the git-ignored state folder; (B) the digest only, so a cleared context needs a `FLOW_TAKEOVER=1` start with the user's yes. Chosen: A. Why: the handoff file is for the orchestrator to restart from after clearing its context, and the token is already on disk in the session's own transcript. The agents `drive` starts never get the token in their environment. B is rejected. This is an open question for the user at plan approval (map.md, Open questions); record the answer here once given.
- **Lanes** — options: (A) `drive` runs one lane and wakes on a lane word or `WAIT`; (B) `drive` keeps several agents in flight. Chosen: A. Why: lanes run only when the user asks (`FLOW_LANES` or a `Lanes:` line), the bar does not need them, and B is a scheduler of its own. B is listed as dropped in map.md.
- **The fake launcher** — `--launcher fake:<script>` runs `<python> <script> <agent name> <model or default>` with the prompt text on stdin, and its stdout is the reply. The tests script each role's behaviour through it.
- **FLOW-EDIT** — the skill tells the orchestrator to tell the user which flow files changed when not `auto`. `drive` prints the line, records it in the handoff file and carries on, because the brief lists the wakes and a flow edit is not one. The orchestrator shows it at the next wake.
- **How the subagent fallback hands back a step** — options: (A) `drive` records the step it stopped in (the conductor line, the roles, their prompt and reply files, the digest) in `.feature-flow/state/spawn-<feature>.json`, and the next `drive` reads that file first and carries the step on; (B) `drive` keeps no record, and the next `drive` asks the conductor again. Chosen: A. Why: the step is half done when `drive` wakes (`prompt file` has run, a `BUILD` waits for its `--after-build` `next`), so asking the conductor again would hand out the same step twice or skip the after-build call. B is rejected. Every role gets the one-line `Read <path> in full ...` prompt, scouts included (`drive` writes a scout's `scout-prompt` text to a prompt file), so the `WAKE` line stays short and the orchestrator's context holds no prompt.
- **Where the subagent fallback is built** — options: (A) its own ticket after the progress ticket, in a new module `feature_flow/commands/drive_spawn.py`; (B) folded into the loop ticket. Chosen: A. Why: the loop ticket is already the largest level 3 slice, and a separate module keeps `drive.py` under the 700-line layout rule. B is rejected.
- **The subagent's model** — the `subagent` launcher uses its own row of `MODELS`, with the same defaults as the `claude` row (Claude Code's subagents take the same model aliases); `FLOW_MODELS` changes it as for any launcher.
- **The name of the status tool** — options: (A) exactly `drive_status`, as the brief names it, beside the server's `blocks_*` tools; (B) `blocks_drive_status`, following the server's prefix. Chosen: A. Why: the user decided the tool and its name at plan approval, and the prefix only marks the block operations. B is rejected. The server's tool loop, which builds every name as `blocks_<action>`, keeps this one name as given.
- **Where the status reader lives** — options: (A) a function `drive_status(top, feature)` in `feature_flow/commands/block_api.py`, beside `read_evidence`, which the MCP server already calls; (B) in `drive.py`. Chosen: A. Why: the MCP server already imports `block_api` for its read tools and its errors (`BlockCommandError`), and `drive.py` is close to the 700-line layout limit once tickets 02, 03 and 06 land. B is rejected. It is a reader of two text files, so it never imports the conductor or `drive`.
- **How the status tool keeps the token out** — options: (A) never return the handoff file's `## Resume` section, and replace the token read from it with `<session>` anywhere else in the result; (B) return the handoff file whole and leave it to the client. Chosen: A. Why: the brief says the tool never shows the session token, and the MCP client may be any local agent. B is rejected. The tool takes no `session` argument and is offered with and without `--write`.
- **`--after-build` and HANDOFF** (the brief's Unsure line) — kept: `drive` passes `--after-build <ticket> <sha>` itself, and a HANDOFF is a wake.

## Interfaces

**Command.** `feature-flow drive <feature> [--launcher claude|codex|subagent|fake:<script>]`, run from the top of the repo. Without `--launcher`, `FLOW_LAUNCHER` names the launcher, else `claude`. It needs `FLOW_TRUST` (the last `TRUST` digest) and `FLOW_SESSION` (the token from `start`) in the environment. Exit 0 when it ends with a `WAKE` line. Exit 2 on a usage error (a missing variable, a bad `--launcher` or `FLOW_LAUNCHER`, a bad `FLOW_MODELS` or `FLOW_PROGRESS`, `FLOW_TRUSTED=1`, not at the top of a git repo, no conductor found), with the reason on stderr and no `WAKE` line. `feature-flow --help` lists the command.

**Output.** Each conductor line `drive` acts on is echoed as it comes. Progress lines while it waits. At the end, two lines, flush left, last in the output:

```
TRUST <digest>
WAKE <reason>: <what to do>
```

`<reason>` is one of `done`, `handoff`, `ask-user`, `replan`, `stop`, `lanes`, `unknown`, `launcher`, `spawn`. A `spawn` line's `<what to do>` names, for each role, `<agent>` (with `model <m>` when the table sets one), its prompt `Read <path> in full (its sha256 is <sha>) and follow it as your whole prompt.` and `save its whole reply to <reply file>`, separated by `; `, and ends `then run drive again`. `<what to do>` is one sentence for the orchestrator and carries the conductor's own line or STOP reason. Exactly one `WAKE` line per run of `drive`.

**Progress line.** `PROGRESS <feature> ticket <NN|-> <step> <M> min`, where `<step>` is `build`, `review`, `ask`, `test`, `decide`, `scouts` or `next` (waiting on the conductor, the gate included), and `<M>` is the whole minutes in that step. Printed every `FLOW_PROGRESS` seconds (default 180, `0` turns it off).

`progress_interval(environ)` in `feature_flow/commands/drive.py` returns the interval in seconds from `FLOW_PROGRESS` (`180` when it is unset, `0` for off) and raises `ValueError` naming the value when it is not a whole number; `drive` turns that into its exit 2.

**Progress log.** `.feature-flow/state/progress-<feature>.log`: one line per progress line and per wake, each prefixed with a UTC ISO time: `<time> PROGRESS ...` and `<time> WAKE <reason>: ...`. Appended, never rewritten.

**Handoff file.** `.feature-flow/state/handoff-<feature>.md`, written owner-only (mode 0600 where the platform has it):

```
# Handoff: <feature>

Updated: <UTC ISO time>

## Resume

FLOW_TRUST=<digest> FLOW_SESSION=<token> feature-flow drive <feature>

## Last wake

WAKE <reason>: <what to do>
<the conductor's line, verbatim>

## Flow edits

<each FLOW-EDIT line seen in this run of drive, or none>

## Where the run stands

<the table `flow-status.py <feature>` prints>

## Open follow-ups

<plans/<feature>/followups.md, or none>
```

The `## Resume` line is rewritten after every conductor call; the whole file at each wake.

**Launcher.** In `feature_flow/commands/launch.py`:

- `MODELS`: `{launcher: {role key: model}}` as in Decisions; `models(launcher, environ)` applies `FLOW_MODELS` and raises `ValueError` naming a bad part.
- `ROLE_KEYS`: agent name to role key (`ticket-builder` builder, `ticket-reviewer` reviewer, `flow-tester` tester, `flow-scout` scout, `flow-web` web, `flow-architect` architect, `flow-designer` designer, `flow-po` po, `flow-advisor` advisor; a `DECIDE` role is `decider`).
- `get(name)` returns the launcher for `claude`, `codex` or `fake:<script>`, else raises `ValueError`.
- `launcher.command(agent, prompt, repo, reply_file)` returns the argv list (tests read it without running anything); `launcher.run(agent, prompt, repo, reply_file)` runs it with `FLOW_SESSION` and `FLOW_TRUST` removed from the environment and returns the reply text. A launcher that cannot start raises `OSError`.

**Pending spawn file.** `.feature-flow/state/spawn-<feature>.json`, written owner-only by `drive` at a `spawn` wake: `{"digest": <the TRUST digest printed with the wake>, "line": <the conductor line of the step>, "step": <build|review|ask|test|decide|scouts>, "agents": [{"agent", "model", "prompt", "sha256", "reply"}]}`. Prompt and reply files are under `.feature-flow/state/`.

**Eval.** `plans/<feature>/eval.json` gets `"wakes": {"total": N, "by_reason": {<reason>: N}}` from the `WAKE` lines in the progress log, or `null` without the log.

**Status tool.** On the block MCP server (`feature-flow blocks mcp`), a read-only tool named `drive_status`, input `{"feature": <plain feature name>}`, handled by `block_api.drive_status(top, feature)`. Its result:

```
{"feature": <name>,
 "progress": [<the last 5 PROGRESS lines of the progress log, oldest first, with their time>],
 "wake": <the last WAKE line of the progress log, with its time, or null>,
 "handoff": null or {"updated": <the Updated: time>, "last_wake": <the Last wake section>,
                     "flow_edits": <the Flow edits section>, "stands": <Where the run stands>,
                     "followups": <Open follow-ups>}}
```

It reads only `.feature-flow/state/progress-<feature>.log` (its last 64 KiB) and `.feature-flow/state/handoff-<feature>.md`, regular files only. The `## Resume` section is never returned, and the token on its line is replaced by `<session>` wherever else it appears. Errors are the server's structured errors: `invalid_feature` for a name that is not plain, `not_git_repo` when the server has no project.

**Settings.** `FLOW_PROGRESS` (seconds, default 180, `0` off), `FLOW_MODELS` (`<role>=<model>` pairs, comma separated) and `FLOW_LAUNCHER` (`claude`, `codex` or `subagent`; default `claude`) are documented in `docs/commands-and-settings.md`.

## Acceptance tests

A tester writes them before the first build, from this file alone, under `plans/thin-orchestrator/acceptance/`, one file per story (`test_story_1_a_routine_run_reaches_done_without_waking_the_orchestrator.py` and so on), with `unittest`. Stories 1, 2 and 4 build a throwaway git repo with a two-ticket plan, `scripts/flow.py`, `scripts/flow-trust.py` and a copy of `feature_flow/`, as `tests/py/test_trust_drive.py` does; start the run through the pinned loader (`start` with `FLOW_TRUST=new`), then run `python3 -m feature_flow drive f --launcher fake:<script>` with the digest and the token. The fake script decides each role's reply from the agent name and a scenario file the test writes. Story 3 reads the launcher's `command(...)` without running anything. Story 5 writes a progress log and runs `feature-flow eval`. Story 6 uses the same fixture with `FLOW_LAUNCHER=subagent`, and the test itself plays the orchestrator: it does each named role's work (with the same fake script), writes the reply file and runs `drive` again. Story 7 writes a progress log and a handoff file (with a known token on its `## Resume` line) into a throwaway git repo, starts `python3 -m feature_flow blocks mcp` there with the MCP client, as `tests/py/test_blocks_mcp.py` does, and calls `drive_status`. `tests/run.sh` does not run them.

## Migration and compatibility

Nothing changes for a run that does not use `drive`: no conductor line, prompt, gate, guard or review changes, and `flow-trust.py` is not edited, so its pin stays. The loop in the skill stays as the way to run lanes and the way to carry on by hand. New files only in the git-ignored state folder.

## Risks

- A builder edits `feature_flow/commands/drive.py` or `launch.py` during a run of feature-flow's own repo. — `drive` is loaded once per run; the next `flow-trust.py` call after the build sees the changed flow code and stops (`WAKE stop`), as it does for any flow edit, unless the ticket allows `flow-edit`.
- The Claude Code or Codex flags change. — The argv is built in one place and pinned by tests against the docs cited in map.md; the real-run check is left to a field run.
- A Codex builder in `workspace-write` cannot write the git folder, so it cannot commit (interactive-flow ticket 14 saw this in a normal Codex session). — The Codex launcher adds the repository's git folder as a writable directory (`--add-dir`); not verified offline, see map.md Open questions.
- A headless agent asks for a permission nobody can give. — `--permission-prompts none` denies it and the agent carries on; the conductor judges what it left.
- A builder writes a forged `spawn-<feature>.json` into the git-ignored state folder to point `drive` at a file of its choosing. — `drive` reads only a pending file whose digest is the current `FLOW_TRUST`, and refuses any prompt or reply path outside `.feature-flow/state/` (`WAKE stop`); the replies it copies go only into the conductor's own reply files, which the conductor judges as today.
- The token on disk. — The handoff file is owner-only in the git-ignored state folder, and the agents' environment never has it. `drive_status` never returns the `## Resume` section and masks the token everywhere else.
- A crafted feature name or a planted symlink makes `drive_status` read another file. — The name must pass `state.plain_feature`, and only regular files (no symlinks) in `.feature-flow/state/` are read.
