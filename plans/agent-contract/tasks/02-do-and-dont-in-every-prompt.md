# Put the Do and don't section and the contract ending in every prompt

Type: task
Status: resolved
Blocked by: 01
Test first: yes
Level: 2
Floor: allow flow-edit
Builder: backend
Acceptance: python3 -m unittest discover -s plans/agent-contract/acceptance -p "test_story_1_*.py" -v
Touches: feature_flow/conductor/contract.py, feature_flow/conductor/prompts.py, feature_flow/conductor/scouts.py, feature_flow/conductor/planning.py, feature_flow/conductor/phases/ask.py, feature_flow/conductor/block_decide.py, feature_flow/conductor/block_repair.py, tests/py/test_contract_prompts.py, tests/py/test_block_execution.py, tests/py/test_plan.py, tests/py/test_prompts.py, tests/py/test_scouts_drive.py, tests/py/test_budget_drive.py, tests/py/test_step_context_*.py, tests/py/test_builders.py, tests/py/golden/

Generate the `## Do and don't` section and each prompt's ending sentence from the contract module that ticket 01 adds, and put them in every prompt the conductor builds (spec.md, Story 1, Interfaces "Do and don't" and the role table).

- In `contract.py`: `block(role)` and `ending(role, ...)`, with the required content in spec.md. Keep each section short (about 12 lines).
- Add `block(role)` just before the task part, and make the ending sentence come from `ending(role)`, in: `prompts.build` (build and every review pass, so the batch, lane, retry and both pair prompts get it), `prompts.feature_review`, `prompts.tester`, `prompts.plan` (plan and plan-review), `prompts.replan` (fold and repair), `scouts.prompt` (before `ROLE:`), `Ask.prompt` in `feature_flow/conductor/phases/ask.py`, `Planner.consult_prompt` and `Planner.brainstorm_prompt` in `planning.py` (scout, web, the consult roles, skeptic, lens), the decide-kind prompt of `block_decide._prompt` (not the ask-human one), and the Block Flow repair prompt `block_repair.repair_prompt` (planner role, before the consultants' answers).
- In `block_repair.repair_prompt`, keep the first sentence (`Add in-scope named verification`, which `tests/py/test_block_execution.py` checks) and the steps the agent does to `flow.json`. Reword "Run repair-check. Commit ... Then run next." so it says the session that started the agent runs `repair-check`, commits on the user's approval and runs `next` (spec.md, Story 1 and Decisions, the Block Flow repair prompt).
- Each prompt keeps the last sentence it has today, naming the old last line in backticks. The brainstorm prompts end exactly as they do today, which `tests/py/test_plan.py` checks. Adjust a test in `Touches:` only where it pinned text this ticket rewrites, and say which in the Answer.
- Remove every `final reply must end` sentence written outside `contract.py`.
- Re-record the golden runs with `python3 tests/py/test_golden.py --record`. The recording diff must show only the new section and the ending sentences.
- Tests in `tests/py/test_contract_prompts.py` (new): every prompt listed in spec.md Story 1 holds `## Do and don't` exactly once (each part of a pair once), holds its role's contract lines, and still names its old last line; the Block Flow repair prompt (`replan-prompt repair` with an active Block Flow, set up as `tests/py/test_block_execution.py` does) holds the section once and no sentence telling the agent to run `repair-check` or `next`; a review prompt's section holds `MET (conductor)`; a planner prompt's section says the bar ticket records and resolves; and a scan of `feature_flow/` finds `final reply must end` only in `contract.py`.

## Not in this ticket

- The gate note in review prompts: ticket 03, which follows this one because both re-record `tests/py/golden/`.
- The guides' and role files' own wording of the endings: the roles and guides ticket.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_contract_prompts.py"` prints `OK`.
- The golden runs pass against the new recordings (the check below prints `OK`).
- The prompt, plan, scout, budget and Block Flow tests pass (the checks below print `OK`).
- `prompts.py` and every other conductor module stay under 400 lines (`test_conductor_package.py` prints `OK`).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_contract_prompts.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_golden*.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_prompts.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_plan.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_scouts_drive.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_budget_drive.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_step_context_*.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_block_execution.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
```

## Reference

- spec.md § Story 1, Interfaces (role keys, Do and don't), Decisions (where the section goes, Do and don't wording)
- `feature_flow/conductor/prompts.py`, `feature_flow/conductor/scouts.py`, `feature_flow/conductor/planning.py`, `feature_flow/conductor/phases/ask.py` (`Ask.prompt`), `feature_flow/conductor/block_decide.py` (`_prompt`), `feature_flow/conductor/block_repair.py` (`repair_prompt`, returned by `guards.replan_prompt`), `docs/block-flow.md` ("Add a ticket-specific check with plan repair")
- `tests/py/test_golden.py` docstring (how to re-record)

## Answer

- **Built**: `contract.py` gains `block(role)` and `ending(role)`. `prompts.py` (build, review passes, feature review, tester, plan, plan-review, replan fold and repair), `scouts.py`, `planning.py` (consult and every brainstorm helper), `phases/ask.py`, `block_decide.py` (decide kind only) and `block_repair.py` call them. Every `final reply must end` sentence outside `contract.py` is gone. New `tests/py/test_contract_prompts.py` (test-only commit 613e970 first). Golden re-recorded (9 files).
- **Proof**: `test_contract_prompts.py` 10 tests OK; `test_golden*.py` 19 OK (after `--record`); `test_prompts.py` 16 OK; `test_plan.py` 23 OK; `test_scouts_drive.py` 9 OK; `test_budget_drive.py` 11 OK; `test_step_context_*.py` 70 OK; `test_block_execution.py` 19 OK; `test_conductor_package.py` 6 OK (`prompts.py` still 354 lines). Also ran `test_contract.py`, `test_ask_drive.py`, `test_specialty_dispatch.py`, `test_builders.py`, `test_layout.py`, `test_block_*.py`: OK. Acceptance Story 1: 27 OK. Golden diff holds only the new section, the `---` around it where the task part does not start with `Your task:`, and the ending sentences.
- **Decisions**: the ending is "Your final reply must end with these lines, flush left, in this order: STATUS.., EVIDENCE.., ASK.., and last, exactly <old line(s)>." so brainstorm prompts still end with the same text. Builder, tester and the read-only sentence "Do not edit any file or create a commit." stay inline. Scout prompts get the section only (their last sentence `change nothing.` is pinned by `test_plan.py`). The Block Flow repair prompt gets the planner section after its text and before the consultants' answers, with `repair-check`, the commit and `next` reworded as the session's. Where a task part does not begin `Your task:` (consult, ask, brainstorm, decide) a `---` line closes the section.
- **Shortcuts taken**: none. Decide and Ask prompts are covered by the acceptance tests and golden, not by `test_contract_prompts.py`.
- **For later tickets**: ticket 03 puts the gate note in the notes, which are appended after the task, so no change to the section. Pinned text I changed: `tests/py/test_step_context_prompts.py` (`test_the_section_sits_between_the_role_and_the_task` now expects the scout section between the context and `ROLE:`, because `scouts.prompt` puts `block("scout")` directly before `ROLE:`, after the context and the worktree sentence).

- **Review fixes**: round 1 (floor guard): removed the `@unittest.skipUnless(jsonschema)` decorator from `BlockFlowRepair` in `tests/py/test_contract_prompts.py` (and its now unused `importlib.util` import). The test now runs always; jsonschema is installed here and the test passed (10 OK). All other Done when commands re-run after the change: contract_prompts 10 OK, golden 19 OK, prompts 16 OK, plan 23 OK, scouts_drive 9 OK, budget_drive 11 OK, step_context 70 OK, block_execution 19 OK, conductor_package 6 OK.

## Review findings (round 1, floor guard)

floor guard: the diff weakens the bar instead of meeting it
skip: tests/py/test_contract_prompts.py: @unittest.skipUnless(importlib.util.find_spec("jsonschema"), "requires the optional blocks extra")
if a finding is intended, the ticket needs a line like: Floor: allow <category>
