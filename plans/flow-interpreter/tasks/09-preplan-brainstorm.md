# Add `plan-steps`: the pre-plan blocks come from the mode's template

Type: task
Status: open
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

