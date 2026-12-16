# Make planner, tester and worker directions consistent

Type: task
Status: resolved
Blocked by: —
Test first: yes
Level: 3
Floor: allow flow-edit
Touches: guides/plan.md, guides/plan-review.md, guides/build.md, guides/test.md, guides/review.md, guides/review-single.md, guides/review-quality.md, guides/review-feature.md, agents/ticket-builder.md, agents/ticket-reviewer.md, agents/flow-tester.md, .claude/agents/, .agents/flow-roles/, tests/py/test_skills.py, tests/py/test_roles_contract.py

Require a serial-plan justification. Give the assigned ticket precedence over global next. Treat handoffs as evidence, keep approved scope authoritative, distinguish verified failures from broken runs and let the conductor specify review cadence. Remove contradictory refresh and reply instructions. Synchronize only the generated role copies that changed. Keep the existing reply format operational until ticket 05 centralizes its wording.

## Not in this ticket

- Changing the parser or scheduling rules.

## Done when

- `python3 tests/shard.py only test_skills.py test_roles_contract.py test_own_install.py` exits zero and prints `OK`.

```check
$ python3 tests/shard.py only test_skills.py test_roles_contract.py test_own_install.py
exit 0
prints OK
```

## Reference

- plans/fast-accurate/spec.md

## Answer

Updated the planner and plan reviewer, builder, tester and ticket reviewer. The assignment wins over global readiness. The approved spec and ticket take precedence over handoff notes. The orchestrator controls review cadence and the optional live page. Updated the Claude and Codex role copies using their respective front matter conventions.

The shell suite now verifies compiled planning prompts and passed 465 checks. The role and installation checks also verify that a clean install reproduces the checked-in copies.
