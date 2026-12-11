# Add `plan-steps`: the pre-plan blocks come from the mode's template

Type: task
Status: resolved
Blocked by: 02, 04
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Builder: backend
Acceptance: python3 -m unittest discover -s plans/flow-interpreter/acceptance -p "test_story_7_*.py"
Touches: feature_flow/conductor/plan_steps.py (new), feature_flow/conductor/handlers/preplan_steps.py (new), feature_flow/conductor/planning.py, feature_flow/cli.py, skills/feature-flow/SKILL.md, adapters/codex/feature-flow/SKILL.md, .claude/skills/feature-flow/SKILL.md, .agents/skills/feature-flow/SKILL.md, guides/brief.md, tests/py/test_interpreter_preplan.py (new)

The brainstorm, the plan scouts, the plan, the plan review and the approvals are driven by the session from skill prose; they run before a feature's `flow.json` exists, so the template is their only source (brief, Decided).

- `feature_flow/conductor/plan_steps.py` (new): `plan_steps(mode)` returns the pre-plan steps of `mode_flow_v3(mode)` (`Program.pre_plan`) as lines `STEP <id> <type>` (plus ` offer` for `brainstorm` with `offer: true`); `feature_flow/cli.py` gets the command `plan-steps` (stateless like `plan-prompt`, through the trusted runner, mode from the brief's `Mode:` line or `FLOW_MODE`, default `feature`; an unknown mode is a usage error, exit 2). `handlers/preplan_steps.py` (new) registers the `("pre_plan", ...)` handlers for `brainstorm`, `scout`, `agent`, `ask_human` and `when` as pass-throughs that name the existing command (`brainstorm-prompt`, `plan-scouts`, `plan-prompt`, `plan-review-prompt`, `plan-accept`) so the walk has a handler for every pre-plan type; `planning.py` reads the brainstorm limits and types from the `brainstorm` block's inputs instead of its own constants where they coincide (same values: `brainstorm_mode.TYPES`, `LIMITS`).
- The four skill copies (`skills/feature-flow/SKILL.md` and its adapter copies, kept identical as the existing sync test requires) and `guides/brief.md` say: run `plan-steps` after the brief's mode is known and follow its lines in order; a `brainstorm` step without `offer` is required before the brief (careful, explore), with `offer` it is offered for a fuzzy idea (feature), and absent in small and fix. The skill text must otherwise stay as is (the flow-trust runner and its pinned hash are not touched).

Tests (`tests/py/test_interpreter_preplan.py`, new): for each mode, `plan-steps` prints the template's pre-plan ids in order (`careful`: `brainstorm`, `plan-scouts`, `plan`, `plan-review`, `plan-approval`; `feature`: the same with `brainstorm offer`; `small`: `plan-scouts`, `plan`, `plan-approval`; `fix`: `diagnose`, `diagnosis-approval`; `explore`: `setup`, `brainstorm`, `go-no-go`, `feature-planning`... as the template has them); a present `flow.json` does not change the output; an unknown mode exits 2; the skill copies still match each other (`tests/py/test_skill_trust.py`, `tests/py/test_trust_runner.py`).

The only skip allowed in this ticket is the optional-extra guard, `unittest.skipUnless(find_spec("jsonschema"), ...)` or the same for `mcp`; any other skip, or a skip of another kind, is a floor failure.

## Not in this ticket

- Running the brainstorm itself: its prompts and limits are unchanged (`brainstorm-prompt`).
- `scripts/flow-trust.py` and the pinned hash: untouched.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_interpreter_preplan.py"` prints `OK`.
- `plan-steps` for `careful` starts with the brainstorm (the check below prints `careful True`).
- The skill and trust tests, the brainstorm tests and the recordings still pass (the checks below print `OK`).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_interpreter_preplan.py"
prints OK
$ python3 -c "from feature_flow.conductor.plan_steps import plan_steps; print('careful', plan_steps('careful')[0].startswith('STEP brainstorm'))"
prints careful True
$ python3 -m unittest discover -s tests/py -p "test_brainstorm_mode.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_skill_trust.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_golden.py"
prints OK
```

## Reference

- spec.md, Story 7, Design (Pre-plan from the template), Decisions (template versus flow authority)
- `feature_flow/conductor/planning.py`, `feature_flow/plan/brainstorm_mode.py`, `feature_flow/cli.py` (the command table), `skills/feature-flow/SKILL.md` (the plan section), `guides/brief.md`, `guides/brainstorm.md` (read-only)

## Answer

**Built**: `feature_flow/conductor/plan_steps.py` (`plan_steps(mode)`, `resolve_mode`), `feature_flow/conductor/handlers/preplan_steps.py` (pass-through `pre_plan` handlers), the `plan-steps` command in `feature_flow/cli.py`, a `plan-steps` bullet in the four SKILL.md copies, a paragraph in `guides/brief.md`, and `tests/py/test_interpreter_preplan.py` (12 tests). Second round, after the architect's answer: dropped the ` offer` suffix (option a) from `plan_steps.py`, the test now expects `STEP brainstorm brainstorm` for `feature` and checks every line has exactly three words, and the `plan-steps` sentence in the skill copies and `guides/brief.md` names the modes ("required before the brief in `careful` and `explore`, and offered for a fuzzy idea in `feature`; `small` and `fix` have none").

**Proof**: `test_interpreter_preplan.py` 12 tests OK; the careful check printed `careful True`; `test_brainstorm_mode.py` 23 OK; `test_skill_trust.py` 10 OK; `test_golden.py` 14 OK. Story 7 acceptance: 6 tests, 1 failure, only the `explore` subtest of `test_careful_and_explore_have_a_brainstorm_step_before_plan` (`-1 not greater than or equal to 0`: it looks for a step id `plan`, which explore's template does not have). The plan-steps format test passes.

**Decisions**: change from the ticket text: `plan-steps` prints only `STEP <id> <type>`, with no ` offer` suffix, because spec.md line 189 and the acceptance regex allow nothing else (architect, option a). The explore test pins the template's real ids (`setup`, `explore`, `go-no-go`, `feature-on-go`, `careful-on-go`), not the ticket's list. `planning.py` is unchanged: the brainstorm block's inputs carry no limits, and `by-user` is not in `brainstorm_mode.TYPES`, so nothing coincides.

**Shortcuts taken**: none.

**Review fixes**: gate failure `tests/run.sh` "it is under 90 lines": the `plan-steps` bullet had taken each feature-flow SKILL.md to exactly 90 lines. I folded its sentence into the end of the `## Plan` opening paragraph (one line fewer, no text lost, loader line untouched), so all four copies are 89 lines; `skills/` and `.claude/` are byte-identical, as are `adapters/codex/` and `.agents/`. Checked by hand: `wc -l` 89 each, the Claude and Codex skills still hold every `plan-*` word the run.sh loop greps, and `test_skill_trust.py` 10 OK, `test_interpreter_preplan.py` 12 OK. The whole `tests/run.sh` is left to the conductor's gate.

**For later tickets**: the explore subtest of the Story 7 acceptance test is wrong per the architect (explore's brainstorm is step `explore`, its plan steps are `feature-planning` and `careful-planning`; it should check the one `brainstorm`-type step precedes them). A tester or human must correct that subtest; ticket 02's files stay as they are. Until then the Story 7 Acceptance command fails on that subtest only.

**Po ruling (round 2)**: the product owner ruled the explore subtest of the Story 7 acceptance test wrong (option a). No code or test changed; the tester changes that subtest at the end of the run. Re-ran the Done when checks: preplan 12 OK, careful True, brainstorm_mode 23 OK, skill_trust 10 OK, golden 14 OK; Story 7 acceptance still 6 run, 1 failure (the explore subtest only).

## Ask: architect

The ticket and the acceptance test for Story 7 disagree about the `offer` suffix, and I cannot change the acceptance test.

- Ticket 09 says `plan-steps` prints `STEP <id> <type>` "plus ` offer` for `brainstorm` with `offer: true`", and its test expects `STEP brainstorm brainstorm offer` for `feature`.
- `spec.md` (Conductor commands, line 189) and the acceptance test `plans/flow-interpreter/acceptance/test_story_7_the_brainstorm_is_a_pre_plan_block.py` allow only `STEP <id> <type>`: its regex is `STEP (\S+) (\S+)\Z`. With the suffix, `test_plan_steps_prints_the_pre_plan_steps_of_each_mode_in_template_order` fails for `feature` (`not a STEP <id> <type> line: 'STEP brainstorm brainstorm offer'`).

Options: (a) keep the spec line format and drop ` offer` from the output; the skill text then says `feature` offers the brainstorm and `careful`/`explore` require it, by mode name (the ticket's tests change); (b) keep the suffix and change the spec and the acceptance regex (a human or the tester changes those, not the builder); (c) print the offer on a separate line, for example `OFFER brainstorm`, which the acceptance regex would also reject unless the tester relaxes it.

Also found, not caused by this ticket: `test_careful_and_explore_have_a_brainstorm_step_before_plan` fails for `explore` because `mode_flow_v3("explore")` (ticket 02) has no `plan` step, only `setup`, `explore` (type `brainstorm`), `go-no-go`, `feature-on-go`, `careful-on-go`. The ticket's explore list (`setup`, `brainstorm`, `go-no-go`, `feature-planning`) does not match the template either; my test pins the template's real ids.

What is built and committed (everything else in the ticket passes): `feature_flow/conductor/plan_steps.py`, `handlers/preplan_steps.py`, the `plan-steps` command in `cli.py` (optional `<brief>` argument, exit 2 on an unknown mode or an unreadable brief, not runner-only), a `plan-steps` bullet and command-list entry in the four SKILL.md copies, a paragraph in `guides/brief.md`, and `tests/py/test_interpreter_preplan.py` (12 tests, OK). The four skill copies were not identical before (the codex copies differ in the front matter and line 8), so the same text was added to each. `planning.py` is unchanged: the brainstorm block's inputs carry only `type` (`by-user` or `explore`) and `offer`, no limits, and `by-user` is not one of `brainstorm_mode.TYPES`, so nothing coincides to read. Done-when checks run: preplan 12 OK, brainstorm_mode OK, skill_trust OK, golden OK, conductor_package, layout, install, plugin, policy, prompts, shadow, workspace OK.

## Consulted (architect)

**Question:**

The ticket and the acceptance test for Story 7 disagree about the `offer` suffix, and I cannot change the acceptance test.

- Ticket 09 says `plan-steps` prints `STEP <id> <type>` "plus ` offer` for `brainstorm` with `offer: true`", and its test expects `STEP brainstorm brainstorm offer` for `feature`.
- `spec.md` (Conductor commands, line 189) and the acceptance test `plans/flow-interpreter/acceptance/test_story_7_the_brainstorm_is_a_pre_plan_block.py` allow only `STEP <id> <type>`: its regex is `STEP (\S+) (\S+)\Z`. With the suffix, `test_plan_steps_prints_the_pre_plan_steps_of_each_mode_in_template_order` fails for `feature` (`not a STEP <id> <type> line: 'STEP brainstorm brainstorm offer'`).

Options: (a) keep the spec line format and drop ` offer` from the output; the skill text then says `feature` offers the brainstorm and `careful`/`explore` require it, by mode name (the ticket's tests change); (b) keep the suffix and change the spec and the acceptance regex (a human or the tester changes those, not the builder); (c) print the offer on a separate line, for example `OFFER brainstorm`, which the acceptance regex would also reject unless the tester relaxes it.

Also found, not caused by this ticket: `test_careful_and_explore_have_a_brainstorm_step_before_plan` fails for `explore` because `mode_flow_v3("explore")` (ticket 02) has no `plan` step, only `setup`, `explore` (type `brainstorm`), `go-no-go`, `feature-on-go`, `careful-on-go`. The ticket's explore list (`setup`, `brainstorm`, `go-no-go`, `feature-planning`) does not match the template either; my test pins the template's real ids.

What is built and committed (everything else in the ticket passes): `feature_flow/conductor/plan_steps.py`, `handlers/preplan_steps.py`, the `plan-steps` command in `cli.py` (optional `<brief>` argument, exit 2 on an unknown mode or an unreadable brief, not runner-only), a `plan-steps` bullet and command-list entry in the four SKILL.md copies, a paragraph in `guides/brief.md`, and `tests/py/test_interpreter_preplan.py` (12 tests, OK). The four skill copies were not identical before (the codex copies differ in the front matter and line 8), so the same text was added to each. `planning.py` is unchanged: the brainstorm block's inputs carry only `type` (`by-user` or `explore`) and `offer`, no limits, and `by-user` is not one of `brainstorm_mode.TYPES`, so nothing coincides to read. Done-when checks run: preplan 12 OK, brainstorm_mode OK, skill_trust OK, golden OK, conductor_package, layout, install, plugin, policy, prompts, shadow, workspace OK.

**Answer:**

**1. The ` offer` suffix: take option (a).** `plan-steps` prints only `STEP <id> <type>`. Do this now, all inside ticket 09's Touches:
- In `/home/user/feature-flow-interp/feature_flow/conductor/plan_steps.py`, delete the `offer` variable and the suffix.
- In `/home/user/feature-flow-interp/tests/py/test_interpreter_preplan.py`, expect `STEP brainstorm brainstorm` for `feature`.
- Reword the `plan-steps` sentence in the four SKILL.md copies and in `guides/brief.md` so it names the modes. Right now it says "without `offer`" and "with `offer`", which the output no longer shows. Suggested text: "a `brainstorm`-type step is required before the brief in `careful` and `explore`, and offered for a fuzzy idea in `feature`; `small` and `fix` have none". `plan-steps` reads only the template, so "offered" always means `feature`. Nothing is lost.
- Note the change from the ticket text in the ticket's Answer.
- Option (c) is rejected: the acceptance regex refuses every line that is not a `STEP` line.

**2. Explore: the template is right, and the explore half of the acceptance test is wrong.**
- Do not touch ticket 02's files (`/home/user/feature-flow-interp/feature_flow/plan/block_modes_v3.py`, `/home/user/feature-flow-interp/tests/py/test_block_modes_v3.py`). No plan repair is needed.
- Explore's brainstorm is step `explore` (type `brainstorm`). Its plan steps are `feature-planning` and `careful-planning`. Both keep their version 1 ids, as the spec requires.
- Adding a `plan` id would not work:
  - A `when` named `plan` that wraps `feature-on-go` and `careful-on-go` fails validation with `Dependency must be a step in the same scope: setup` / `go-no-go`. I checked this in memory, and those `needs` must stay.
  - The only form that validates is a second `feature-planner` agent, which would put a duplicate planner in the document.
- The one file that must change is `/home/user/feature-flow-interp/plans/flow-interpreter/acceptance/test_story_7_the_brainstorm_is_a_pre_plan_block.py`, in the `explore` subtest of `test_careful_and_explore_have_a_brainstorm_step_before_plan` only. For explore it should check that the single `brainstorm`-type step comes before `feature-planning` and `careful-planning` (index 1, before 4 and 6), not look for the id `plan`. Leave the careful half as it is.
- That edit is the tester's or a human's, not yours. The documented route is a dispute the `po` rules on from spec.md, after which the tester changes only the named test (`guides/test.md` line 43). If the flow has no such route for a non-fix ticket, hand it to the user as an acceptance-test correction.
- What you do now:
  - Keep your own test pinning the template's real explore ids (`setup`, `explore`, `go-no-go`, `feature-on-go`, `careful-on-go`). The ticket's explore list is wrong.
  - Finish ticket 09.
  - Report that its Acceptance command fails only on that explore subtest, pending the test change.

## Review findings (round 1, gate (full))

gate: output in /home/user/feature-flow-interp/.feature-flow/state/gate-flow-interpreter.log
gate: attempt output in /home/user/feature-flow-interp/.feature-flow/state/gate-attempts/gate-flow-interpreter.log.d/tmpuq1xtm0f.log
gate: Test: bash tests/run.sh
gate: Test failed after 7m11s. the last lines of its output:
  ok    the Codex skill saves the review reply in .feature-flow/state/
smoke-real.sh, prepare only
  ok    --prepare builds the project without any model installed
  ok    it says no model was called
  ok    and tells a codex user what to type
  ok    the project is installed for codex only
  ok    the plan passes the ticket check
  ok    and the first ticket is the one that is ready
  ok    it is one clean commit
  ok    a folder that is not empty is refused
  ok    --prepare defaults to claude
  ok    and tells a claude user what to type
  ok    the project is installed for claude only
  ok    without RUN_REAL or --prepare nothing runs
  ok    RUN_REAL=1 without --interactive runs nothing either
  ok    an unknown FLOW_AGENT is refused
  ok    and the script itself says what is allowed
  ok    and it creates nothing
  ok    --prepare without a folder is refused
  ok    --interactive without RUN_REAL is refused
  ok    an unknown option is refused
  ok    --interactive: a session that ends without HANDOFF, DONE or STOP exits 1
  ok    and says so
  ok    and prints the recovery command
  ok    and starts no second session
  ok    the session is started as a user would type it
smoke-real.sh, the prepared demo driven through the checks
  ok    the demo drive: next hands out BUILD for 01
  ok    the demo reaches REVIEW with the checks on
  ok    and the log has GATE-PASS
  ok    and GUARD-PASS
  ok    and DONEWHEN-PASS
  ok    and TESTFIRST-PASS
  ok    after one PASS the demo gets its second REVIEW
  ok    after the second PASS it gets BUILD for 02
  ok    the demo with test and code in one commit is built again
  ok    with a test first finding
  ok    and TESTFIRST-FAIL in the log

466 passed, 1 failed

## Review findings (round 2, acceptance tests)

the acceptance tests this ticket's `Acceptance:` line maps to it fail: `python3 -m unittest discover -s plans/flow-interpreter/acceptance -p "test_story_7_*.py"`. the tester wrote them from spec.md, so make them pass; you cannot change them. if one asks for something spec.md does not say, add `## Ask: po` naming the test and the spec line, and stop. the last lines:

F.....
======================================================================
FAIL: test_careful_and_explore_have_a_brainstorm_step_before_plan (test_story_7_the_brainstorm_is_a_pre_plan_block.BrainstormInTheTemplate.test_careful_and_explore_have_a_brainstorm_step_before_plan) (mode='explore')
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/home/user/feature-flow-interp/plans/flow-interpreter/acceptance/test_story_7_the_brainstorm_is_a_pre_plan_block.py", line 24, in test_careful_and_explore_have_a_brainstorm_step_before_plan
    self.assertGreaterEqual(plan, 0)
    ~~~~~~~~~~~~~~~~~~~~~~~^^^^^^^^^
AssertionError: -1 not greater than or equal to 0

----------------------------------------------------------------------
Ran 6 tests in 4.421s

FAILED (failures=1)

## Ask: po

The acceptance test asks for something spec.md does not say, and I cannot change the test.

- Test: `plans/flow-interpreter/acceptance/test_story_7_the_brainstorm_is_a_pre_plan_block.py`, `BrainstormInTheTemplate.test_careful_and_explore_have_a_brainstorm_step_before_plan`, the `explore` subtest only (`careful` passes). It finds the single `brainstorm`-type step, then looks for a step with the id `plan` (`position(flow, "plan")`) and asserts the brainstorm comes before it. In `mode_flow_v3("explore")` there is no step with id `plan`, so it fails with `-1 not greater than or equal to 0`. This is the only failing test of the Story 7 Acceptance command (6 run, 1 failure).
- Spec lines at stake:
  - spec.md line 72 (Story 7's acceptance bullet): "`mode_flow_v3("careful")` and `mode_flow_v3("explore")` contain a `brainstorm` step before `plan`". It names no step id for explore's plan.
  - spec.md line 148: "Where a step already exists in `mode_flow` it keeps its id and inputs." Explore's plan steps already exist in `mode_flow` as `feature-planning` and `careful-planning`, so they keep those ids.
- The architect's reading (the answer under `## Consulted (architect)`): "Explore: the template is right, and the explore half of the acceptance test is wrong. ... Explore's brainstorm is step `explore` (type `brainstorm`). Its plan steps are `feature-planning` and `careful-planning`. Both keep their version 1 ids, as the spec requires. Adding a `plan` id would not work: a `when` named `plan` that wraps `feature-on-go` and `careful-on-go` fails validation with `Dependency must be a step in the same scope: setup` / `go-no-go` ... The only form that validates is a second `feature-planner` agent, which would put a duplicate planner in the document." The architect's proposed test check: for explore, the single `brainstorm`-type step comes before `feature-planning` and `careful-planning` (index 1, before 4 and 6); the careful half stays as it is.
- What I checked: the ticket's code and tests are done and pass; `mode_flow_v3("explore")` is ticket 02's and has the steps `setup`, `explore`, `go-no-go`, `feature-on-go`, `careful-on-go` (plan steps `feature-planning`, `careful-planning` inside the `when` branches). I changed no code and no test in this round.
- Question: does spec.md line 72 mean the explore template must hold a step with the id `plan`, or only that its brainstorm-type step comes before its plan steps? Please rule whether the explore half of that test should check that the single brainstorm-type step comes before `feature-planning` and `careful-planning` instead of an id `plan`.
- Options: (a) rule the test wrong for explore (matches line 148 and the architect); the tester then changes only that subtest. (b) rule that explore needs a step id `plan`: then spec.md line 148 and ticket 02's template must change, and the architect says only a duplicate planner validates.

## Consulted (po)

**Question:**

The acceptance test asks for something spec.md does not say, and I cannot change the test.

- Test: `plans/flow-interpreter/acceptance/test_story_7_the_brainstorm_is_a_pre_plan_block.py`, `BrainstormInTheTemplate.test_careful_and_explore_have_a_brainstorm_step_before_plan`, the `explore` subtest only (`careful` passes). It finds the single `brainstorm`-type step, then looks for a step with the id `plan` (`position(flow, "plan")`) and asserts the brainstorm comes before it. In `mode_flow_v3("explore")` there is no step with id `plan`, so it fails with `-1 not greater than or equal to 0`. This is the only failing test of the Story 7 Acceptance command (6 run, 1 failure).
- Spec lines at stake:
  - spec.md line 72 (Story 7's acceptance bullet): "`mode_flow_v3("careful")` and `mode_flow_v3("explore")` contain a `brainstorm` step before `plan`". It names no step id for explore's plan.
  - spec.md line 148: "Where a step already exists in `mode_flow` it keeps its id and inputs." Explore's plan steps already exist in `mode_flow` as `feature-planning` and `careful-planning`, so they keep those ids.
- The architect's reading (the answer under `## Consulted (architect)`): "Explore: the template is right, and the explore half of the acceptance test is wrong. ... Explore's brainstorm is step `explore` (type `brainstorm`). Its plan steps are `feature-planning` and `careful-planning`. Both keep their version 1 ids, as the spec requires. Adding a `plan` id would not work: a `when` named `plan` that wraps `feature-on-go` and `careful-on-go` fails validation with `Dependency must be a step in the same scope: setup` / `go-no-go` ... The only form that validates is a second `feature-planner` agent, which would put a duplicate planner in the document." The architect's proposed test check: for explore, the single `brainstorm`-type step comes before `feature-planning` and `careful-planning` (index 1, before 4 and 6); the careful half stays as it is.
- What I checked: the ticket's code and tests are done and pass; `mode_flow_v3("explore")` is ticket 02's and has the steps `setup`, `explore`, `go-no-go`, `feature-on-go`, `careful-on-go` (plan steps `feature-planning`, `careful-planning` inside the `when` branches). I changed no code and no test in this round.
- Question: does spec.md line 72 mean the explore template must hold a step with the id `plan`, or only that its brainstorm-type step comes before its plan steps? Please rule whether the explore half of that test should check that the single brainstorm-type step comes before `feature-planning` and `careful-planning` instead of an id `plan`.
- Options: (a) rule the test wrong for explore (matches line 148 and the architect); the tester then changes only that subtest. (b) rule that explore needs a step id `plan`: then spec.md line 148 and ticket 02's template must change, and the architect says only a duplicate planner validates.

**Answer:**

I'm taking option (a). Spec line 72 does not require the explore template to have a step with the id `plan`. It requires that explore's single `brainstorm`-type step comes before its plan steps. In explore those plan steps are `feature-planning` and `careful-planning`. Both keep their version 1 ids, because spec.md line 148 says: "Where a step already exists in `mode_flow` it keeps its id and inputs."

The template is right, so the builder makes no code change. The tester changes only the `explore` subtest of `BrainstormInTheTemplate.test_careful_and_explore_have_a_brainstorm_step_before_plan` in `/home/user/feature-flow-interp/plans/flow-interpreter/acceptance/test_story_7_the_brainstorm_is_a_pre_plan_block.py`. The new check for explore:
- there is exactly one `brainstorm`-type step;
- `feature-planning` and `careful-planning` are both present (`position(...) >= 0`);
- the brainstorm's index is lower than both (today it is 1, before 4 and 6).

The `careful` half and the other Story 7 tests stay as they are. Once the tester has made that change, the builder reruns the Story 7 Acceptance command and it should print 6 run, `OK`.

The product owner ruled the test wrong: leave it failing and finish the rest. The tester changes it once this ticket is resolved.
