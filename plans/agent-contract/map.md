# Map: agent-contract

## Destination

Every agent the conductor starts follows one return contract, held in one new module, `feature_flow/conductor/contract.py`. Each agent ends with `STATUS: done|fail|ask|blocked`, an `EVIDENCE:` line and, when it asks, `ASK: <role>`, and the old last line follows where the role has one. Every prompt the conductor builds carries a `## Do and don't` section and an ending sentence generated from that contract. `verdict` and `decide` read replies through the contract's one parser, and every old last line keeps its meaning. Every review prompt says whether the gate passed the whole Test command at the reviewed commit (bug B). A mistyped `--after-build` ticket stops with its cause instead of a tampering message (bug A). `--lint` and `plan-accept` reject ticket text that sets a conductor state or runs a conductor command (bug C). The guides, role files, their copies and the docs say the same. The feature ships as 0.53.0.

**The bar.** `bash tests/run.sh` prints `0 failed`. It includes the new tests showing that every prompt the conductor builds carries the `## Do and don't` section and the contract's ending, and the tests for bugs A, B and C. The last ticket runs it.

## How to work this

- See what is ready: `python3 scripts/flow-status.py agent-contract`. Take the lowest numbered READY ticket.
- Claim: set `Status: claimed` in the ticket and save before starting.
- Resolve: write the result under `## Answer`, set `Status: resolved`, then add one line to Decisions so far below. A ticket that cannot finish leaves `Status: open` with an Attempt note. It never uses any other status.
- See the graph: `python3 scripts/flow-status.py agent-contract --mermaid` (coloured by status, drawn on demand).
- Commands live in `commands.md` (frozen). Lessons live in `learnings.md` (append only).
- Status lives only in the ticket files. This map never repeats it.
- `tests/run.sh` takes several minutes: run it in the background. A single test file runs with `python3 -m unittest discover -s tests/py -p "<file>"`.
- Conductor modules stay under 400 lines and the facade under 300 (`tests/py/test_conductor_package.py`). Other modules stay under 700 (`tests/py/test_layout.py`). `prompts.py` is near its limit, so put prompt text in `contract.py`.
- The run is driven by the home install. Never run `install.py .` into this repo. To refresh the installed copies in `.claude/` and `.agents/`, run `python3 install.py <a temp folder> --agent all` and copy the changed files under its `.claude/` and `.agents/` back (`tests/py/test_own_install.py` compares them).
- The golden recordings change only through `python3 tests/py/test_golden.py --record`, run by the tickets whose `Touches:` names `tests/py/golden/`. Read the recording diff before committing it.
- Tickets that edit feature-flow's own files carry `Floor: allow flow-edit` (the brief's Decided line).
- Eight tickets in one round. 01, 04 and 05 are independent. 02 follows 01, and 03 follows 02 (both re-record the goldens). 06 follows 02, 03 and 05. 07 documents and releases after 04 and 06. 08 proves the bar.

## Decisions so far

- (plan) The contract wraps the old last lines, and the consult `ANSWER` lines join it: both Unsure lines of the brief are kept (spec.md, Decisions).
- (plan) Flush-left line format, not JSON: a Claude Code subagent's final report has no enforced schema, and the harness may add a marker line before it without rewording anything. docs: https://code.claude.com/docs/en/sub-agents
- (plan) Structured outputs (`output_config.format`, `json_schema`) are a Messages API feature, so the conductor cannot ask a subagent for them. docs: https://platform.claude.com/docs/en/build-with-claude/structured-outputs
- (plan) Do and don't: each Do says what to do, and each Don't gives its reason. Claude follows an instruction with its reason better than a bare negative. docs: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-4-best-practices
- (plan) Bug B also hits ordinary tickets. `Gate.run` returns no note on a pass, so only a check line that is exactly a gate command (`DONEWHEN-GATE`) was told. The gate note goes in every review prompt, computed when the prompt is built.
- (plan) Bug A's stop fires only when the flow-edit path is needed (the digest differs). With no change, `--after-build` stays accepted and ignored (`test_after_build_is_accepted_and_ignored`).
- (plan) The flow-trust sha256 is pinned in five files (two skills, their two installed copies, `_RUNNER_PIN` in `feature_flow/commands/blocks.py`). `tests/py/test_skill_trust.py` computes it rather than pinning it.
- (plan) The Block Flow repair prompt (`block_repair.repair_prompt`, returned by `replan-prompt repair` while a Block Flow is active) is an agent prompt too: it gets the planner's section, and its `repair-check`, commit and `next` steps are reworded as the session's.
- (plan) The "Local live page (Codex)" sections in `guides/plan.md` and `guides/build.md` stay: `brainstorm-page` is not a conductor command, and removing them was not asked for.
- (plan) No `flow.json`, no brainstorm. CONTRIBUTING.md has no golden re-record instruction; the command is in `tests/py/test_golden.py`'s docstring.
- 01 — `contract.py` holds the statuses, role table, `parse` and `parse_each`; review, consult and decide replies are read through it. A problem or `blocked` reply records verdict `none` and returns `RETRY <problem>`. Fenced lines are not read.
- 02 — `contract.block(role)` and `contract.ending(role)` now write the `## Do and don't` section and the ending sentence in every prompt; the goldens are re-recorded.
- 03 — `gate_at` run-state key (`full|quick <sha>`) set by `Gate.run` and the batch gate, cleared on failure; `buildchecks.gate_note(c, sha)` is added to every review prompt and the feature review; goldens re-recorded.
- 04 — `flow-trust.py` stops with `UNREADABLE` (cannot read the ticket at the sha, shows `--after-build <ticket path> <sha>`) when the flow-edit path is needed and `read_ticket` returns None; re-pinned to 8b42d34b4860….
- 05 — `lint()` runs `conductor_text_problems` (spec patterns, `CONDUCTOR_COMMANDS` pinned to `cli.COMMANDS`); plan guide rule 14 and plan-review check 14; `--check` unchanged; old plans quoting conductor commands now fail `--lint`.
- 06 — role files and guides name the contract lines above their old last lines; copies refreshed from a temp install
- 07 — Documented the agent contract (how-it-works, plans-and-tickets, releases) and shipped 0.53.0.
- 08 — tests/run.sh: 467 passed, 0 failed. Acceptance: 81 run, 2 failures (both story 3 GateNote tests, ticket 03, the po-ruled disputed pair). Goldens: 12 recordings changed, only by tickets 02 and 03. Then the po ruled the pair wrong; the tester changed them (530eb3a) and the acceptance run passes, 81 OK.

## Open questions

- None blocking.
